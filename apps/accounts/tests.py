"""Тесты аккаунтов."""
from io import BytesIO
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse


class AccountsTests(TestCase):
    def test_profile_created_on_register(self):
        resp = self.client.post(reverse("accounts:register"), {
            "username": "testuser", "first_name": "Тест", "email": "t@example.com",
            "password1": "StrongPass123!", "password2": "StrongPass123!",
        })
        self.assertEqual(resp.status_code, 302)
        user = User.objects.get(username="testuser")
        self.assertTrue(hasattr(user, "profile"))

    def test_login_required_for_profile(self):
        resp = self.client.get(reverse("accounts:profile"))
        self.assertEqual(resp.status_code, 302)


class ProfileAvatarTests(TestCase):
    def setUp(self):
        self.media_root = Path(settings.BASE_DIR) / f".test-media-{uuid4().hex}"
        self.media_override = override_settings(MEDIA_ROOT=self.media_root)
        self.media_override.enable()
        self.user = User.objects.create_user(username="avataruser", password="StrongPass123!")
        self.client.force_login(self.user)

    def tearDown(self):
        self.media_override.disable()
        if self.media_root.exists():
            rmtree(self.media_root)

    @staticmethod
    def make_image(name="avatar.png", color="red"):
        from PIL import Image

        image = Image.new("RGB", (20, 20), color)
        output = BytesIO()
        image.save(output, format="PNG")
        return SimpleUploadedFile(name, output.getvalue(), content_type="image/png")

    def profile_data(self):
        return {
            "first_name": "Avatar User",
            "avatar_color": "#4F46E5",
            "phone": "",
            "payment_info": "",
            "language": "ru",
            "preferred_currency": "KGS",
        }

    def test_profile_language_switch_uses_compiled_catalogs(self):
        profile_url = reverse("accounts:profile")
        edit_url = reverse("accounts:profile_edit")

        self.assertContains(self.client.get(profile_url), "Валюта отображения")

        response = self.client.post(
            edit_url,
            {**self.profile_data(), "language": "en"},
            follow=True,
        )
        self.assertContains(response, "Display currency")
        self.assertNotContains(response, "Валюта отображения")
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.language, "en")

        response = self.client.post(
            edit_url,
            {**self.profile_data(), "language": "ky"},
            follow=True,
        )
        self.assertContains(response, "Көрсөтүлүүчү валюта")
        self.assertNotContains(response, "Валюта отображения")
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.language, "ky")

    def test_profile_form_labels_are_translated_in_kyrgyz_and_english(self):
        labels = {
            "ky": (
                "Аватардын түсү",
                "Телефон",
                "Төлөм маалыматы",
                "Тил",
                "Тандалган валюта",
            ),
            "en": (
                "Avatar color",
                "Phone",
                "Payment info",
                "Language",
                "Preferred currency",
            ),
        }
        for language, expected_labels in labels.items():
            with self.subTest(language=language):
                self.user.profile.language = language
                self.user.profile.save(update_fields=["language"])
                response = self.client.get(reverse("accounts:profile_edit"))
                for label in expected_labels:
                    self.assertContains(response, label)

    def test_profile_avatar_upload_is_displayed_and_can_be_removed(self):
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {**self.profile_data(), "avatar_image": self.make_image()},
        )
        self.assertRedirects(response, reverse("accounts:profile"))

        profile = self.user.profile
        profile.refresh_from_db()
        self.assertTrue(profile.avatar_image)
        old_image_path = Path(profile.avatar_image.path)
        self.assertTrue(old_image_path.exists())
        self.assertContains(self.client.get(reverse("accounts:profile")), profile.avatar_image.url)

        response = self.client.post(
            reverse("accounts:profile_edit"),
            {**self.profile_data(), "avatar_image": self.make_image(color="blue")},
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        profile.refresh_from_db()
        replacement_path = Path(profile.avatar_image.path)
        self.assertNotEqual(old_image_path, replacement_path)
        self.assertTrue(replacement_path.exists())
        self.assertFalse(old_image_path.exists())

        response = self.client.post(
            reverse("accounts:profile_edit"),
            {**self.profile_data(), "avatar_image-clear": "on"},
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        profile.refresh_from_db()
        self.assertFalse(profile.avatar_image)
        self.assertFalse(old_image_path.exists())

    def test_invalid_avatar_is_rejected_without_changing_profile(self):
        response = self.client.post(
            reverse("accounts:profile_edit"),
            {
                **self.profile_data(),
                "avatar_image": SimpleUploadedFile(
                    "not-an-image.jpg",
                    b"not an image",
                    content_type="image/jpeg",
                ),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("avatar_image", response.context["form"].errors)
        self.assertFalse(self.user.profile.avatar_image)
