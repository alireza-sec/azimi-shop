"""Business rules for turning a cart into an order request."""

from decimal import Decimal

from django.db import transaction

from .models import Cart, Order, OrderItem, Product, StoreSettings, DeliveryMethod, OrderStatusHistory
from django.core.exceptions import ValidationError


class CheckoutError(Exception):
    """A customer-facing reason an order cannot be placed."""


def create_order_from_cart(*, user, shipping_address, phone, notes="", recipient_name="", city="", postal_code="", delivery_method_id=None):
    """Create an unpaid order request and reserve its stock atomically.

    There is deliberately no payment step here. Payment can be arranged by the
    family after an order is confirmed.
    """
    with transaction.atomic():
        store = StoreSettings.objects.filter(pk=1).first() or StoreSettings()
        if not store.ordering_enabled:
            raise CheckoutError('ثبت سفارش موقتاً غیرفعال است.')
        methods = DeliveryMethod.objects.filter(is_active=True)
        method = methods.filter(pk=delivery_method_id).first() if delivery_method_id is not None else methods.first()
        if not method:
            raise CheckoutError('روش دریافت سفارش در دسترس نیست.')
        if not phone or (method.kind == 'delivery' and not shipping_address):
            raise CheckoutError('شماره تماس و آدرس ارسال را وارد کنید.')
        if method.kind == 'pickup':
            shipping_address = store.address or 'تحویل حضوری از فروشگاه'
            city = postal_code = ''
        cart, _ = Cart.objects.select_for_update().get_or_create(user=user)
        cart_items = list(cart.items.select_related("product"))
        if not cart_items:
            raise CheckoutError("Your cart is empty.")

        locked_products = {
            product.id: product
            for product in Product.objects.select_for_update().filter(
                id__in=[item.product_id for item in cart_items]
            ).order_by('pk')
        }

        for item in cart_items:
            product = locked_products[item.product_id]
            if item.quantity < 1 or not product.is_available or not product.category.is_active or product.quantity < item.quantity:
                raise CheckoutError(f"{product.name} is no longer available.")

        total = sum(
            (locked_products[item.product_id].price * item.quantity for item in cart_items),
            Decimal("0"),
        )
        if total < store.minimum_order_amount:
            raise CheckoutError(f'حداقل مبلغ سفارش {store.minimum_order_amount:,.0f} تومان است.')
        order = Order.objects.create(
            user=user,
            shipping_address=shipping_address,
            phone=phone,
            notes=notes,
            total=total + method.fee,
            recipient_name=recipient_name or user.get_full_name() or user.username,
            city=city, postal_code=postal_code, delivery_method=method,
            delivery_name=method.name, delivery_kind=method.kind, delivery_fee=method.fee,
            delivery_instructions=method.instructions,
        )
        OrderStatusHistory.objects.create(order=order, new_status='pending', changed_by=user)
        for item in cart_items:
            product = locked_products[item.product_id]
            OrderItem.objects.create(
                order=order,
                product=product,
                product_name=product.name,
                product_sku=product.sku or '', unit=product.unit,
                unit_price=product.price,
                quantity=item.quantity,
            )
            product.quantity -= item.quantity
            product.save(update_fields=["quantity", "updated_at"], stock_reason='order', stock_actor=user, stock_order=order)

        cart.items.all().delete()
        return order


TRANSITIONS = {
    'pending': {'confirmed', 'cancelled'},
    'confirmed': {'processing', 'cancelled'},
    'processing': {'shipped', 'delivered', 'cancelled'},
    'shipped': {'delivered'},
    'delivered': set(), 'cancelled': set(),
}


@transaction.atomic
def change_order_status(*, order_id, new_status, actor, internal_notes=None):
    if not actor.is_staff:
        raise ValidationError('Only staff can update orders.')
    order = Order.objects.select_for_update().get(pk=order_id)
    previous = order.status
    if new_status != previous and new_status not in TRANSITIONS.get(previous, set()):
        raise ValidationError('Invalid order status transition. Cancelled and delivered orders cannot be reopened.')
    if internal_notes is not None:
        order.internal_notes = internal_notes
    restore_stock = new_status == 'cancelled' and previous != 'cancelled' and not order.stock_restored
    if restore_stock:
        items = list(order.items.order_by('product_id'))
        products = {
            product.pk: product
            for product in Product.objects.select_for_update().filter(
                pk__in=[item.product_id for item in items]
            ).order_by('pk')
        }
    if new_status != previous:
        # Match checkout: lock products first, then update order and product list revisions.
        OrderStatusHistory.objects.create(order=order, previous_status=previous, new_status=new_status, changed_by=actor)
    if restore_stock:
        for item in items:
            product = products[item.product_id]
            product.quantity += item.quantity
            product.save(update_fields=['quantity', 'updated_at'], stock_reason='cancellation', stock_actor=actor, stock_order=order)
        order.stock_restored = True
    from django.utils import timezone
    Order.objects.filter(pk=order.pk).update(status=new_status, internal_notes=order.internal_notes, stock_restored=order.stock_restored, updated_at=timezone.now())
    order.refresh_from_db()
    return order
