import json
from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase
from django.utils import timezone

from .models import Category, Product, ProductImage, Cart, CartItem, Order, StockMovement, StoreSettings, DeliveryMethod, FeaturedBanner
from .services import CheckoutError, create_order_from_cart, change_order_status


class CommerceTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('customer', password='test-password', first_name='Ali')
        self.staff = get_user_model().objects.create_user('staff', password='test-password', is_staff=True, is_superuser=True)
        self.category = Category.objects.create(name='Food', slug='food')
        self.product = Product.objects.create(category=self.category, name='Rice', slug='rice', sku='R1', unit='بسته', price=1000, quantity=10)
        self.method = DeliveryMethod.objects.filter(kind='delivery', is_active=True).first()

    def order(self, **kwargs):
        cart, _ = Cart.objects.get_or_create(user=self.user)
        CartItem.objects.create(cart=cart, product=self.product, quantity=2)
        return create_order_from_cart(user=self.user, shipping_address='Street 1', phone='09120000000', **kwargs)

    def test_checkout_snapshots_prices_delivery_and_recipient(self):
        self.method.fee = 200
        self.method.instructions = 'Next day'
        self.method.save()
        order = self.order(recipient_name='Recipient', city='Tehran', postal_code='12345', delivery_method_id=self.method.pk)
        self.assertEqual(order.total, 2200)
        self.assertEqual(order.delivery_fee, 200)
        self.assertEqual(order.recipient_name, 'Recipient')
        self.assertEqual(order.items.get().product_sku, 'R1')
        self.assertEqual(order.items.get().unit, 'بسته')
        self.product.price = 3000
        self.product.save(update_fields=['price'])
        self.method.fee = 900
        self.method.save()
        order.refresh_from_db()
        self.assertEqual(order.items.get().unit_price, 1000)
        self.assertEqual(order.delivery_fee, 200)
        self.assertEqual(order.delivery_instructions, 'Next day')
        self.assertEqual(list(order.history.values_list('new_status', flat=True)), ['pending'])
        self.assertEqual(self.product.stock_movements.filter(reason='order').get().quantity_change, -2)

    def test_closed_store_minimum_and_invalid_delivery_reject_without_reserving_stock(self):
        store = StoreSettings.objects.get(pk=1)
        store.ordering_enabled = False
        store.save()
        with self.assertRaises(CheckoutError):
            self.order()
        self.assertFalse(Order.objects.exists())
        store.ordering_enabled = True
        store.minimum_order_amount = 3000
        store.save()
        with self.assertRaises(CheckoutError):
            create_order_from_cart(user=self.user, shipping_address='Street', phone='0912')
        store.minimum_order_amount = 0
        store.save()
        with self.assertRaises(CheckoutError):
            create_order_from_cart(user=self.user, shipping_address='Street', phone='0912', delivery_method_id=99999)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)

    def test_pickup_uses_store_address_and_does_not_require_customer_address(self):
        pickup = DeliveryMethod.objects.create(name='Pickup', kind='pickup', fee=0)
        StoreSettings.objects.filter(pk=1).update(address='Store address')
        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        order = create_order_from_cart(user=self.user, shipping_address='', phone='0912', delivery_method_id=pickup.pk)
        self.assertEqual(order.shipping_address, 'Store address')
        self.assertEqual(order.delivery_kind, 'pickup')

    def test_cancellation_restores_once_and_cannot_reopen(self):
        order = self.order()
        change_order_status(order_id=order.pk, new_status='cancelled', actor=self.staff, internal_notes='Staff only')
        change_order_status(order_id=order.pk, new_status='cancelled', actor=self.staff)
        self.product.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)
        self.assertTrue(order.stock_restored)
        self.assertEqual(StockMovement.objects.filter(order=order, reason='cancellation').count(), 1)
        self.assertEqual(order.history.count(), 2)
        with self.assertRaises(ValidationError):
            change_order_status(order_id=order.pk, new_status='pending', actor=self.staff)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)

    def test_invalid_transitions_and_nonstaff_updates_are_rejected(self):
        order = self.order()
        with self.assertRaises(ValidationError):
            change_order_status(order_id=order.pk, new_status='confirmed', actor=self.user)
        with self.assertRaises(ValidationError):
            change_order_status(order_id=order.pk, new_status='delivered', actor=self.staff)
        order.status = 'cancelled'
        with self.assertRaises(ValidationError):
            order.save()
        for status in ['confirmed', 'processing', 'shipped']:
            change_order_status(order_id=order.pk, new_status=status, actor=self.staff)
        with self.assertRaises(ValidationError):
            change_order_status(order_id=order.pk, new_status='cancelled', actor=self.staff)

    def test_public_orders_exclude_internal_notes_and_staff_identity(self):
        order = self.order(notes='Customer note')
        change_order_status(order_id=order.pk, new_status='confirmed', actor=self.staff, internal_notes='Private staff note')
        self.client.force_login(self.user)
        response = self.client.get('/api/orders/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]['notes'], 'Customer note')
        self.assertNotContains(response, 'Private staff note')
        self.assertNotIn('changed_by', response.json()[0]['history'][0])
        other = get_user_model().objects.create_user('other')
        self.client.force_login(other)
        self.assertEqual(self.client.get('/api/orders/').json(), [])

    def test_crm_uses_audited_transitions_and_private_notes(self):
        order = self.order(notes='Please call')
        self.client.force_login(self.staff)
        invalid = self.client.post(f'/crm/order/{order.pk}/edit/', {'status': 'invented', 'internal_notes': 'Private'})
        self.assertEqual(invalid.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, 'pending')
        valid = self.client.post(f'/crm/order/{order.pk}/edit/', {'status': 'cancelled', 'internal_notes': 'Private'})
        self.assertEqual(valid.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.notes, 'Please call')
        self.assertEqual(order.internal_notes, 'Private')
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 10)

    def test_admin_stock_edits_record_actor_and_balance(self):
        request = RequestFactory().post('/')
        request.user = self.staff
        self.product.quantity = 15
        admin.site._registry[Product].save_model(request, self.product, None, True)
        movement = self.product.stock_movements.first()
        self.assertEqual(movement.quantity_change, 5)
        self.assertEqual(movement.balance, 15)
        self.assertEqual(movement.actor, self.staff)
        self.assertEqual(movement.reason, 'adjustment')

    def test_gallery_and_scheduled_banners(self):
        ProductImage.objects.create(product=self.product, image_url='https://example.com/cover.jpg', is_cover=True)
        ProductImage.objects.create(product=self.product, image_url='https://example.com/detail.jpg', position=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductImage.objects.create(product=self.product, image_url='https://example.com/duplicate.jpg', is_cover=True)
        now = timezone.now()
        FeaturedBanner.objects.create(title='Visible', product=self.product, starts_at=now-timedelta(days=1), ends_at=now+timedelta(days=1))
        FeaturedBanner.objects.create(title='Future', starts_at=now+timedelta(days=1))
        FeaturedBanner.objects.create(title='Expired', ends_at=now-timedelta(days=1))
        FeaturedBanner.objects.create(title='Disabled', is_active=False)
        config = self.client.get('/api/store/').json()
        self.assertEqual([b['title'] for b in config['banners']], ['Visible'])
        self.assertEqual(config['banners'][0]['product_slug'], 'rice')
        product = self.client.get('/api/products/').json()[0]
        self.assertEqual(len(product['images']), 2)
        self.product.is_disabled = True
        self.product.save(update_fields=['is_disabled'])
        self.assertEqual(self.client.get('/api/store/').json()['banners'], [])

    def test_category_cycles_and_banner_constraints(self):
        child = Category.objects.create(name='Child', slug='child', parent=self.category)
        Product.objects.create(name='Child product', slug='child-product', category=child, price=100, quantity=1)
        self.assertEqual(len(self.client.get('/api/products/?category=food').json()), 2)
        self.category.parent = child
        with self.assertRaises(ValidationError):
            self.category.full_clean()
        banner = FeaturedBanner(title='Bad', product=self.product, category=child)
        with self.assertRaises(ValidationError):
            banner.full_clean()

    def test_address_recipient_fields_and_order_validation(self):
        self.client.force_login(self.user)
        payload = {'address': 'Street', 'city': 'Tehran', 'recipient_name': 'Recipient', 'recipient_phone': '0912', 'postal_code': '12345'}
        response = self.client.post('/api/account/addresses/', json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()[0]['recipient_name'], 'Recipient')
        invalid = self.client.post('/api/orders/', json.dumps({'phone': 'x'*31, 'delivery_method_id': 'bad'}), content_type='application/json')
        self.assertEqual(invalid.status_code, 400)
