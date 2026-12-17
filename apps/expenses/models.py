"""Модели приложения expenses: группы, участники, расходы, доли, платежи, история, курс."""
import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

CURRENCY_CHOICES = [("KGS", "KGS"), ("USD", "USD")]

CATEGORY_CHOICES = [
    ("food", _("Еда")),
    ("taxi", _("Такси")),
    ("housing", _("Жильё")),
    ("entertainment", _("Развлечения")),
    ("other", _("Другое")),
]
CATEGORY_EMOJI = {"food": "🍕", "taxi": "🚕", "housing": "🏠", "entertainment": "🎉", "other": "📦"}

SPLIT_CHOICES = [
    ("equal", _("Поровну")),
    ("exact", _("Точные суммы")),
    ("shares", _("Доли")),
    ("percent", _("Проценты")),
]


class Group(models.Model):
    """Группа совместных расходов."""
    name = models.CharField(max_length=120, verbose_name=_("Название"))
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_groups")
    invite_code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    color = models.CharField(max_length=7, default="#4F46E5")
    emoji = models.CharField(max_length=8, default="👥")
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="KGS")
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    @property
    def members_count(self):
        return self.members.count()

    @property
    def expenses_count(self):
        return self.expenses.count()

    @property
    def last_activity(self):
        last_exp = self.expenses.order_by("-created_at").first()
        last_act = self.activities.order_by("-created_at").first()
        dates = [d for d in [last_exp.created_at if last_exp else None,
                             last_act.created_at if last_act else None] if d]
        return max(dates) if dates else self.created_at


class GroupMember(models.Model):
    """Участник группы."""
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="group_memberships")
    joined_at = models.DateTimeField(auto_now_add=True)
    last_visited = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("group", "user")
        ordering = ["joined_at"]

    def __str__(self):
        return f"{self.user} в {self.group}"


class Expense(models.Model):
    """Расход в группе. Сумма хранится в валюте группы."""
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="expenses")
    title = models.CharField(max_length=200, verbose_name=_("Название"))
    amount = models.DecimalField(max_digits=12, decimal_places=2, verbose_name=_("Сумма"))
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="paid_expenses")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    split_type = models.CharField(max_length=10, choices=SPLIT_CHOICES, default="equal")
    receipt = models.ImageField(upload_to="receipts/", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} — {self.amount} {self.group.currency}"

    @property
    def category_emoji(self):
        return CATEGORY_EMOJI.get(self.category, "📦")


class Split(models.Model):
    """Доля участника в расходе."""
    expense = models.ForeignKey(Expense, on_delete=models.CASCADE, related_name="splits")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="splits")
    share = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.user} — {self.share}"


class Payment(models.Model):
    """Денежный перевод между участниками с подтверждением."""
    STATUS_CHOICES = [
        ("pending", _("Ожидает")),
        ("confirmed", _("Подтверждён")),
        ("rejected", _("Отклонён")),
    ]
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="payments")
    from_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payments_sent")
    to_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payments_received")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.from_user} → {self.to_user}: {self.amount}"


class ActivityLog(models.Model):
    """Журнал действий в группе."""
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="activities")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="activities")
    action = models.CharField(max_length=50)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.action} ({self.group})"


class Notification(models.Model):
    """Внутрисистемное уведомление пользователя."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=200)
    message = models.TextField(blank=True)
    url = models.CharField(max_length=500, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user}: {self.title}"


class ExchangeRate(models.Model):
    """История курсов валют. Для конвертации берётся последний успешный USD/KGS."""
    base_currency = models.CharField(max_length=3, default="USD")
    target_currency = models.CharField(max_length=3, default="KGS")
    rate = models.DecimalField(max_digits=14, decimal_places=4)
    source = models.CharField(max_length=120, blank=True)
    updated_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"1 {self.base_currency} = {self.rate} {self.target_currency}"


# --- NICE-модели ---

class ExpenseComment(models.Model):
    """Комментарий к расходу."""
    expense = models.ForeignKey(Expense, on_delete=models.CASCADE, related_name="comments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class RecurringExpense(models.Model):
    """Повторяющийся расход."""
    INTERVAL_CHOICES = [("weekly", _("Еженедельно")), ("monthly", _("Ежемесячно"))]
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name="recurring")
    title = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    interval = models.CharField(max_length=20, choices=INTERVAL_CHOICES, default="monthly")
    next_run = models.DateField()
    active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.title} ({self.interval})"
