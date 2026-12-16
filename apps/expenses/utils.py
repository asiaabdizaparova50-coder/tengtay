"""Чистые функции расчётов: деление сумм, балансы, минимизация переводов, конвертация.

Все вычисления — только Decimal, float запрещён.
"""
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN

from django.conf import settings

CENT = Decimal("0.01")


def q2(amount):
    """Округление до 2 знаков (деньги)."""
    return Decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)


def split_equal(amount, users):
    """Делит сумму поровну. Остаток копеек раздаётся первым участникам.

    Сумма долей всегда равна amount.
    """
    amount = q2(amount)
    users = list(users)
    n = len(users)
    if n == 0:
        return {}
    base = (amount / n).quantize(CENT, rounding=ROUND_DOWN)
    remainder = amount - base * n
    cents = int((remainder * 100).to_integral_value())
    result = {}
    for i, u in enumerate(users):
        result[u] = base + (CENT if i < cents else Decimal("0"))
    return result


def split_exact(amount, shares):
    """Точные суммы. Сумма долей строго равна сумме расхода."""
    amount = q2(amount)
    total = sum((q2(v) for v in shares.values()), Decimal("0"))
    if total != amount:
        raise ValueError("Сумма долей не равна сумме расхода")
    return {u: q2(v) for u, v in shares.items()}


def split_shares(amount, users, weights):
    """Деление по долям (например 2:1:1). Остаток отдаётся последнему."""
    amount = q2(amount)
    users = list(users)
    total_w = sum(Decimal(str(weights[u])) for u in users)
    if total_w <= 0:
        raise ValueError("Сумма долей должна быть больше нуля")
    result = {}
    allocated = Decimal("0")
    for i, u in enumerate(users):
        if i == len(users) - 1:
            result[u] = amount - allocated
        else:
            share = (amount * Decimal(str(weights[u])) / total_w).quantize(CENT, rounding=ROUND_DOWN)
            result[u] = share
            allocated += share
    return result


def split_percent(amount, users, percentages):
    """Деление по процентам. Сумма процентов = 100, остаток отдаётся последнему."""
    amount = q2(amount)
    users = list(users)
    total_p = sum(Decimal(str(percentages[u])) for u in users)
    if total_p != Decimal("100"):
        raise ValueError("Сумма процентов должна быть равна 100")
    result = {}
    allocated = Decimal("0")
    for i, u in enumerate(users):
        if i == len(users) - 1:
            result[u] = amount - allocated
        else:
            share = (amount * Decimal(str(percentages[u])) / Decimal("100")).quantize(CENT, rounding=ROUND_DOWN)
            result[u] = share
            allocated += share
    return result


def calculate_balances(group):
    """Баланс каждого участника: заплатил − своя доля. Учитываются только confirmed Payment.

    Плюс = ему должны, минус = он должен.
    """
    balances = {}
    for m in group.members.select_related("user"):
        balances[m.user] = Decimal("0")

    for expense in group.expenses.prefetch_related("splits"):
        if expense.paid_by in balances:
            balances[expense.paid_by] += expense.amount
        for s in expense.splits.all():
            if s.user in balances:
                balances[s.user] -= s.share

    for p in group.payments.filter(status="confirmed"):
        if p.from_user in balances:
            balances[p.from_user] += p.amount
        if p.to_user in balances:
            balances[p.to_user] -= p.amount

    return {u: q2(b) for u, b in balances.items()}


def settle(balances):
    """Жадный алгоритм минимизации переводов: должник → кредитор, min из двух, повторять."""
    debtors = [[u, -b] for u, b in balances.items() if b < 0]
    creditors = [[u, b] for u, b in balances.items() if b > 0]
    debtors.sort(key=lambda x: x[1], reverse=True)
    creditors.sort(key=lambda x: x[1], reverse=True)

    result = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        d_user, d_amt = debtors[i]
        c_user, c_amt = creditors[j]
        pay = min(d_amt, c_amt)
        if pay > 0:
            result.append({"from": d_user, "to": c_user, "amount": q2(pay)})
        debtors[i][1] -= pay
        creditors[j][1] -= pay
        if debtors[i][1] <= 0:
            i += 1
        if creditors[j][1] <= 0:
            j += 1
    return result


def user_summary(user):
    """«Мне должны» и «я должен» по всем группам пользователя."""
    from .models import Group

    owed_to_me = Decimal("0")
    i_owe = Decimal("0")
    groups = Group.objects.filter(members__user=user).prefetch_related("members__user", "expenses__splits", "payments")
    for g in groups:
        bal = calculate_balances(g).get(user, Decimal("0"))
        if bal > 0:
            owed_to_me += bal
        elif bal < 0:
            i_owe += -bal
    return {"owed_to_me": q2(owed_to_me), "i_owe": q2(i_owe)}


# --- Валюта и конвертация ---

def get_current_rate():
    """Последний успешный курс USD/KGS или None."""
    from .models import ExchangeRate
    return ExchangeRate.objects.filter(base_currency="USD", target_currency="KGS").order_by("-updated_at").first()


def convert_amount(amount, from_currency, to_currency, rate_obj=None):
    """Конвертация только для отображения. KGS до целого, USD до 2 знаков."""
    amount = Decimal(amount)
    if from_currency == to_currency:
        return q2(amount)
    if rate_obj is None:
        rate_obj = get_current_rate()
    r = Decimal(rate_obj.rate) if rate_obj else Decimal(str(settings.DEFAULT_USD_KGS_RATE))
    if from_currency == "USD" and to_currency == "KGS":
        return (amount * r).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    if from_currency == "KGS" and to_currency == "USD":
        return (amount / r).quantize(CENT, rounding=ROUND_HALF_UP)
    return q2(amount)


def format_money(amount, currency):
    """Формат «1 250 сом» / «$15.50»."""
    amount = Decimal(amount)
    if currency == "KGS":
        if amount == amount.to_integral_value():
            num = f"{int(amount):,}".replace(",", " ")
        else:
            num = f"{amount:,.2f}".replace(",", " ")
        return f"{num} сом"
    return f"${amount:,.2f}"
