from rest_framework import serializers
from .models import Category, Product, Cart, CartItem, Order, OrderItem, ShippingAddress, ProductImage, DeliveryMethod, StoreSettings, FeaturedBanner, OrderStatusHistory


class CheckoutSerializer(serializers.Serializer):
    shipping_address = serializers.CharField(max_length=2000, allow_blank=True, default='')
    phone = serializers.CharField(max_length=30)
    notes = serializers.CharField(max_length=3000, allow_blank=True, default='')
    recipient_name = serializers.CharField(max_length=150, allow_blank=True, default='')
    city = serializers.CharField(max_length=100, allow_blank=True, default='')
    postal_code = serializers.CharField(max_length=20, allow_blank=True, default='')
    delivery_method_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ['id', 'image_url', 'alt_text', 'position', 'is_cover']


class DeliveryMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryMethod
        fields = ['id', 'name', 'kind', 'fee', 'instructions']


class StoreSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoreSettings
        fields = ['name', 'logo_url', 'phone', 'address', 'ordering_enabled', 'minimum_order_amount', 'announcement']


class FeaturedBannerSerializer(serializers.ModelSerializer):
    product_slug = serializers.CharField(source='product.slug', read_only=True, default='')
    category_slug = serializers.CharField(source='category.slug', read_only=True, default='')
    class Meta:
        model = FeaturedBanner
        fields = ['id', 'title', 'subtitle', 'image_url', 'product_slug', 'category_slug']


class OrderHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = ['id', 'previous_status', 'new_status', 'created_at']


class ShippingAddressSerializer(serializers.ModelSerializer):
    address = serializers.CharField(max_length=2000)

    class Meta:
        model = ShippingAddress
        fields = ['id', 'label', 'address', 'is_default', 'recipient_name', 'recipient_phone', 'city', 'postal_code']
        read_only_fields = ['id']
        validators = []  # Default switching is handled atomically by the endpoint.


class ProfileSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150, allow_blank=True, required=False)
    last_name = serializers.CharField(max_length=150, allow_blank=True, required=False)
    email = serializers.EmailField(max_length=254, allow_blank=True, required=False)
    phone = serializers.CharField(max_length=30, allow_blank=True, required=False)
    address = serializers.CharField(max_length=2000, allow_blank=True, required=False)


class CategorySerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)
    class Meta:
        model = Category
        fields = ['id', 'name', 'slug', 'parent', 'position', 'product_count']


class ProductSerializer(serializers.ModelSerializer):
    images = ProductImageSerializer(many=True, read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)
    is_available = serializers.BooleanField(read_only=True)

    class Meta:
        model = Product
        fields = ['id', 'name', 'slug', 'description', 'price', 'compare_at_price',
                  'quantity', 'is_disabled', 'is_available', 'image_url', 'category', 'category_name', 'sku', 'unit', 'images']


class CartItemSerializer(serializers.ModelSerializer):
    product = ProductSerializer(read_only=True)
    subtotal = serializers.SerializerMethodField()

    class Meta:
        model = CartItem
        fields = ['id', 'product', 'quantity', 'subtotal']

    def get_subtotal(self, obj):
        return obj.subtotal()


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total = serializers.SerializerMethodField()

    class Meta:
        model = Cart
        fields = ['items', 'total']

    def get_total(self, obj):
        return obj.total()


class OrderItemSerializer(serializers.ModelSerializer):
    subtotal = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = ['product_name', 'unit_price', 'quantity', 'subtotal', 'product_sku', 'unit']

    def get_subtotal(self, obj):
        return obj.subtotal()


class OrderSerializer(serializers.ModelSerializer):
    history = OrderHistorySerializer(many=True, read_only=True)
    items = OrderItemSerializer(many=True, read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Order
        fields = ['id', 'status', 'status_label', 'total', 'shipping_address', 'phone',
                  'notes', 'created_at', 'items', 'history', 'recipient_name', 'city', 'postal_code', 'delivery_name', 'delivery_kind', 'delivery_fee', 'delivery_instructions']
