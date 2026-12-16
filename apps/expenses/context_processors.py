"""Контекст-процессор: общие данные для всех шаблонов (языки, валюты, курс, бейдж меню)."""
from decimal import Decimal

from django.conf import settings

from .models import Group, Payment
from .utils import calculate_balances, get_current_rate


def global_context(request):
    ctx = {
        "LANGUAGES": settings.LANGUAGES,
        "CURRENCIES": [("KGS", "KGS"), ("USD", "USD")],
        "current_rate": get_current_rate(),
    }
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        count = 0
        for g in Group.objects.filter(members__user=user, is_archived=False):
            bal = calculate_balances(g).get(user, Decimal("0"))
            if bal < 0:
                count += 1
            elif Payment.objects.filter(group=g, from_user=user, status="pending").exists():
                count += 1
        ctx["nav_groups_badge"] = count
        ctx["user_profile"] = getattr(user, "profile", None)
    return ctx
