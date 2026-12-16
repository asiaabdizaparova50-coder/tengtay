"""Утилиты аккаунтов."""
from django.utils.translation import gettext_lazy as _


def get_display_name(user):
    """Возвращает отображаемое имя пользователя."""
    if not user:
        return str(_("Удалённый пользователь"))
    return user.first_name or user.username
