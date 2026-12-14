from datetime import timedelta
from io import StringIO
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from .models import Category, Product, Order, ListSnapshot, ListSnapshotPage, ShippingAddress
from .services import change_order_status


class SnapshotTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='خوراکی', slug='food')
        self.user = get_user_model().objects.create_user('customer')
        self.staff = get_user_model().objects.create_user('staff', is_staff=True)
        for n in range(37):
            Product.objects.create(name=f'محصول {n:02}', slug=f'item-{n}', category=self.category, price=n+100, quantity=10)

    def create(self, scope='products', **filters):
        response = self.client.post(f'/api/lists/{scope}/', filters, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_frozen_membership_values_count_and_deleted_records(self):
        first = self.create()
        url = f'/api/lists/products/{first["snapshot"]}/'
        last = self.client.get(url+'?page=4').json()
        self.assertEqual((first['total'], first['total_pages'], len(first['results'])), (37, 4, 12))
        item = Product.objects.get(pk=first['results'][0]['id'])
        item.price = 999
        item.save()
        removed = Product.objects.get(pk=last['results'][0]['id'])
        removed.stock_movements.all().delete()
        removed.delete()
        Product.objects.create(name='تازه', slug='new', category=self.category, price=10, quantity=1)
        self.assertTrue(self.client.get(url+'?check=1').json()['changed'])
        self.assertEqual(self.client.get(url).json(), first)
        self.assertEqual(self.client.get(url+'?page=4').json(), last)
        fresh = self.create()
        self.assertNotEqual(fresh['snapshot'], first['snapshot'])
        self.assertEqual(fresh['results'][0]['slug'], 'new')

    def test_deterministic_sort_server_search_and_descendant_filter(self):
        child = Category.objects.create(name='کودک', slug='child', parent=self.category)
        Product.objects.create(name='خاص', slug='child-item', category=child, price=1, quantity=1)
        data = self.create(category='food', sort='asc')
        self.assertEqual(data['results'][0]['slug'], 'child-item')
        self.assertEqual(data['total'], 38)
        self.assertEqual(self.create(search='خاص')['total'], 1)
        self.assertEqual(self.create(search='ناموجود')['results'], [])
        self.assertEqual(self.create(search='ناموجود')['total_pages'], 1)

    def test_reuse_unchanged_snapshots_and_validate_page_numbers(self):
        first = self.create()
        self.assertEqual(first['snapshot'], self.create()['snapshot'])
        url = f'/api/lists/products/{first["snapshot"]}/'
        self.assertFalse(self.client.get(url+'?check=1').json()['changed'])
        self.assertEqual(self.client.get(url+'?page=5').status_code, 404)
        self.assertEqual(self.client.get(url+'?page=invalid').status_code, 400)
        self.assertIn('no-store', self.client.get(url)['Cache-Control'])
        self.assertEqual(ListSnapshotPage.objects.filter(snapshot_id=first['snapshot']).count(), 4)

    def test_updates_outside_a_filter_do_not_show_an_update_notice(self):
        first = self.create(search='محصول 01')
        item = Product.objects.get(slug='item-20')
        item.price = 9999
        item.save()
        url = f'/api/lists/products/{first["snapshot"]}/'
        self.assertFalse(self.client.get(url+'?check=1').json()['changed'])
        self.assertEqual(self.client.get(url).json(), first)

    def test_orders_are_private_and_status_updates_preserve_snapshot(self):
        order = Order.objects.create(user=self.user, total=100, shipping_address='خصوصی', phone='0912')
        self.assertEqual(self.client.post('/api/lists/orders/', {}, content_type='application/json').status_code, 403)
        self.client.force_login(self.user)
        first = self.create('orders')
        url = f'/api/lists/orders/{first["snapshot"]}/'
        change_order_status(order_id=order.pk, new_status='confirmed', actor=self.staff)
        self.assertTrue(self.client.get(url+'?check=1').json()['changed'])
        self.assertEqual(self.client.get(url).json()['results'][0]['status'], 'pending')
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_crm_all_scopes_require_staff_even_with_known_snapshot(self):
        for scope in ('crm-products', 'crm-orders', 'crm-categories', 'crm-users'):
            self.client.force_login(self.user)
            self.assertEqual(self.client.post(f'/api/lists/{scope}/', {}, content_type='application/json').status_code, 403)
            self.client.force_login(self.staff)
            first = self.create(scope)
            self.assertLessEqual(len(first['results']), 20)
            self.assertTrue(all(row.startswith('<') for row in first['results']))
            self.staff.is_staff = False
            self.staff.save()
            self.assertEqual(self.client.get(f'/api/lists/{scope}/{first["snapshot"]}/').status_code, 403)
            self.staff.is_staff = True
            self.staff.save()

    def test_expiry_is_explicit_and_never_silently_replaces_snapshot(self):
        first = self.create()
        ListSnapshot.objects.filter(pk=first['snapshot']).update(created_at=timezone.now()-timedelta(days=8))
        response = self.client.get(f'/api/lists/products/{first["snapshot"]}/')
        self.assertEqual(response.status_code, 410)
        self.assertTrue(response.json()['expired'])
        fresh = self.create()
        self.assertNotEqual(first['snapshot'], fresh['snapshot'])
        call_command('prune_list_snapshots', stdout=StringIO())
        self.assertFalse(ListSnapshot.objects.filter(pk=first['snapshot']).exists())
        self.assertTrue(ListSnapshot.objects.filter(pk=fresh['snapshot']).exists())

    def test_addresses_use_separate_owned_snapshots_and_default_changes_notify(self):
        self.client.force_login(self.user)
        ShippingAddress.objects.create(user=self.user, address='اول', is_default=True)
        first = self.create('addresses')
        self.client.post('/api/account/addresses/?compact=1', {'address': 'دوم', 'is_default': True}, content_type='application/json')
        url = f'/api/lists/addresses/{first["snapshot"]}/'
        self.assertTrue(self.client.get(url+'?check=1').json()['changed'])
        self.assertEqual(self.client.get(url).json()['total'], 1)
        self.assertEqual(self.create('addresses')['total'], 2)
