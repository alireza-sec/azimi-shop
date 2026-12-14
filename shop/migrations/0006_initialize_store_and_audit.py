from django.db import migrations


def initialize(apps, schema_editor):
    database = schema_editor.connection.alias
    Store = apps.get_model('shop', 'StoreSettings')
    Delivery = apps.get_model('shop', 'DeliveryMethod')
    Product = apps.get_model('shop', 'Product')
    Image = apps.get_model('shop', 'ProductImage')
    Movement = apps.get_model('shop', 'StockMovement')
    Order = apps.get_model('shop', 'Order')
    History = apps.get_model('shop', 'OrderStatusHistory')
    Store.objects.using(database).get_or_create(pk=1)
    Delivery.objects.using(database).create(name='ارسال فروشگاه', kind='delivery', fee=0)
    Delivery.objects.using(database).create(name='تحویل حضوری', kind='pickup', fee=0, is_active=False, position=1)
    for product in Product.objects.using(database).all().iterator():
        if product.quantity:
            Movement.objects.using(database).create(product_id=product.pk, quantity_change=product.quantity, balance=product.quantity, reason='opening')
        if product.image_url:
            Image.objects.using(database).create(product_id=product.pk, image_url=product.image_url, alt_text=product.name, is_cover=True)
    for order in Order.objects.using(database).all().iterator():
        event = History.objects.using(database).create(order_id=order.pk, new_status=order.status)
        History.objects.using(database).filter(pk=event.pk).update(created_at=order.updated_at)
        # Do not invent historical transitions or double-restock old cancellations.
        # The old notes field mixed customer and staff notes; preserve ambiguous
        # historical text privately rather than expose possible staff-only data.
        Order.objects.using(database).filter(pk=order.pk).update(
            stock_restored=order.status == 'cancelled', internal_notes=order.notes,
            notes='',
        )


def restore_notes(apps, schema_editor):
    from django.db.models import F
    Order = apps.get_model('shop', 'Order')
    Order.objects.using(schema_editor.connection.alias).filter(notes='').exclude(internal_notes='').update(notes=F('internal_notes'))


class Migration(migrations.Migration):
    dependencies = [('shop', '0005_alter_category_options_category_parent_and_more')]
    operations = [migrations.RunPython(initialize, restore_notes)]
