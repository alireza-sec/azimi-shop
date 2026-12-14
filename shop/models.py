import uuid
from decimal import Decimal
from django.conf import settings
from django.db import models
from django.db import transaction
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator


class CustomerProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='shop_profile')
    phone = models.CharField(max_length=30, blank=True)


class ShippingAddress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='shipping_addresses')
    label = models.CharField(max_length=80, blank=True)
    address = models.TextField()
    recipient_name = models.CharField(max_length=150, blank=True)
    recipient_phone = models.CharField(max_length=30, blank=True)
    city = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['user'], condition=models.Q(is_default=True), name='one_default_shipping_address')]


class Category(models.Model):
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True)
    is_active = models.BooleanField(default=True)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='children')
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['position', 'name']
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name

    def clean(self):
        seen = {self.pk} if self.pk else set()
        parent = self.parent
        while parent:
            if parent.pk in seen:
                raise ValidationError({'parent': 'دسته‌بندی نمی‌تواند زیرمجموعه خودش یا زیرمجموعه‌های خود باشد.'})
            seen.add(parent.pk)
            parent = parent.parent


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='products')
    name = models.CharField(max_length=180)
    sku = models.CharField(max_length=80, unique=True, null=True, blank=True)
    unit = models.CharField(max_length=30, default='عدد')
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=0)
    compare_at_price = models.DecimalField(max_digits=12, decimal_places=0, null=True, blank=True)
    quantity = models.PositiveIntegerField(default=0)
    is_disabled = models.BooleanField(default=False)
    image_url = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gte=0), name='product_price_nonnegative'),
            models.CheckConstraint(
                condition=models.Q(compare_at_price__isnull=True) | models.Q(compare_at_price__gte=0),
                name='product_compare_price_nonnegative',
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def is_available(self):
        return not self.is_disabled and self.quantity > 0

    def save(self, *args, **kwargs):
        reason = kwargs.pop('stock_reason', 'adjustment')
        actor = kwargs.pop('stock_actor', None)
        order = kwargs.pop('stock_order', None)
        self.sku = self.sku or None
        fields = kwargs.get('update_fields')
        if fields is not None and 'quantity' not in fields:
            return super().save(*args, **kwargs)
        with transaction.atomic():
            previous = type(self).objects.select_for_update().filter(pk=self.pk).values_list('quantity', flat=True).first() if self.pk else None
            super().save(*args, **kwargs)
            delta = self.quantity - (previous or 0)
            if delta:
                StockMovement.objects.create(product=self, quantity_change=delta, balance=self.quantity, reason='opening' if previous is None else reason, actor=actor, order=order)


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image_url = models.URLField()
    alt_text = models.CharField(max_length=180, blank=True)
    position = models.PositiveIntegerField(default=0)
    is_cover = models.BooleanField(default=False)

    class Meta:
        ordering = ['position', 'id']
        constraints = [models.UniqueConstraint(fields=['product'], condition=models.Q(is_cover=True), name='one_product_cover_image')]

    def __str__(self):
        return f'{self.product} — image {self.pk or "new"}'


class StoreSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    name = models.CharField(max_length=150, default='فروشگاه عظیمی')
    logo_url = models.URLField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    ordering_enabled = models.BooleanField(default=True)
    minimum_order_amount = models.DecimalField(max_digits=12, decimal_places=0, default=0, validators=[MinValueValidator(0)])
    announcement = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name_plural = 'Store settings'
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name='single_store_settings'), models.CheckConstraint(condition=models.Q(minimum_order_amount__gte=0), name='minimum_order_nonnegative')]

    def __str__(self):
        return self.name


class DeliveryMethod(models.Model):
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=20, choices=[('delivery', 'Delivery'), ('pickup', 'Store pickup')], default='delivery')
    fee = models.DecimalField(max_digits=12, decimal_places=0, default=0, validators=[MinValueValidator(0)])
    instructions = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['position', 'id']
        constraints = [models.CheckConstraint(condition=models.Q(fee__gte=0), name='delivery_fee_nonnegative')]

    def __str__(self):
        return self.name


class FeaturedBanner(models.Model):
    title = models.CharField(max_length=150)
    subtitle = models.CharField(max_length=300, blank=True)
    image_url = models.URLField(blank=True)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.CASCADE, related_name='banners')
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.CASCADE, related_name='banners')
    position = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['position', 'id']
        constraints = [
            models.CheckConstraint(condition=~(models.Q(product__isnull=False) & models.Q(category__isnull=False)), name='banner_single_target'),
            models.CheckConstraint(condition=models.Q(ends_at__isnull=True) | models.Q(starts_at__isnull=True) | models.Q(ends_at__gt=models.F('starts_at')), name='banner_valid_schedule'),
        ]

    def __str__(self):
        return self.title


class Cart(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cart')
    updated_at = models.DateTimeField(auto_now=True)

    def total(self):
        return sum((item.subtotal() for item in self.items.select_related('product')), Decimal('0'))


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['cart', 'product'], name='unique_cart_product'),
        ]

    def subtotal(self):
        return self.product.price * self.quantity


class Order(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('processing', 'Processing'),
        ('shipped', 'Shipped'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    total = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    shipping_address = models.TextField()
    phone = models.CharField(max_length=30)
    notes = models.TextField(blank=True)
    internal_notes = models.TextField(blank=True)
    recipient_name = models.CharField(max_length=150, blank=True)
    city = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    delivery_method = models.ForeignKey(DeliveryMethod, null=True, blank=True, on_delete=models.SET_NULL)
    delivery_name = models.CharField(max_length=100, blank=True)
    delivery_kind = models.CharField(max_length=20, default='delivery')
    delivery_fee = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    delivery_instructions = models.TextField(blank=True)
    stock_restored = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Order #{self.pk}'

    def save(self, *args, **kwargs):
        # Existing orders can only change status via the audited transition service.
        if self.pk and type(self).objects.filter(pk=self.pk).exclude(status=self.status).exists():
            raise ValidationError('Use change_order_status() to change order status.')
        return super().save(*args, **kwargs)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    product_name = models.CharField(max_length=180)
    product_sku = models.CharField(max_length=80, blank=True)
    unit = models.CharField(max_length=30, default='عدد')
    unit_price = models.DecimalField(max_digits=12, decimal_places=0)
    quantity = models.PositiveIntegerField()

    def subtotal(self):
        return self.unit_price * self.quantity


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='history')
    previous_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20, choices=Order.STATUS_CHOICES)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']


class StockMovement(models.Model):
    REASONS = [('opening', 'Opening balance'), ('adjustment', 'Stock adjustment'), ('order', 'Order reservation'), ('cancellation', 'Cancellation return')]
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='stock_movements')
    quantity_change = models.IntegerField()
    balance = models.PositiveIntegerField()
    reason = models.CharField(max_length=20, choices=REASONS)
    order = models.ForeignKey(Order, null=True, blank=True, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [models.CheckConstraint(condition=~models.Q(quantity_change=0), name='stock_movement_nonzero')]


class ListRevision(models.Model):
    key = models.CharField(max_length=100, primary_key=True)
    value = models.PositiveBigIntegerField(default=0)


class ListSnapshot(models.Model):
    """Frozen rows, rather than IDs: edits and deletions cannot move a page."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scope = models.CharField(max_length=30)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.CASCADE)
    filters = models.JSONField(default=dict)
    revision = models.PositiveBigIntegerField()
    total = models.PositiveIntegerField()
    page_size = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class ListSnapshotPage(models.Model):
    snapshot = models.ForeignKey(ListSnapshot, on_delete=models.CASCADE, related_name='pages')
    number = models.PositiveIntegerField()
    rows = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['snapshot', 'number'], name='unique_snapshot_page')]
