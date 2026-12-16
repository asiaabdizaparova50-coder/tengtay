from django.contrib import admin

from .models import (
    Group, GroupMember, Expense, Split, Payment, ActivityLog, ExchangeRate,
    ExpenseComment, RecurringExpense,
)


class GroupMemberInline(admin.TabularInline):
    model = GroupMember
    extra = 0


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "currency", "is_archived", "created_at")
    list_filter = ("currency", "is_archived")
    search_fields = ("name",)
    inlines = [GroupMemberInline]


class SplitInline(admin.TabularInline):
    model = Split
    extra = 0


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("title", "group", "amount", "paid_by", "category", "split_type", "created_at")
    list_filter = ("category", "split_type")
    search_fields = ("title",)
    inlines = [SplitInline]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("group", "from_user", "to_user", "amount", "status", "created_at")
    list_filter = ("status",)


@admin.register(ExchangeRate)
class ExchangeRateAdmin(admin.ModelAdmin):
    list_display = ("base_currency", "target_currency", "rate", "source", "updated_at")
    list_filter = ("base_currency", "target_currency")


admin.site.register(GroupMember)
admin.site.register(Split)
admin.site.register(ActivityLog)
admin.site.register(ExpenseComment)
admin.site.register(RecurringExpense)
