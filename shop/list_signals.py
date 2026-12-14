"""Revision changes commit/roll back with the same transaction as the edit."""
from django.contrib.auth import get_user_model
from django.db.models import F
from django.db.models.signals import post_save, post_delete
from .models import Category, Product, ProductImage, Order, OrderItem, OrderStatusHistory, ShippingAddress, ListRevision


def bump(key):
    ListRevision.objects.get_or_create(key=key)
    ListRevision.objects.filter(key=key).update(value=F('value') + 1)


def changed(sender, instance, raw=False, **kwargs):
    if raw:
        return
    if sender in (Product, ProductImage, Category):
        for key in ('products', 'categories', 'crm-products', 'crm-categories'):
            bump(key)
    elif sender in (Order, OrderItem, OrderStatusHistory):
        owner = instance.user_id if sender is Order else Order.objects.filter(pk=instance.order_id).values_list('user_id', flat=True).first()
        if owner:
            bump(f'orders:{owner}')
        bump('crm-orders')
    elif sender is ShippingAddress:
        bump(f'addresses:{instance.user_id}')
    else:
        bump('crm-users')
        bump('crm-orders')


for model in (Category, Product, ProductImage, Order, OrderItem, OrderStatusHistory, ShippingAddress, get_user_model()):
    post_save.connect(changed, sender=model, dispatch_uid=f'list-save-{model._meta.label}')
    post_delete.connect(changed, sender=model, dispatch_uid=f'list-delete-{model._meta.label}')
