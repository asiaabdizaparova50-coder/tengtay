"""Представления аккаунтов: вход, регистрация, выход, профиль, сброс пароля."""
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import User
from django.contrib.auth.views import PasswordResetView, PasswordResetConfirmView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from .forms import RegisterForm, ProfileForm, StyledPasswordChangeForm


def register_view(request):
    """Регистрация нового пользователя."""
    if request.user.is_authenticated:
        return redirect("expenses:home")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, _("Добро пожаловать в Тең-Тай!"))
            return redirect(request.GET.get("next") or "expenses:home")
    else:
        form = RegisterForm()
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile_view(request):
    """Страница профиля."""
    return render(request, "accounts/profile.html", {"profile": request.user.profile})


@login_required
def profile_edit_view(request):
    """Редактирование профиля и смена пароля."""
    profile = request.user.profile
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=profile)
        old_avatar_name = profile.avatar_image.name
        old_avatar_storage = profile.avatar_image.storage
        if form.is_valid():
            form.save()
            if old_avatar_name and old_avatar_name != profile.avatar_image.name:
                old_avatar_storage.delete(old_avatar_name)
            translation.activate(profile.language)
            messages.success(request, _("Профиль сохранён"))
            return redirect("accounts:profile")
    else:
        form = ProfileForm(instance=profile)
    password_form = StyledPasswordChangeForm(user=request.user)
    return render(request, "accounts/profile_edit.html", {"form": form, "password_form": password_form})


@login_required
@require_POST
def profile_delete_view(request):
    """Удаление аккаунта: имя заменяется на «Удалённый пользователь», история сохраняется."""
    user = request.user
    deleted_name = str(_("Удалённый пользователь"))
    user.first_name = deleted_name
    user.username = f"deleted_{user.pk}"
    user.email = ""
    user.is_active = False
    user.set_unusable_password()
    user.save()
    logout(request)
    messages.info(request, _("Аккаунт удалён. Финансовая история сохранена."))
    return redirect("accounts:login")


def logout_view(request):
    """Выход из аккаунта."""
    logout(request)
    return redirect("accounts:login")


class CustomPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/password_reset_email.html"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")


class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")
