from django.contrib import admin, messages
from django.core.exceptions import ValidationError

from .models import (
    Category, Product, ProductImage, Cart, CartItem, Order, OrderItem,
    CustomerProfile, ShippingAddress, StoreSettings, DeliveryMethod,
    FeaturedBanner, OrderStatusHistory, StockMovement,
)
from .services import change_order_status


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'parent', 'position', 'is_active']
    list_editable = ['position', 'is_active']
    search_fields = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'sku', 'category', 'price', 'quantity', 'unit', 'is_disabled']
    list_filter = ['category', 'is_disabled']
    search_fields = ['name', 'sku', 'description']
    prepopulated_fields = {'slug': ('name',)}
    list_editable = ['price', 'quantity', 'is_disabled']
    inlines = [ProductImageInline]

    def save_model(self, request, obj, form, change):
        obj.save(stock_actor=request.user)

    def has_delete_permission(self, request, obj=None):
        return False  # Disable products instead; preserve inventory history.


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ['product', 'product_name', 'product_sku', 'unit', 'unit_price', 'quantity', 'subtotal']
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class OrderHistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 0
    readonly_fields = ['previous_status', 'new_status', 'changed_by', 'created_at']
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


def status_action(target, description):
    @admin.action(description=description)
    def action(modeladmin, request, queryset):
        for order in queryset:
            try:
                change_order_status(order_id=order.pk, new_status=target, actor=request.user)
            except ValidationError as error:
                modeladmin.message_user(request, f'Order #{order.pk}: {error.messages[0]}', messages.ERROR)
    action.__name__ = f'mark_{target}'
    return action


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'status', 'total', 'delivery_name', 'phone', 'created_at']
    list_filter = ['status', 'created_at', 'delivery_kind']
    search_fields = ['user__username', 'phone', 'recipient_name', 'shipping_address']
    readonly_fields = [field.name for field in Order._meta.fields if field.name != 'internal_notes']
    inlines = [OrderItemInline, OrderHistoryInline]
    actions = [
        status_action('confirmed', 'Confirm selected orders'),
        status_action('processing', 'Start preparing selected orders'),
        status_action('shipped', 'Mark selected orders shipped'),
        status_action('delivered', 'Mark selected orders delivered / picked up'),
        status_action('cancelled', 'Cancel selected orders and restore stock'),
    ]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ['user', 'updated_at']
    search_fields = ['user__username']


@admin.register(StoreSettings)
class StoreSettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not StoreSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DeliveryMethod)
class DeliveryMethodAdmin(admin.ModelAdmin):
    list_display = ['name', 'kind', 'fee', 'position', 'is_active']
    list_editable = ['fee', 'position', 'is_active']


@admin.register(FeaturedBanner)
class FeaturedBannerAdmin(admin.ModelAdmin):
    list_display = ['title', 'position', 'is_active', 'starts_at', 'ends_at']
    list_editable = ['position', 'is_active']


class AuditAdmin(admin.ModelAdmin):
    def get_readonly_fields(self, request, obj=None):
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(StockMovement)
class StockMovementAdmin(AuditAdmin):
    list_display = ['product', 'quantity_change', 'balance', 'reason', 'order', 'actor', 'created_at']
    list_filter = ['reason', 'created_at']
    search_fields = ['product__name', 'product__sku']
    list_select_related = ['product', 'order', 'actor']


@admin.register(ShippingAddress)
class ShippingAddressAdmin(AuditAdmin):
    list_display = ['user', 'label', 'recipient_name', 'city', 'is_default']


admin.site.register(OrderStatusHistory, AuditAdmin)
admin.site.register(CustomerProfile)
admin.site.register(CartItem)
