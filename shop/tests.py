import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from .models import Cart, CartItem, Category, Product
from .services import CheckoutError, create_order_from_cart


class StorefrontTests(TestCase):
    def test_storefront_loads_app_assets_and_csrf_cookie(self):
        response = self.client.get('/')
        self.assertTemplateUsed(response, 'shop/app.html')
        self.assertContains(response, '/static/shop/app.js')
        self.assertContains(response, '/static/shop/app.css')
        self.assertContains(response, 'product-list')
        self.assertIn('csrftoken', response.cookies)

    def setUp(self):
        self.user = get_user_model().objects.create_user('family', password='safe-password')
        self.category = Category.objects.create(name='Groceries', slug='groceries')
        self.product = Product.objects.create(
            category=self.category, name='Rice', slug='rice', price=250000, quantity=3
        )

    def test_clean_app_urls_support_direct_loading_and_refresh(self):
        for url in ['/home', '/search?q=rice', '/categories?category=food', '/orders', '/account', '/account/orders', '/account/info', '/account/address', '/product/rice', '/product/rice/']:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, 'shop/app.html')
        self.assertEqual(self.client.get('/missing-page').status_code, 404)
        self.assertEqual(self.client.get('/api/missing/').status_code, 404)
        for url in ['/api/products/', '/api/categories/']:
            response = self.client.get(url)
            self.assertEqual(response['Content-Type'], 'application/json')
            self.assertIsInstance(response.json(), list)

    def test_catalog_hides_products_in_inactive_categories(self):
        self.category.is_active = False
        self.category.save(update_fields=['is_active'])

        response = self.client.get('/api/products/')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_profile_requires_authentication(self):
        self.assertEqual(self.client.get('/api/account/profile/').status_code, 403)

    def test_profile_saves_info_and_address_separately_for_each_customer(self):
        self.client.force_login(self.user)
        response = self.client.patch('/api/account/profile/',
            json.dumps({'first_name': 'Ali', 'email': 'ali@example.com', 'phone': '09120000000'}),
            content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.client.patch('/api/account/profile/', json.dumps({'address': 'Tehran, 12'}), content_type='application/json')
        data = self.client.get('/api/account/profile/').json()
        self.assertEqual(data['first_name'], 'Ali')
        self.assertEqual(data['phone'], '09120000000')
        self.assertEqual(data['address'], 'Tehran, 12')
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'ali@example.com')
        other = get_user_model().objects.create_user('other', password='safe-password')
        self.client.force_login(other)
        self.assertEqual(self.client.get('/api/account/profile/').json()['address'], '')

    def test_invalid_profile_does_not_partially_save(self):
        self.client.force_login(self.user)
        response = self.client.patch('/api/account/profile/',
            json.dumps({'first_name': 'Changed', 'email': 'invalid'}), content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, '')

    def test_address_book_first_address_default_and_switching_default(self):
        self.client.force_login(self.user)
        first = self.client.post('/api/account/addresses/', json.dumps({'label': 'Home', 'address': 'Tehran', 'is_default': False}), content_type='application/json')
        self.assertEqual(first.status_code, 201)
        self.assertTrue(first.json()[0]['is_default'])
        first_id = first.json()[0]['id']
        second = self.client.post('/api/account/addresses/', json.dumps({'label': 'Work', 'address': 'Office'}), content_type='application/json')
        self.assertFalse(second.json()[1]['is_default'])
        second_id = second.json()[1]['id']
        switched = self.client.patch(f'/api/account/addresses/{second_id}/', json.dumps({'is_default': True}), content_type='application/json')
        self.assertEqual(switched.status_code, 200)
        self.assertEqual([a['id'] for a in switched.json() if a['is_default']], [second_id])
        profile = self.client.get('/api/account/profile/').json()
        self.assertEqual(profile['address'], 'Office')
        self.assertEqual(len(profile['addresses']), 2)
        edited = self.client.patch(f'/api/account/addresses/{first_id}/', json.dumps({'address': 'New home'}), content_type='application/json')
        self.assertEqual(edited.json()[0]['address'], 'New home')
        self.assertTrue(edited.json()[1]['is_default'])
        self.client.patch(f'/api/account/addresses/{second_id}/', json.dumps({'address': 'New office', 'is_default': False}), content_type='application/json')
        profile = self.client.get('/api/account/profile/').json()
        self.assertEqual(profile['address'], 'New office')
        self.assertEqual(sum(a['is_default'] for a in profile['addresses']), 1)

    def test_address_book_is_private_and_validates_before_switching_default(self):
        self.assertEqual(self.client.get('/api/account/addresses/').status_code, 403)
        self.client.force_login(self.user)
        created = self.client.post('/api/account/addresses/', json.dumps({'address': 'Home'}), content_type='application/json').json()[0]
        invalid = self.client.post('/api/account/addresses/', json.dumps({'address': '   ', 'is_default': True}), content_type='application/json')
        self.assertEqual(invalid.status_code, 400)
        self.assertTrue(self.client.get('/api/account/addresses/').json()[0]['is_default'])
        other = get_user_model().objects.create_user('another', password='safe-password')
        self.client.force_login(other)
        self.assertEqual(self.client.get('/api/account/addresses/').json(), [])
        denied = self.client.patch(f"/api/account/addresses/{created['id']}/", json.dumps({'address': 'Changed', 'is_default': True}), content_type='application/json')
        self.assertEqual(denied.status_code, 404)

    def test_checkout_creates_complete_unpaid_order_and_reserves_stock(self):
        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, product=self.product, quantity=2)

        order = create_order_from_cart(
            user=self.user, shipping_address='Tehran', phone='09120000000'
        )

        self.assertEqual(order.status, 'pending')
        self.assertEqual(order.total, 500000)
        self.assertEqual(order.items.count(), 1)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 1)
        self.assertFalse(cart.items.exists())

    def test_unavailable_checkout_does_not_create_an_order(self):
        cart = Cart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, product=self.product, quantity=4)

        with self.assertRaises(CheckoutError):
            create_order_from_cart(
                user=self.user, shipping_address='Tehran', phone='09120000000'
            )

        self.assertFalse(self.user.orders.exists())
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 3)
        self.assertTrue(cart.items.exists())

    def test_authenticated_cart_writes_require_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        payload = json.dumps({'product_id': self.product.id, 'quantity': 1})

        rejected = client.post('/api/cart/items/', payload, content_type='application/json')
        self.assertEqual(rejected.status_code, 403)

        client.get('/')
        accepted = client.post(
            '/api/cart/items/', payload, content_type='application/json',
            HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value,
        )
        self.assertEqual(accepted.status_code, 201)
        self.assertEqual(accepted.json()['items'][0]['quantity'], 1)
