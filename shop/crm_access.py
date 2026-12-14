from functools import wraps

from django.http import HttpResponseForbidden
from django.shortcuts import redirect


STATUS_LABELS = {
    'pending': 'در انتظار تأیید',
    'confirmed': 'تأیید شده',
    'processing': 'در حال آماده‌سازی',
    'shipped': 'ارسال شده',
    'delivered': 'تحویل شده',
    'cancelled': 'لغو شده',
}


def crm_staff_required(view):
    @wraps(view)
    def guarded(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('/admin/login/?next=' + request.path)
        if not request.user.is_active or not request.user.is_staff:
            return HttpResponseForbidden('دسترسی به بخش مدیریت فقط برای کارکنان مجاز است.', content_type='text/plain; charset=utf-8')
        return view(request, *args, **kwargs)
    return guarded
