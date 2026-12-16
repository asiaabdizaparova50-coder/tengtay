"""Формы аккаунтов: регистрация, профиль, смена пароля."""
from io import BytesIO
from pathlib import Path

from django import forms
from django.contrib.auth.forms import UserCreationForm, PasswordChangeForm
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import Profile, AVATAR_COLORS


class RegisterForm(UserCreationForm):
    """Регистрация: имя, email, пароль."""
    first_name = forms.CharField(label=_("Имя"), max_length=60)
    email = forms.EmailField(label=_("Email"), required=False)

    class Meta:
        model = User
        fields = ("username", "first_name", "email")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.first_name = self.cleaned_data["first_name"]
        user.email = self.cleaned_data.get("email", "")
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    """Редактирование профиля."""
    first_name = forms.CharField(label=_("Имя"), max_length=60, required=False)

    MAX_AVATAR_SIZE = 5 * 1024 * 1024
    MAX_AVATAR_PIXELS = 20_000_000

    class Meta:
        model = Profile
        fields = ("avatar_image", "avatar_color", "phone", "payment_info", "language", "preferred_currency")
        widgets = {
            "payment_info": forms.Textarea(attrs={"rows": 3}),
            "avatar_image": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }
        labels = {
            "avatar_image": _("Фото профиля"),
            "avatar_color": _("Avatar color"),
            "phone": _("Phone"),
            "payment_info": _("Payment info"),
            "language": _("Language"),
            "preferred_currency": _("Preferred currency"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["avatar_color"].widget = forms.Select(choices=AVATAR_COLORS)
        self.fields["avatar_image"].help_text = _("Загрузите изображение JPEG, PNG или WebP размером до 5 МБ.")
        self.fields["avatar_image"].widget.clear_checkbox_label = _("Удалить фотографию")
        if self.instance and self.instance.user_id:
            self.fields["first_name"].initial = self.instance.user.first_name

    def clean_avatar_image(self):
        uploaded = self.cleaned_data.get("avatar_image")
        if not uploaded or not hasattr(uploaded, "read"):
            return uploaded
        if uploaded.size > self.MAX_AVATAR_SIZE:
            raise ValidationError(_("Файл не должен превышать 5 МБ."))

        from PIL import Image, ImageOps, UnidentifiedImageError

        try:
            uploaded.seek(0)
            with Image.open(uploaded) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"}:
                    raise ValidationError(_("Выберите изображение JPEG, PNG или WebP."))
                if image.width * image.height > self.MAX_AVATAR_PIXELS:
                    raise ValidationError(_("Размер изображения слишком велик."))
                image.verify()

            uploaded.seek(0)
            with Image.open(uploaded) as image:
                image = ImageOps.exif_transpose(image)
                if image.mode in ("RGBA", "LA") or "transparency" in image.info:
                    rgba = image.convert("RGBA")
                    background = Image.new("RGB", rgba.size, "white")
                    background.paste(rgba, mask=rgba.getchannel("A"))
                    image = background
                else:
                    image = image.convert("RGB")
                output = BytesIO()
                image.save(output, format="JPEG", optimize=True, quality=85)
        except ValidationError:
            raise
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise ValidationError(_("Не удалось прочитать изображение.")) from exc

        data = output.getvalue()
        if len(data) > self.MAX_AVATAR_SIZE:
            raise ValidationError(_("Файл не должен превышать 5 МБ."))
        name = f"{Path(uploaded.name).stem[:100] or 'avatar'}.jpg"
        return SimpleUploadedFile(name, data, content_type="image/jpeg")

    def save(self, commit=True):
        profile = super().save(commit=False)
        if commit:
            profile.save()
            profile.user.first_name = self.cleaned_data.get("first_name", "")
            profile.user.save(update_fields=["first_name"])
        return profile


class StyledPasswordChangeForm(PasswordChangeForm):
    """Смена пароля с русскими подписями."""
    pass
