from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from .models import Category, Product, Cart, CartItem, Order
from .services import create_order_from_cart


class PersianCRMTests(TestCase):
    def setUp(self):
        self.customer = get_user_model().objects.create_user('normal-customer', password='test-password')
        self.staff = get_user_model().objects.create_user('crm-staff', password='test-password', is_staff=True)
        self.category = Category.objects.create(name='دسته آزمایشی', slug='test')
        self.product = Product.objects.create(category=self.category, name='محصول آزمایشی', slug='product', price=100, quantity=5)
        cart = Cart.objects.create(user=self.customer)
        CartItem.objects.create(cart=cart, product=self.product, quantity=1)
        self.order = create_order_from_cart(user=self.customer, shipping_address='نشانی خصوصی', phone='09120000000')
        self.urls = ['/crm/', '/crm/product/add/', '/crm/category/add/', f'/crm/product/{self.product.pk}/edit/', f'/crm/category/{self.category.pk}/edit/', f'/crm/order/{self.order.pk}/edit/']

    def test_anonymous_requests_cannot_read_or_write_any_crm_page(self):
        for url in self.urls:
            for method in ['get', 'post']:
                with self.subTest(url=url, method=method):
                    response = getattr(self.client, method)(url)
                    self.assertEqual(response.status_code, 302)
                    self.assertTrue(response.url.startswith('/admin/login/?next=/crm/'))

    def test_normal_users_get_forbidden_for_all_crm_pages_and_writes(self):
        self.client.force_login(self.customer)
        for url in self.urls:
            for method in ['get', 'post']:
                with self.subTest(url=url, method=method):
                    response = getattr(self.client, method)(url, {'status': 'cancelled', 'quantity': 999})
                    self.assertEqual(response.status_code, 403)
                    self.assertNotContains(response, 'نشانی خصوصی', status_code=403)
        self.order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.order.status, 'pending')
        self.assertEqual(self.product.quantity, 4)
        self.assertEqual(Product.objects.count(), 1)

    def test_staff_pages_are_persian_and_rtl(self):
        self.client.force_login(self.staff)
        for url in self.urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'lang="fa" dir="rtl"')
                self.assertNotContains(response, 'Shop CRM')
        dashboard = self.client.get('/crm/')
        for text in ['پیشخوان', 'محصولات', 'سفارش‌ها', 'کاربران', 'دسته‌بندی‌ها', 'در انتظار تأیید']:
            self.assertContains(dashboard, text)
        self.assertNotContains(dashboard, '>Pending<')
        product = self.client.get('/crm/product/add/')
        for text in ['نام محصول', 'قیمت (تومان)', 'موجودی', 'کد کالا', 'واحد فروش', 'ذخیره محصول', 'انصراف']:
            self.assertContains(product, text)
        order = self.client.get(f'/crm/order/{self.order.pk}/edit/')
        for text in ['وضعیت سفارش', 'یادداشت داخلی', 'یادداشت مشتری', 'تاریخچه وضعیت سفارش', 'در انتظار تأیید']:
            self.assertContains(order, text)

    def test_validation_and_transition_errors_are_persian(self):
        self.client.force_login(self.staff)
        required = self.client.post('/crm/product/add/', {})
        self.assertContains(required, 'این مقدار لازم است')
        invalid = self.client.post(f'/crm/order/{self.order.pk}/edit/', {'status': 'delivered', 'internal_notes': ''})
        self.assertContains(invalid, 'این تغییر وضعیت مجاز نیست')
        self.assertNotContains(invalid, 'Invalid order status transition')

    def test_inactive_staff_cannot_access_crm(self):
        self.staff.is_active = False
        self.staff.save(update_fields=['is_active'])
        self.client.force_login(self.staff)
        response = self.client.get('/crm/')
        self.assertIn(response.status_code, [302, 403])

    def test_logout_is_staff_only_post_only_and_csrf_protected(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.post('/crm/logout/').status_code, 403)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.staff)
        self.assertEqual(client.get('/crm/logout/').status_code, 405)
        self.assertEqual(client.post('/crm/logout/').status_code, 403)
        page = client.get('/crm/')
        self.assertContains(page, 'class="logout-button"')
        self.assertContains(page, '/static/shop/crm.css')
        response = client.post('/crm/logout/', HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', client.session)

    def test_product_modal_form_and_validation_stay_inside_json_response(self):
        self.client.force_login(self.staff)
        response = self.client.get('/crm/product/add/', HTTP_X_CRM_MODAL='product')
        self.assertEqual(response.status_code, 200)
        self.assertIn('crm-product-form', response.json()['html'])
        self.assertIn('no-store', response['Cache-Control'])
        self.assertIn('csrfmiddlewaretoken', response.json()['html'])
        self.assertNotIn('<html', response.json()['html'])
        invalid = self.client.post('/crm/product/add/', {}, HTTP_X_CRM_MODAL='product')
        self.assertEqual(invalid.status_code, 422)
        self.assertIn('این مقدار لازم است', invalid.json()['html'])
        self.assertEqual(Product.objects.count(), 1)

    def test_modal_product_save_returns_escaped_row_and_records_staff_actor(self):
        self.client.force_login(self.staff)
        response = self.client.post('/crm/product/add/', {
            'category': self.category.pk, 'name': '<b>New product</b>', 'slug': 'modal-product',
            'price': 200, 'quantity': 8, 'unit': 'بسته', 'sku': 'MODAL-1',
        }, HTTP_X_CRM_MODAL='product')
        self.assertEqual(response.status_code, 201)
        product = Product.objects.get(slug='modal-product')
        self.assertEqual(response.json()['product_count'], 2)
        self.assertIn(f'id="crm-product-{product.pk}"', response.json()['row_html'])
        self.assertIn('&lt;b&gt;New product&lt;/b&gt;', response.json()['row_html'])
        self.assertEqual(product.stock_movements.get().actor, self.staff)

    def test_product_modal_cannot_bypass_staff_permission_or_csrf(self):
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get('/crm/product/add/', HTTP_X_CRM_MODAL='product').status_code, 403)
        self.assertEqual(self.client.post('/crm/product/add/', {'name': 'Blocked'}, HTTP_X_CRM_MODAL='product').status_code, 403)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.staff)
        self.assertEqual(client.post('/crm/product/add/', {}, HTTP_X_CRM_MODAL='product').status_code, 403)
