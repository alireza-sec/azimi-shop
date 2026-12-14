from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def copy_addresses(apps, schema_editor):
    Profile = apps.get_model('shop', 'CustomerProfile')
    Address = apps.get_model('shop', 'ShippingAddress')
    for profile in Profile.objects.using(schema_editor.connection.alias).exclude(address='').iterator():
        Address.objects.using(schema_editor.connection.alias).create(user_id=profile.user_id, label='آدرس اصلی', address=profile.address, is_default=True)


def restore_addresses(apps, schema_editor):
    Profile = apps.get_model('shop', 'CustomerProfile')
    Address = apps.get_model('shop', 'ShippingAddress')
    for address in Address.objects.using(schema_editor.connection.alias).filter(is_default=True).iterator():
        Profile.objects.using(schema_editor.connection.alias).filter(user_id=address.user_id).update(address=address.address)


class Migration(migrations.Migration):
    dependencies = [('shop', '0003_customerprofile')]
    operations = [
        migrations.CreateModel(name='ShippingAddress', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('label', models.CharField(blank=True, max_length=80)),
            ('address', models.TextField()),
            ('is_default', models.BooleanField(default=False)),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='shipping_addresses', to=settings.AUTH_USER_MODEL)),
        ], options={'ordering': ['id'], 'constraints': [models.UniqueConstraint(condition=models.Q(is_default=True), fields=('user',), name='one_default_shipping_address')]}),
        migrations.RunPython(copy_addresses, restore_addresses),
        migrations.RemoveField(model_name='customerprofile', name='address'),
    ]
