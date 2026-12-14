from django import template
from shop.crm_access import STATUS_LABELS

register = template.Library()


@register.filter
def crm_status(value):
    return STATUS_LABELS.get(value, value)
