"""Сигналы: автоматическое создание профиля при регистрации."""
from django.contrib.auth.models import User
from django.contrib.auth.signals import user_login_failed, user_logged_in
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import LoginActivity, Profile


@receiver(post_save, sender=User)
def create_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.create(user=instance)


@receiver(user_logged_in)
def record_login(sender, request, user, **kwargs):
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    ip_address = x_forwarded_for.split(",")[0].strip() if x_forwarded_for else request.META.get("REMOTE_ADDR")
    LoginActivity.objects.create(
        user=user,
        ip_address=ip_address,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:500],
    )
