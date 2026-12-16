from django.contrib import admin

from .models import Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "language", "preferred_currency", "phone", "created_at")
    list_filter = ("language", "preferred_currency")
    search_fields = ("user__username", "user__first_name", "phone")
