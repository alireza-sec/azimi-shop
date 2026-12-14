"""Durable, bounded-response pagination shared by storefront and staff lists."""
import json
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Count
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.utils import timezone, translation
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import PermissionDenied, NotFound, ValidationError
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from .models import Product, Category, Order, ShippingAddress, ListRevision, ListSnapshot, ListSnapshotPage
from .serializers import ProductSerializer, CategorySerializer, OrderSerializer, ShippingAddressSerializer

RETENTION = timedelta(days=7)
SCOPES = {'products', 'categories', 'orders', 'addresses', 'crm-products', 'crm-categories', 'crm-orders', 'crm-users'}


def authorize(request, scope):
    if scope not in SCOPES:
        raise NotFound()
    if scope.startswith('crm-') and not (request.user.is_authenticated and request.user.is_active and request.user.is_staff):
        raise PermissionDenied()
    if scope in {'orders', 'addresses'} and not request.user.is_authenticated:
        raise PermissionDenied()
    return request.user if scope not in {'products', 'categories'} else None


def revision(scope, owner):
    key = f'{scope}:{owner.pk}' if scope in {'orders', 'addresses'} else scope
    return ListRevision.objects.filter(key=key).values_list('value', flat=True).first() or 0


def catalog(filters):
    qs = Product.objects.filter(is_disabled=False, quantity__gt=0, category__is_active=True).select_related('category').prefetch_related('images')
    slug = filters.get('category')
    if slug:
        selected = set(Category.objects.filter(slug=slug, is_active=True).values_list('pk', flat=True))
        frontier = selected
        while frontier:
            frontier = set(Category.objects.filter(parent_id__in=frontier, is_active=True).values_list('pk', flat=True)) - selected
            selected.update(frontier)
        qs = qs.filter(category_id__in=selected)
    for word in filters.get('search', '').split():
        qs = qs.filter(Q(name__icontains=word) | Q(description__icontains=word) | Q(category__name__icontains=word))
    ordering = {'asc': 'price', 'desc': '-price', 'name': 'name'}.get(filters.get('sort'), '-created_at')
    return qs.order_by(ordering, '-id')


def source(scope, owner, filters):
    if scope == 'products':
        return catalog(filters), ProductSerializer
    if scope == 'categories':
        return Category.objects.filter(is_active=True).annotate(product_count=Count('products', filter=Q(products__is_disabled=False, products__quantity__gt=0))).order_by('position', 'name', 'id'), CategorySerializer
    if scope == 'orders':
        return Order.objects.filter(user=owner).prefetch_related('items', 'history').order_by('-created_at', '-id'), OrderSerializer
    if scope == 'addresses':
        return ShippingAddress.objects.filter(user=owner).order_by('-is_default', 'id'), ShippingAddressSerializer
    if scope == 'crm-products':
        return Product.objects.select_related('category').order_by('-id'), None
    if scope == 'crm-categories':
        return Category.objects.order_by('position', 'name', 'id'), None
    if scope == 'crm-orders':
        return Order.objects.select_related('user').order_by('-created_at', '-id'), None
    return get_user_model().objects.order_by('-date_joined', '-id'), None


def serialize_page(scope, objects, serializer):
    if serializer:
        return json.loads(JSONRenderer().render(serializer(objects, many=True).data))
    with translation.override('fa'):
        return [render_to_string('shop/crm_snapshot_row.html', {'scope': scope, 'item': item}) for item in objects]


def has_changes(snapshot, owner):
    current = revision(snapshot.scope, owner)
    if current == snapshot.revision:
        return False
    # A change outside this filtered list should not produce a misleading notice.
    qs, serializer = source(snapshot.scope, owner, snapshot.filters)
    paginator = Paginator(qs, snapshot.page_size)
    if paginator.count != snapshot.total:
        return True
    for number in paginator.page_range:
        if serialize_page(snapshot.scope, paginator.page(number).object_list, serializer) != snapshot.pages.get(number=number).rows:
            return True
    ListSnapshot.objects.filter(pk=snapshot.pk, revision=snapshot.revision).update(revision=current)
    return False


@transaction.atomic
def create_snapshot(scope, owner, filters):
    current = revision(scope, owner)
    # Reuse unchanged snapshots; polling and refreshes do not duplicate stored rows.
    existing = ListSnapshot.objects.filter(scope=scope, owner=owner, filters=filters, revision=current, created_at__gt=timezone.now()-RETENTION).order_by('-created_at').first()
    if existing:
        return existing
    qs, serializer = source(scope, owner, filters)
    paginator = Paginator(qs, 20 if scope.startswith('crm-') else 12)
    snapshot = ListSnapshot.objects.create(scope=scope, owner=owner, filters=filters, revision=current, total=paginator.count, page_size=paginator.per_page)
    # Serialize one page at a time: server memory does not grow with the list.
    for number in paginator.page_range:
        objects = paginator.page(number).object_list
        rows = serialize_page(scope, objects, serializer)
        ListSnapshotPage.objects.create(snapshot=snapshot, number=number, rows=rows)
    return snapshot


def payload(snapshot, number=1):
    pages = max(1, (snapshot.total + snapshot.page_size - 1)//snapshot.page_size)
    try:
        number = int(number)
    except (TypeError, ValueError):
        raise ValidationError({'detail': 'شماره صفحه معتبر نیست.'})
    if number < 1 or number > pages:
        raise NotFound('صفحه پیدا نشد.')
    return {'snapshot': str(snapshot.pk), 'page': number, 'total_pages': pages, 'total': snapshot.total, 'page_size': snapshot.page_size,
            'created_at': snapshot.created_at.isoformat(), 'results': snapshot.pages.get(number=number).rows}


@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def list_pages(request, scope, snapshot_id=None):
    owner = authorize(request, scope)
    if snapshot_id is None:
        if request.method != 'POST':
            return Response({'detail': 'برای ساخت فهرست از POST استفاده کنید.'}, status=405)
        filters = {key: str(request.data.get(key, '')).strip()[:200] for key in ('search', 'category', 'sort')} if scope == 'products' else {}
        snapshot = create_snapshot(scope, owner, filters)
    else:
        snapshot = get_object_or_404(ListSnapshot, pk=snapshot_id, scope=scope, owner=owner)
        if snapshot.created_at <= timezone.now()-RETENTION:
            return Response({'detail': 'نسخه فهرست منقضی شده؛ برای دریافت نسخه تازه به‌روزرسانی کنید.', 'expired': True}, status=410)
        if request.query_params.get('check') == '1':
            response = Response({'changed': has_changes(snapshot, owner)})
            response['Cache-Control'] = 'private, no-store'
            return response
    response = Response(payload(snapshot, request.query_params.get('page', 1)))
    response['Cache-Control'] = 'private, no-store'
    return response


@api_view(['GET'])
@permission_classes([AllowAny])
def product_detail(request, slug):
    return Response(ProductSerializer(get_object_or_404(catalog({}), slug=slug)).data)


@api_view(['GET'])
@permission_classes([AllowAny])
def category_detail(request, slug):
    return Response(CategorySerializer(get_object_or_404(Category, slug=slug, is_active=True)).data)
