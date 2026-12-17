"""Модели аккаунтов: профиль пользователя."""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

AVATAR_COLORS = [
    ("#4F46E5", "Indigo"),
    ("#10B981", "Emerald"),
    ("#F59E0B", "Amber"),
    ("#EF4444", "Red"),
    ("#8B5CF6", "Violet"),
    ("#0EA5E9", "Sky"),
    ("#EC4899", "Pink"),
    ("#14B8A6", "Teal"),
]


class Profile(models.Model):
    """Профиль: язык, валюта отображения, реквизиты, цвет аватара."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    avatar_color = models.CharField(max_length=7, default="#4F46E5")
    avatar_image = models.ImageField(
        _("Фото профиля"),
        upload_to="profiles/avatars/",
        blank=True,
    )
    phone = models.CharField(max_length=32, blank=True)
    payment_info = models.TextField(blank=True, help_text=_("Реквизиты для перевода (карта, телефон, банк)"))
    language = models.CharField(max_length=2, choices=[("ky", "Кыргызча"), ("ru", "Русский"), ("en", "English")], default="ru")
    preferred_currency = models.CharField(max_length=3, choices=[("KGS", "KGS"), ("USD", "USD")], default="KGS")
    two_factor_secret = models.CharField(max_length=64, blank=True)
    two_factor_enabled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Профиль {self.user.username}"

    @property
    def initial(self):
        name = self.user.first_name or self.user.username
        return name[:1].upper()


class LoginActivity(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="login_activity")
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    user_agent = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
