from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.shortcuts import get_object_or_404, render, redirect
from django import forms
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils import translation
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils.cache import get_conditional_response
from django.template.loader import render_to_string
from .frontend import release_config
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from .models import Category, Product, Cart, CartItem, Order, CustomerProfile, ShippingAddress, StoreSettings, DeliveryMethod, FeaturedBanner
from .serializers import CategorySerializer, ProductSerializer, CartSerializer, OrderSerializer, ProfileSerializer, ShippingAddressSerializer, CheckoutSerializer, StoreSettingsSerializer, DeliveryMethodSerializer, FeaturedBannerSerializer
from .services import CheckoutError, create_order_from_cart, change_order_status
from .crm_access import crm_staff_required, STATUS_LABELS


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['category', 'name', 'slug', 'description', 'price', 'compare_at_price',
                  'quantity', 'is_disabled', 'image_url', 'sku', 'unit']
        labels = {
            'category': 'دسته‌بندی', 'name': 'نام محصول', 'slug': 'شناسه نشانی',
            'description': 'توضیحات', 'price': 'قیمت (تومان)', 'compare_at_price': 'قیمت پیش از تخفیف (تومان)',
            'quantity': 'موجودی', 'is_disabled': 'غیرفعال', 'image_url': 'نشانی تصویر',
            'sku': 'کد کالا', 'unit': 'واحد فروش',
        }
        error_messages = {'sku': {'unique': 'این کد کالا قبلاً ثبت شده است.'}, 'slug': {'unique': 'این شناسه نشانی قبلاً ثبت شده است.'}}

    def clean(self):
        data = super().clean()
        for name in ['price', 'compare_at_price']:
            if data.get(name) is not None and data[name] < 0:
                self.add_error(name, 'قیمت نمی‌تواند منفی باشد.')
        return data


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'slug', 'is_active', 'parent', 'position']
        labels = {'name': 'نام دسته‌بندی', 'slug': 'شناسه نشانی', 'is_active': 'فعال', 'parent': 'دسته‌بندی والد', 'position': 'ترتیب نمایش'}
        error_messages = {'slug': {'unique': 'این شناسه نشانی قبلاً ثبت شده است.'}}


class OrderUpdateForm(forms.Form):
    status = forms.ChoiceField(label='وضعیت سفارش', choices=list(STATUS_LABELS.items()))
    internal_notes = forms.CharField(label='یادداشت داخلی', required=False, widget=forms.Textarea(attrs={'rows': 5}))


def storefront(request):
    return render(request, 'shop/app.html', {'frontend_release': release_config()})


def frontend_version(request):
    config = release_config()
    response = JsonResponse(config)
    response['Cache-Control'] = 'no-cache'
    response['ETag'] = f'"{config["version"]}"'
    return get_conditional_response(request, etag=response['ETag'], response=response)


@crm_staff_required
@translation.override('fa')
def crm(request):
    context = {
        'products': Product.objects.select_related('category').order_by('-id')[:20],
        'categories': Category.objects.order_by('position', 'name', 'id')[:20],
        'orders': Order.objects.select_related('user').order_by('-created_at', '-id')[:20],
        'users': User.objects.order_by('-date_joined', '-id')[:20],
        'product_total': Product.objects.count(), 'order_total': Order.objects.count(),
        'user_total': User.objects.count(), 'pending_total': Order.objects.filter(status='pending').count(),
    }
    return render(request, 'shop/crm.html', context)


@crm_staff_required
@require_POST
def crm_logout(request):
    auth_logout(request)
    return redirect('/')


@crm_staff_required
@translation.override('fa')
def crm_edit(request, kind, object_id=None):
    if kind not in {'product', 'category', 'order'}:
        return redirect('/crm/')
    if kind == 'order':
        if object_id is None:
            return redirect('/crm/')
        order = get_object_or_404(Order, pk=object_id)
        form = OrderUpdateForm(request.POST if request.method == 'POST' else None, initial={'status': order.status, 'internal_notes': order.internal_notes})
        if request.method == 'POST' and form.is_valid():
            try:
                change_order_status(order_id=order.pk, new_status=form.cleaned_data['status'], actor=request.user, internal_notes=form.cleaned_data['internal_notes'])
                return redirect('/crm/')
            except ValidationError:
                form.add_error(None, 'این تغییر وضعیت مجاز نیست. سفارش لغوشده یا تحویل‌شده قابل بازگشایی نیست و سفارش ارسال‌شده قابل لغو نیست.')
        return render(request, 'shop/order_editor.html', {'order': order, 'form': form})
    model = Product if kind == 'product' else Category
    instance = get_object_or_404(model, pk=object_id) if object_id else None
    form = (ProductForm if kind == 'product' else CategoryForm)(
        request.POST if request.method == 'POST' else None, instance=instance
    )
    modal = kind == 'product' and object_id is None and request.headers.get('X-CRM-Modal') == 'product'
    if request.method == 'POST' and form.is_valid():
        instance = form.save(commit=False)
        if kind == 'product':
            instance.save(stock_actor=request.user)
        else:
            instance.save()
        if modal:
            response = JsonResponse({'row_html': render_to_string('shop/crm_product_row.html', {'item': instance}, request=request), 'product_count': Product.objects.count()}, status=201)
            response['Cache-Control'] = 'private, no-store'
            return response
        return redirect('/crm/')
    if modal:
        response = JsonResponse({'html': render_to_string('shop/crm_product_fields.html', {'form': form}, request=request)}, status=422 if request.method == 'POST' else 200)
        response['Cache-Control'] = 'private, no-store'
        return response
    return render(request, 'shop/crm_form.html', {'form': form, 'kind': {'product': 'محصول', 'category': 'دسته‌بندی'}[kind], 'object': instance})


@api_view(['GET'])
@permission_classes([AllowAny])
def products(request):
    queryset = Product.objects.filter(
        is_disabled=False, quantity__gt=0, category__is_active=True
    ).select_related('category').prefetch_related('images')
    category = request.query_params.get('category')
    search = request.query_params.get('search')
    if category:
        roots = set(Category.objects.filter(slug=category, is_active=True).values_list('id', flat=True))
        selected = set(roots)
        while roots:
            roots = set(Category.objects.filter(parent_id__in=roots, is_active=True).values_list('id', flat=True)) - selected
            selected.update(roots)
        queryset = queryset.filter(category_id__in=selected)
    if search:
        queryset = queryset.filter(name__icontains=search)
    return Response(ProductSerializer(queryset, many=True).data)


@api_view(['GET'])
@permission_classes([AllowAny])
def categories(request):
    return Response(CategorySerializer(Category.objects.filter(is_active=True), many=True).data)


@api_view(['GET'])
@permission_classes([AllowAny])
def store_config(request):
    now = timezone.now()
    banners = FeaturedBanner.objects.filter(is_active=True).filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now)).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now)).filter(Q(product__isnull=True) | Q(product__is_disabled=False, product__quantity__gt=0, product__category__is_active=True)).filter(Q(category__isnull=True) | Q(category__is_active=True)).select_related('product', 'category')
    response = Response({
        'store': StoreSettingsSerializer(StoreSettings.objects.filter(pk=1).first() or StoreSettings()).data,
        'delivery_methods': DeliveryMethodSerializer(DeliveryMethod.objects.filter(is_active=True), many=True).data,
        'banners': FeaturedBannerSerializer(banners, many=True).data,
    })
    response['Cache-Control'] = 'no-cache'
    return response


def _cart_for(user):
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def cart_detail(request):
    return Response(CartSerializer(_cart_for(request.user)).data)


@api_view(['POST', 'PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def cart_items(request):
    cart = _cart_for(request.user)
    product_id = request.data.get('product_id')
    item = CartItem.objects.filter(cart=cart, product_id=product_id).first()
    if request.method == 'DELETE':
        if item:
            item.delete()
        return Response(CartSerializer(cart).data)
    try:
        product = Product.objects.get(pk=product_id)
        quantity = int(request.data.get('quantity', 1))
    except (Product.DoesNotExist, TypeError, ValueError):
        return Response({'detail': 'A valid product and quantity are required.'}, status=400)
    if not product.is_available or quantity < 1 or quantity > product.quantity:
        return Response({'detail': 'The requested quantity is not available.'}, status=400)
    if item:
        item.quantity = quantity if request.method == 'PATCH' else min(item.quantity + quantity, product.quantity)
        item.save(update_fields=['quantity'])
    else:
        CartItem.objects.create(cart=cart, product=product, quantity=quantity)
    return Response(CartSerializer(cart).data, status=status.HTTP_201_CREATED)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def orders(request):
    if request.method == 'GET':
        return Response(OrderSerializer(request.user.orders.prefetch_related('items', 'history'), many=True).data)
    checkout = CheckoutSerializer(data=request.data)
    checkout.is_valid(raise_exception=True)
    try:
        order = create_order_from_cart(
            user=request.user,
            **checkout.validated_data,
        )
    except CheckoutError as error:
        return Response({'detail': str(error)}, status=400)
    return Response(OrderSerializer(order).data, status=201)


@api_view(['POST'])
@permission_classes([AllowAny])
@csrf_protect
def register(request):
    username = request.data.get('username', '')
    password = request.data.get('password', '')
    first_name = request.data.get('first_name', '')
    if not all(isinstance(value, str) for value in (username, password, first_name)):
        return Response({'detail': 'Enter a valid username, password, and name.'}, status=400)
    username = User.normalize_username(username.strip())
    first_name = first_name.strip()
    user = User(username=username, first_name=first_name)
    try:
        user.clean_fields(exclude={'password'})
        validate_password(password, user)
    except ValidationError as error:
        return Response({'detail': ' '.join(error.messages)}, status=400)
    user.set_password(password)
    user, created = User.objects.get_or_create(username=username, defaults={
        'password': user.password, 'first_name': first_name,
    })
    if not created:
        return Response({'detail': 'This username is already registered.'}, status=400)
    auth_login(request._request, user, backend='django.contrib.auth.backends.ModelBackend')
    return Response({'authenticated': True, 'username': user.username, 'is_staff': user.is_staff}, status=201)


@api_view(['POST'])
@permission_classes([AllowAny])
@csrf_protect
def login(request):
    username = request.data.get('username', '')
    password = request.data.get('password', '')
    if not isinstance(username, str) or not isinstance(password, str):
        return Response({'detail': 'Invalid username or password.'}, status=400)
    user = authenticate(request._request, username=username, password=password)
    if not user:
        return Response({'detail': 'Invalid username or password.'}, status=400)
    auth_login(request._request, user)
    return Response({'authenticated': True, 'username': user.username, 'is_staff': user.is_staff})


@api_view(['POST'])
@permission_classes([AllowAny])
def logout(request):
    auth_logout(request)
    return Response({'detail': 'Logged out.'})


@api_view(['GET'])
@permission_classes([AllowAny])
def me(request):
    if not request.user.is_authenticated:
        return Response({'authenticated': False})
    return Response({'authenticated': True, 'username': request.user.username, 'is_staff': request.user.is_staff})


@api_view(['GET', 'PATCH'])
@permission_classes([IsAuthenticated])
def profile(request):
    if request.method == 'PATCH':
        serializer = ProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            User.objects.select_for_update().get(pk=request.user.pk)
            customer, _ = CustomerProfile.objects.get_or_create(user=request.user)
            user_fields = []
            for name, value in serializer.validated_data.items():
                if name in {'first_name', 'last_name', 'email'}:
                    setattr(request.user, name, value)
                    user_fields.append(name)
                elif name == 'address':
                    # Keep the earlier profile API compatible with the address book.
                    default = ShippingAddress.objects.filter(user=request.user, is_default=True).first()
                    if default:
                        default.address = value
                        default.save(update_fields=['address'])
                    elif value:
                        ShippingAddress.objects.create(user=request.user, address=value, is_default=True)
                else:
                    setattr(customer, name, value)
            if user_fields:
                request.user.save(update_fields=user_fields)
            customer.save()
    else:
        customer = CustomerProfile.objects.filter(user=request.user).first()
    compact = request.query_params.get('compact') == '1'
    addresses = list(ShippingAddress.objects.filter(user=request.user, **({'is_default': True} if compact else {})))
    return Response({
        'first_name': request.user.first_name,
        'last_name': request.user.last_name,
        'email': request.user.email,
        'phone': customer.phone if customer else '',
        'address': next((item.address for item in addresses if item.is_default), ''),
        'addresses': ShippingAddressSerializer(addresses, many=True).data,
        'default_address': ShippingAddressSerializer(next((a for a in addresses if a.is_default), None)).data if any(a.is_default for a in addresses) else None,
    })


@api_view(['GET', 'POST', 'PATCH'])
@permission_classes([IsAuthenticated])
def shipping_addresses(request, address_id=None):
    if request.method == 'GET':
        return Response(ShippingAddressSerializer(ShippingAddress.objects.filter(user=request.user), many=True).data)
    if (request.method == 'PATCH') != (address_id is not None):
        return Response({'detail': 'Invalid address operation.'}, status=405)
    with transaction.atomic():
        # Serialize address writes for this customer, including their first address.
        User.objects.select_for_update().get(pk=request.user.pk)
        instance = get_object_or_404(ShippingAddress, user=request.user, pk=address_id) if address_id else None
        serializer = ShippingAddressSerializer(instance, data=request.data, partial=instance is not None)
        serializer.is_valid(raise_exception=True)
        make_default = serializer.validated_data.get('is_default', False) or not ShippingAddress.objects.filter(user=request.user).exists()
        if make_default:
            ShippingAddress.objects.filter(user=request.user, is_default=True).update(is_default=False)
        # A default can only be replaced by choosing another address, never unset alone.
        serializer.save(user=request.user, is_default=make_default or bool(instance and instance.is_default))
        data = ShippingAddressSerializer([serializer.instance] if request.query_params.get('compact') == '1' else ShippingAddress.objects.filter(user=request.user), many=True).data
    return Response(data, status=201 if instance is None else 200)
