"""Маршруты приложения expenses."""
from django.urls import path

from . import views

app_name = "expenses"

urlpatterns = [
    path("", views.home, name="home"),
    path("groups/", views.group_list, name="group_list"),
    path("groups/create/", views.group_create, name="group_create"),
    path("groups/<int:group_id>/", views.group_detail, name="group_detail"),
    path("groups/<int:group_id>/invite/reset/", views.invite_reset, name="invite_reset"),
    path("groups/<int:group_id>/invite/qr/", views.invite_qr, name="invite_qr"),
    path("groups/<int:group_id>/members/<int:user_id>/remove/", views.member_remove, name="member_remove"),
    path("groups/<int:group_id>/archive/", views.group_archive, name="group_archive"),
    path("groups/<int:group_id>/leave/", views.group_leave, name="group_leave"),
    path("groups/<int:group_id>/expense/add/", views.expense_add, name="expense_add"),
    path("groups/<int:group_id>/recurring/", views.recurring_list, name="recurring_list"),
    path("groups/<int:group_id>/settle/", views.settle_view, name="settle"),
    path("groups/<int:group_id>/payment/add/", views.payment_add, name="payment_add"),
    path("groups/<int:group_id>/expenses/export/", views.expense_export, name="expense_export"),
    path("expense/<int:expense_id>/edit/", views.expense_edit, name="expense_edit"),
    path("expense/<int:expense_id>/delete/", views.expense_delete, name="expense_delete"),
    path("expense/<int:expense_id>/comment/", views.expense_comment, name="expense_comment"),
    path("payment/<int:payment_id>/confirm/", views.payment_confirm, name="payment_confirm"),
    path("payment/<int:payment_id>/reject/", views.payment_reject, name="payment_reject"),
    path("payment/<int:payment_id>/cancel/", views.payment_cancel, name="payment_cancel"),
    path("join/<uuid:code>/", views.join_group, name="join_group"),
    path("people/", views.people, name="people"),
    path("notifications/", views.notifications, name="notifications"),
    path("notifications/<int:notification_id>/read/", views.notification_read, name="notification_read"),
    path("set-language/<str:lang>/", views.set_language, name="set_language"),
    path("set-currency/<str:currency>/", views.set_currency, name="set_currency"),
    path("api/group/<int:group_id>/preview/", views.api_split_preview, name="api_split_preview"),
]
