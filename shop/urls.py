from django.urls import path, re_path
from . import views
from . import pagination

urlpatterns = [
    path('', views.storefront, name='storefront'),
    re_path(r'^(?:home|categories|search|orders|account(?:/(?:orders|info|address))?|product/[^/]+)/?$', views.storefront, name='app-page'),
    path('crm/', views.crm, name='crm'),
    path('crm/logout/', views.crm_logout, name='crm-logout'),
    path('crm/<str:kind>/add/', views.crm_edit, name='crm-add'),
    path('crm/<str:kind>/<int:object_id>/edit/', views.crm_edit, name='crm-edit'),
    path('api/products/', views.products, name='products'),
    path('api/products/<slug:slug>/', pagination.product_detail, name='product-detail'),
    path('api/category/<slug:slug>/', pagination.category_detail, name='category-detail'),
    path('api/lists/<str:scope>/', pagination.list_pages, name='list-create'),
    path('api/lists/<str:scope>/<uuid:snapshot_id>/', pagination.list_pages, name='list-page'),
    path('api/store/', views.store_config, name='store-config'),
    path('api/frontend-version/', views.frontend_version, name='frontend-version'),
    path('api/categories/', views.categories, name='categories'),
    path('api/cart/', views.cart_detail, name='cart'),
    path('api/cart/items/', views.cart_items, name='cart-items'),
    path('api/orders/', views.orders, name='orders'),
    path('api/auth/register/', views.register, name='register'),
    path('api/auth/login/', views.login, name='login'),
    path('api/auth/logout/', views.logout, name='logout'),
    path('api/auth/me/', views.me, name='me'),
    path('api/account/profile/', views.profile, name='profile'),
    path('api/account/addresses/', views.shipping_addresses, name='addresses'),
    path('api/account/addresses/<int:address_id>/', views.shipping_addresses, name='address-edit'),
]
