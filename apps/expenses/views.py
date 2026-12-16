"""Представления приложения expenses: главная, группы, расходы, баланс, платежи, люди."""
import json
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import GroupForm, ExpenseForm, PaymentForm
from .models import (
    Group, GroupMember, Expense, Split, Payment, ActivityLog, CATEGORY_EMOJI,
)
from .utils import (
    split_equal, split_exact, split_shares, split_percent,
    calculate_balances, settle, user_summary, format_money, convert_amount, get_current_rate,
)


# --- Вспомогательные функции ---

def log_activity(group, user, action, details=None):
    """Запись в журнал действий группы."""
    ActivityLog.objects.create(group=group, user=user, action=action, details=details or {})


def get_member_group_or_403(request, group_id):
    """Возвращает группу, если пользователь — участник, иначе 403."""
    group = get_object_or_404(Group, pk=group_id)
    if not group.members.filter(user=request.user).exists():
        return None, HttpResponseForbidden(_("Нет доступа к этой группе"))
    return group, None


def build_splits(expense, participants, split_type, data):
    """Создаёт доли расхода согласно типу деления."""
    users = list(participants)
    amount = expense.amount
    if split_type == "equal":
        shares = split_equal(amount, users)
    elif split_type == "exact":
        raw = {u: Decimal(str(data.get(f"exact_{u.pk}", "0")).replace(",", ".")) for u in users}
        shares = split_exact(amount, raw)
    elif split_type == "shares":
        raw = {u: Decimal(str(data.get(f"shares_{u.pk}", "1")).replace(",", ".")) for u in users}
        shares = split_shares(amount, users, raw)
    elif split_type == "percent":
        raw = {u: Decimal(str(data.get(f"percent_{u.pk}", "0")).replace(",", ".")) for u in users}
        shares = split_percent(amount, users, raw)
    else:
        shares = split_equal(amount, users)
    for u, share in shares.items():
        Split.objects.create(expense=expense, user=u, share=share)


# --- Главная ---

@login_required
def home(request):
    """Главная: приветствие, «мне должны»/«я должен», группы, последние расходы и действия."""
    user = request.user
    summary = user_summary(user)
    groups = Group.objects.filter(members__user=user, is_archived=False).prefetch_related("members__user")
    recent_expenses = Expense.objects.filter(group__members__user=user).select_related("group", "paid_by")[:5]
    recent_actions = ActivityLog.objects.filter(group__members__user=user).select_related("user", "group")[:5]
    has_groups = groups.exists()
    return render(request, "expenses/home.html", {
        "summary": summary,
        "groups": groups,
        "recent_expenses": recent_expenses,
        "recent_actions": recent_actions,
        "has_groups": has_groups,
        "onboarding": not has_groups,
    })


# --- Группы ---

@login_required
def group_list(request):
    """Список групп: поиск, сортировка, архив."""
    user = request.user
    q = request.GET.get("q", "").strip()
    tab = request.GET.get("tab", "active")
    groups = Group.objects.filter(members__user=user).prefetch_related("members__user")
    if tab == "archive":
        groups = groups.filter(is_archived=True)
    else:
        groups = groups.filter(is_archived=False)
    if q:
        groups = groups.filter(name__icontains=q)
    groups = sorted(groups, key=lambda g: g.last_activity, reverse=True)
    return render(request, "expenses/group_list.html", {"groups": groups, "q": q, "tab": tab})


@login_required
def group_create(request):
    """Создание группы."""
    user = request.user
    if Group.objects.filter(owner=user).count() >= settings.MAX_GROUPS_PER_USER:
        messages.error(request, _("Достигнут лимит групп"))
        return redirect("expenses:group_list")
    if request.method == "POST":
        form = GroupForm(request.POST)
        if form.is_valid():
            group = form.save(commit=False)
            group.owner = user
            group.save()
            GroupMember.objects.create(group=group, user=user)
            log_activity(group, user, "group_created", {"name": group.name})
            messages.success(request, _("Группа создана"))
            return redirect("expenses:group_detail", group_id=group.pk)
    else:
        form = GroupForm()
    return render(request, "expenses/group_create.html", {"form": form})


@login_required
def group_detail(request, group_id):
    """Страница группы с вкладками."""
    group, err = get_member_group_or_403(request, group_id)
    if err:
        return err
    GroupMember.objects.filter(group=group, user=request.user).update(last_visited=timezone.now())
    tab = request.GET.get("tab", "overview")
    balances = calculate_balances(group)
    my_balance = balances.get(request.user, Decimal("0"))
    expenses = group.expenses.select_related("paid_by").prefetch_related("splits__user")
    paginator = Paginator(expenses, 20)
    page = paginator.get_page(request.GET.get("page", 1))
    activities = group.activities.select_related("user")[:50]
    payments = group.payments.select_related("from_user", "to_user")
    members = group.members.select_related("user", "user__profile").order_by("joined_at")

    # Данные для диаграммы по категориям
    cat_totals = {}
    for e in group.expenses.all():
        cat_totals[e.category] = cat_totals.get(e.category, Decimal("0")) + e.amount
    category_names = dict(Expense._meta.get_field("category").choices)
    chart_total = sum(cat_totals.values(), Decimal("0"))
    category_stats = [
        {
            "key": key,
            "name": str(category_names.get(key, key)),
            "emoji": CATEGORY_EMOJI.get(key, "📦"),
            "amount": amount,
            "percentage": round(float(amount / chart_total * 100), 1) if chart_total else 0,
        }
        for key, amount in sorted(cat_totals.items(), key=lambda item: item[1], reverse=True)
    ]

    return render(request, "expenses/group_detail.html", {
        "group": group,
        "tab": tab,
        "balances": balances,
        "my_balance": my_balance,
        "page": page,
        "activities": activities,
        "payments": payments,
        "members": members,
        "category_stats": category_stats,
        "chart_labels": json.dumps([item["name"] for item in category_stats], ensure_ascii=False),
        "chart_data": json.dumps([float(item["amount"]) for item in category_stats]),
        "chart_percentages": json.dumps([item["percentage"] for item in category_stats]),
        "chart_total": chart_total,
        "is_owner": group.owner_id == request.user.id,
        "category_emoji": CATEGORY_EMOJI,
    })


@login_required
@require_POST
def invite_reset(request, group_id):
    """Сброс пригласительной ссылки (только владелец)."""
    group, err = get_member_group_or_403(request, group_id)
    if err:
        return err
    if group.owner_id != request.user.id:
        return HttpResponseForbidden(_("Только владелец может сбросить приглашение"))
    import uuid
    group.invite_code = uuid.uuid4()
    group.save(update_fields=["invite_code"])
    log_activity(group, request.user, "invite_reset")
    messages.success(request, _("Ссылка-приглашение обновлена"))
    return redirect("expenses:group_detail", group_id=group.pk)


@login_required
@require_POST
def member_remove(request, group_id, user_id):
    """Удаление участника (только владелец)."""
    group, err = get_member_group_or_403(request, group_id)
    if err:
        return err
    if group.owner_id != request.user.id:
        return HttpResponseForbidden(_("Только владелец может удалять участников"))
    member_user = get_object_or_404(User, pk=user_id)
    if member_user.id == group.owner_id:
        messages.error(request, _("Нельзя удалить владельца"))
        return redirect("expenses:group_detail", group_id=group.pk)
    if not group.members.filter(user=member_user).exists():
        return redirect("expenses:group_detail", group_id=group.pk)
    if calculate_balances(group).get(member_user, Decimal("0")) != 0:
        messages.error(request, _("Нельзя удалить участника с ненулевым балансом"))
        return redirect("expenses:group_detail", group_id=group.pk)
    GroupMember.objects.filter(group=group, user=member_user).delete()
    log_activity(group, request.user, "member_removed", {"user": member_user.username})
    messages.success(request, _("Участник удалён"))
    return redirect("expenses:group_detail", group_id=group.pk)


@login_required
@require_POST
def group_archive(request, group_id):
    """Архивирование группы (только владелец)."""
    group, err = get_member_group_or_403(request, group_id)
    if err:
        return err
    if group.owner_id != request.user.id:
        return HttpResponseForbidden(_("Только владелец может архивировать"))
    group.is_archived = not group.is_archived
    group.save(update_fields=["is_archived"])
    log_activity(group, request.user, "group_archived" if group.is_archived else "group_unarchived")
    messages.success(request, _("Статус архива изменён"))
    return redirect("expenses:group_detail", group_id=group.pk)


@login_required
@require_POST
def group_leave(request, group_id):
    """Выход из группы. Нельзя выйти с ненулевым балансом."""
    group, err = get_member_group_or_403(request, group_id)
    if err:
        return err
    bal = calculate_balances(group).get(request.user, Decimal("0"))
    if bal != 0:
        messages.error(request, _("Нельзя выйти из группы с ненулевым балансом"))
        return redirect("expenses:group_detail", group_id=group.pk)
    GroupMember.objects.filter(group=group, user=request.user).delete()
    log_activity(group, request.user, "member_left", {"user": request.user.username})
    messages.success(request, _("Вы вышли из группы"))
    return redirect("expenses:group_list")


@login_required
def join_group(request, code):
    """Вступление в группу по ссылке. Повторное вступление не создаёт дубль."""
    group = get_object_or_404(Group, invite_code=code)
    if group.members.filter(user=request.user).exists():
        messages.info(request, _("Вы уже участник этой группы"))
        return redirect("expenses:group_detail", group_id=group.pk)
    if group.members.count() >= settings.MAX_MEMBERS_PER_GROUP:
        messages.error(request, _("В группе достигнут лимит участников"))
        return redirect("expenses:group_list")
    GroupMember.objects.create(group=group, user=request.user)
    log_activity(group, request.user, "member_joined", {"user": request.user.username})
    messages.success(request, _("Вы присоединились к группе"))
    return redirect("expenses:group_detail", group_id=group.pk)


# --- Расходы ---

@login_required
def expense_add(request, group_id):
    """Добавление расхода."""
    group, err = get_member_group_or_403(request, group_id)
    if err:
        return err
    if group.is_archived:
        messages.error(request, _("В архивной группе нельзя добавлять расходы"))
        return redirect("expenses:group_detail", group_id=group.pk)
    if request.method == "POST":
        form = ExpenseForm(request.POST, user=request.user, group=group)
        if form.is_valid():
            # Защита от двойной отправки: дубликат за 10 секунд
            recent = Expense.objects.filter(
                group=group, paid_by=request.user,
                title=form.cleaned_data["title"], amount=form.cleaned_data["amount"],
                created_at__gte=timezone.now() - timedelta(seconds=10),
            ).exists()
            if recent:
                messages.warning(request, _("Похожий расход уже добавлен"))
                return redirect("expenses:group_detail", group_id=group.pk)
            try:
                with transaction.atomic():
                    expense = Expense.objects.create(
                        group=group, title=form.cleaned_data["title"],
                        amount=form.cleaned_data["amount"], paid_by=form.cleaned_data["paid_by"],
                        category=form.cleaned_data["category"], split_type=form.cleaned_data["split_type"],
                    )
                    build_splits(expense, form.cleaned_data["participants"],
                                 form.cleaned_data["split_type"], request.POST)
                log_activity(group, request.user, "expense_added",
                             {"title": expense.title, "amount": str(expense.amount)})
                messages.success(request, _("Расход добавлен"))
                return redirect("expenses:group_detail", group_id=group.pk)
            except ValueError as e:
                messages.error(request, str(e))
    else:
        form = ExpenseForm(user=request.user, group=group)
    return render(request, "expenses/expense_form.html", {"form": form, "group": group, "is_edit": False})


@login_required
def expense_edit(request, expense_id):
    """Редактирование расхода (автор или владелец группы)."""
    expense = get_object_or_404(Expense, pk=expense_id)
    group = expense.group
    if not group.members.filter(user=request.user).exists():
        return HttpResponseForbidden(_("Нет доступа"))
    if expense.paid_by_id != request.user.id and group.owner_id != request.user.id:
        return HttpResponseForbidden(_("Редактировать может автор или владелец"))
    if request.method == "POST":
        form = ExpenseForm(request.POST, user=request.user, group=group)
        if form.is_valid():
            try:
                with transaction.atomic():
                    expense.title = form.cleaned_data["title"]
                    expense.amount = form.cleaned_data["amount"]
                    expense.paid_by = form.cleaned_data["paid_by"]
                    expense.category = form.cleaned_data["category"]
                    expense.split_type = form.cleaned_data["split_type"]
                    expense.save()
                    expense.splits.all().delete()
                    build_splits(expense, form.cleaned_data["participants"],
                                 form.cleaned_data["split_type"], request.POST)
                log_activity(group, request.user, "expense_edited", {"title": expense.title})
                messages.success(request, _("Расход обновлён"))
                return redirect("expenses:group_detail", group_id=group.pk)
            except ValueError as e:
                messages.error(request, str(e))
    else:
        form = ExpenseForm(user=request.user, group=group, initial={
            "group": group, "title": expense.title, "amount": expense.amount,
            "category": expense.category, "paid_by": expense.paid_by,
            "participants": [s.user for s in expense.splits.all()],
            "split_type": expense.split_type,
        })
    return render(request, "expenses/expense_form.html", {"form": form, "group": group, "is_edit": True, "expense": expense})


@login_required
@require_POST
def expense_delete(request, expense_id):
    """Удаление расхода (автор или владелец)."""
    expense = get_object_or_404(Expense, pk=expense_id)
    group = expense.group
    if not group.members.filter(user=request.user).exists():
        return HttpResponseForbidden(_("Нет доступа"))
    if expense.paid_by_id != request.user.id and group.owner_id != request.user.id:
        return HttpResponseForbidden(_("Удалять может автор или владелец"))
    title = expense.title
    expense.delete()
    log_activity(group, request.user, "expense_deleted", {"title": title})
    messages.success(request, _("Расход удалён"))
    return redirect("expenses:group_detail", group_id=group.pk)


# --- Баланс и расчёты ---

@login_required
def settle_view(request, group_id):
    """Страница расчётов: кто кому должен, минимизация переводов, реквизиты."""
    group, err = get_member_group_or_403(request, group_id)
    if err:
        return err
    balances = calculate_balances(group)
    transfers = settle(balances)
    payments = group.payments.select_related("from_user", "to_user")
    return render(request, "expenses/settle.html", {
        "group": group,
        "balances": balances,
        "transfers": transfers,
        "payments": payments,
    })


@login_required
@require_POST
def payment_add(request, group_id):
    """Должник нажимает «Я оплатил» — создаётся pending-платёж."""
    group, err = get_member_group_or_403(request, group_id)
    if err:
        return err
    to_user_id = request.POST.get("to_user")
    amount = request.POST.get("amount", "").replace(",", ".")
    to_user = get_object_or_404(User, pk=to_user_id)
    try:
        amount = Decimal(amount)
    except Exception:
        messages.error(request, _("Некорректная сумма"))
        return redirect("expenses:settle", group_id=group.pk)
    # Платёж не может превышать текущий долг
    bal = calculate_balances(group).get(request.user, Decimal("0"))
    if bal >= 0:
        messages.error(request, _("У вас нет долга в этой группе"))
        return redirect("expenses:settle", group_id=group.pk)
    if amount > -bal:
        messages.error(request, _("Платёж не может превышать текущий долг"))
        return redirect("expenses:settle", group_id=group.pk)
    Payment.objects.create(group=group, from_user=request.user, to_user=to_user, amount=amount, status="pending")
    log_activity(group, request.user, "payment_created", {"amount": str(amount), "to": to_user.username})
    messages.success(request, _("Платёж отправлен на подтверждение"))
    return redirect("expenses:settle", group_id=group.pk)


@login_required
@require_POST
def payment_confirm(request, payment_id):
    """Подтвердить платёж может только получатель."""
    payment = get_object_or_404(Payment, pk=payment_id)
    if payment.to_user_id != request.user.id:
        return HttpResponseForbidden(_("Подтвердить может только получатель"))
    payment.status = "confirmed"
    payment.confirmed_at = timezone.now()
    payment.save(update_fields=["status", "confirmed_at"])
    log_activity(payment.group, request.user, "payment_confirmed", {"amount": str(payment.amount)})
    messages.success(request, _("Платёж подтверждён"))
    return redirect("expenses:settle", group_id=payment.group_id)


@login_required
@require_POST
def payment_reject(request, payment_id):
    """Отклонить платёж может только получатель."""
    payment = get_object_or_404(Payment, pk=payment_id)
    if payment.to_user_id != request.user.id:
        return HttpResponseForbidden(_("Отклонить может только получатель"))
    payment.status = "rejected"
    payment.save(update_fields=["status"])
    log_activity(payment.group, request.user, "payment_rejected", {"amount": str(payment.amount)})
    messages.info(request, _("Платёж отклонён"))
    return redirect("expenses:settle", group_id=payment.group_id)


# --- Люди ---

@login_required
def people(request):
    """Люди из моих групп и общий долг конкретному человеку с разбивкой по группам."""
    user = request.user
    groups = Group.objects.filter(members__user=user).prefetch_related("members__user")
    people_map = {}
    for g in groups:
        balances = calculate_balances(g)
        my_bal = balances.get(user, Decimal("0"))
        for m in g.members.select_related("user"):
            other = m.user
            if other.id == user.id:
                continue
            entry = people_map.setdefault(other.id, {"user": other, "groups": []})
            # Мой баланс с этим человеком в группе (упрощённо: мой общий баланс группы)
            entry["groups"].append({"group": g, "balance": my_bal})
    return render(request, "expenses/people.html", {"people": list(people_map.values())})


# --- Настройки языка и валюты ---

@login_required
@require_POST
def set_language(request, lang):
    """Смена языка интерфейса."""
    if lang in ("ky", "ru", "en"):
        profile = request.user.profile
        profile.language = lang
        profile.save(update_fields=["language"])
        translation.activate(lang)
    return redirect(request.META.get("HTTP_REFERER", "expenses:home"))


@login_required
@require_POST
def set_currency(request, currency):
    """Смена валюты отображения (не меняет реальные долги)."""
    if currency in ("KGS", "USD"):
        profile = request.user.profile
        profile.preferred_currency = currency
        profile.save(update_fields=["preferred_currency"])
    return redirect(request.META.get("HTTP_REFERER", "expenses:home"))


# --- API: живой предпросмотр долей ---

@login_required
def api_split_preview(request, group_id):
    """JSON-предпросмотр «кто сколько платит» для формы расхода."""
    group, err = get_member_group_or_403(request, group_id)
    if err:
        return JsonResponse({"error": "forbidden"}, status=403)
    try:
        amount = Decimal(str(request.GET.get("amount", "0")).replace(",", "."))
    except Exception:
        amount = Decimal("0")
    user_ids = request.GET.getlist("users")
    users = list(User.objects.filter(pk__in=user_ids))
    split_type = request.GET.get("split_type", "equal")
    if not users or amount <= 0:
        return JsonResponse({"splits": []})
    try:
        if split_type == "equal":
            shares = split_equal(amount, users)
        else:
            shares = split_equal(amount, users)
    except Exception:
        shares = {}
    return JsonResponse({"splits": [
        {"user": u.first_name or u.username, "share": str(shares.get(u, 0))} for u in users
    ]})


# --- Страницы ошибок ---

def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)
