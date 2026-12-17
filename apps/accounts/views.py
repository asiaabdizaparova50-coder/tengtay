"""Представления аккаунтов: вход, регистрация, выход, профиль, сброс пароля."""
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView, PasswordResetView, PasswordResetConfirmView
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST

from io import BytesIO
import pyotp
import qrcode
from django.http import HttpResponse

from .forms import RegisterForm, ProfileForm, StyledPasswordChangeForm
from .models import LoginActivity


class CustomLoginView(LoginView):
    template_name = "accounts/login.html"

    def form_valid(self, form):
        user = form.get_user()
        if user.profile.two_factor_enabled:
            self.request.session["pending_2fa_user_id"] = user.pk
            self.request.session["pending_2fa_next"] = self.get_success_url()
            return redirect("accounts:two_factor_verify")
        login(self.request, user)
        return redirect(self.get_success_url())


def two_factor_verify_view(request):
    user_id = request.session.get("pending_2fa_user_id")
    if not user_id:
        return redirect("accounts:login")
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if not user:
        request.session.pop("pending_2fa_user_id", None)
        return redirect("accounts:login")
    if request.method == "POST":
        code = request.POST.get("code", "")
        if pyotp.TOTP(user.profile.two_factor_secret).verify(code, valid_window=1):
            request.session.pop("pending_2fa_user_id", None)
            next_url = request.session.pop("pending_2fa_next", None)
            login(request, user)
            return redirect(next_url or "expenses:home")
        messages.error(request, _("Неверный код подтверждения"))
    return render(request, "accounts/two_factor_verify.html")


@login_required
def two_factor_setup_view(request):
    profile = request.user.profile
    if request.method == "POST" and "disable" in request.POST:
        profile.two_factor_secret = ""
        profile.two_factor_enabled = False
        profile.save(update_fields=["two_factor_secret", "two_factor_enabled"])
        messages.success(request, _("Двухфакторная авторизация отключена"))
        return redirect("accounts:profile")

    secret = request.session.get("pending_2fa_secret")
    if not secret:
        secret = pyotp.random_base32()
        request.session["pending_2fa_secret"] = secret

    if request.method == "POST" and "code" in request.POST:
        if pyotp.TOTP(secret).verify(request.POST.get("code", ""), valid_window=1):
            profile.two_factor_secret = secret
            profile.two_factor_enabled = True
            profile.save(update_fields=["two_factor_secret", "two_factor_enabled"])
            request.session.pop("pending_2fa_secret", None)
            messages.success(request, _("Двухфакторная авторизация включена"))
            return redirect("accounts:profile")
        messages.error(request, _("Неверный код подтверждения"))

    return render(request, "accounts/two_factor_setup.html", {"enabled": profile.two_factor_enabled})


@login_required
def two_factor_qr_view(request):
    secret = request.session.get("pending_2fa_secret")
    if not secret:
        return HttpResponse(status=404)
    uri = pyotp.TOTP(secret).provisioning_uri(name=request.user.username, issuer_name="Тен-Тай")
    image = qrcode.make(uri)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return HttpResponse(buffer.getvalue(), content_type="image/png")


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
    login_activity = LoginActivity.objects.filter(user=request.user)[:10]
    return render(request, "accounts/profile.html", {"profile": request.user.profile, "login_activity": login_activity})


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
