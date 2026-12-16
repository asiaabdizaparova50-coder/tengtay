"""Команда seed: тестовые данные — 4 пользователя, 3 группы, 12 расходов, 2 платежа, курс."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.expenses.models import (
    Group, GroupMember, Expense, Split, Payment, ActivityLog, ExchangeRate,
)
from apps.expenses.utils import split_equal, split_exact, split_shares, split_percent


class Command(BaseCommand):
    help = "Создаёт тестовые данные для «Тең-Тай»"

    def handle(self, *args, **options):
        self.stdout.write("Создание тестовых данных...")
        users = self._create_users()
        self._create_rate()
        groups = self._create_groups(users)
        self._create_expenses(groups, users)
        self._create_payments(groups, users)
        call_command("seed_games")
        self.stdout.write(self.style.SUCCESS("Готово! Пароль всех пользователей: tengtay123"))

    def _create_users(self):
        data = [
            ("aidar", "Айдар", "ky", "KGS"),
            ("nurbek", "Нурбек", "ru", "KGS"),
            ("aigerim", "Айгерим", "ru", "USD"),
            ("daniyar", "Данияр", "en", "USD"),
        ]
        users = []
        for username, first_name, lang, currency in data:
            user, created = User.objects.get_or_create(username=username, defaults={"first_name": first_name})
            if created:
                user.set_password("tengtay123")
                user.save()
            user.profile.language = lang
            user.profile.preferred_currency = currency
            user.profile.phone = "+996700000000"
            user.profile.payment_info = f"Карта 4169 **** **** {1000 + len(users)}"
            user.profile.save()
            users.append(user)
        return users

    def _create_rate(self):
        if not ExchangeRate.objects.exists():
            ExchangeRate.objects.create(base_currency="USD", target_currency="KGS",
                                        rate=Decimal("87.50"), source="seed", updated_at=timezone.now())

    def _create_groups(self, users):
        aidar, nurbek, aigerim, daniyar = users
        g1, _ = Group.objects.get_or_create(name="Жатакана 305", defaults={
            "owner": aidar, "currency": "KGS", "emoji": "🏠", "color": "#4F46E5"})
        g2, _ = Group.objects.get_or_create(name="Курсташтар", defaults={
            "owner": nurbek, "currency": "KGS", "emoji": "🎓", "color": "#10B981"})
        g3, _ = Group.objects.get_or_create(name="Поездка в Ала-Арчу", defaults={
            "owner": aigerim, "currency": "USD", "emoji": "🏔️", "color": "#F59E0B", "is_archived": True})
        for g, members in [(g1, [aidar, nurbek, aigerim]), (g2, [nurbek, daniyar, aidar]), (g3, [aigerim, daniyar])]:
            for u in members:
                GroupMember.objects.get_or_create(group=g, user=u)
        return [g1, g2, g3]

    def _create_expenses(self, groups, users):
        if Expense.objects.exists():
            return
        aidar, nurbek, aigerim, daniyar = users
        g1, g2, g3 = groups

        def make(group, title, amount, paid_by, category, split_type, participants, extra=None):
            e = Expense.objects.create(group=group, title=title, amount=Decimal(amount),
                                       paid_by=paid_by, category=category, split_type=split_type)
            if split_type == "equal":
                shares = split_equal(Decimal(amount), participants)
            elif split_type == "exact":
                shares = split_exact(Decimal(amount), extra)
            elif split_type == "shares":
                shares = split_shares(Decimal(amount), participants, extra)
            else:
                shares = split_percent(Decimal(amount), participants, extra)
            for u, s in shares.items():
                Split.objects.create(expense=e, user=u, share=s)
            ActivityLog.objects.create(group=group, user=paid_by, action="expense_added",
                                       details={"title": title, "amount": amount})
            return e

        # Группа 1 (KGS)
        make(g1, "Продукты", "1200", aidar, "food", "equal", [aidar, nurbek, aigerim])
        make(g1, "Такси до дома", "450", nurbek, "taxi", "equal", [nurbek, aigerim])
        make(g1, "Коммуналка", "3000", aidar, "housing", "exact", [aidar, nurbek, aigerim],
             {aidar: Decimal("1000"), nurbek: Decimal("1000"), aigerim: Decimal("1000")})
        make(g1, "Кино", "600", aigerim, "entertainment", "shares", [aidar, nurbek, aigerim],
             {aidar: 2, nurbek: 1, aigerim: 1})
        make(g1, "Уборка", "300", nurbek, "other", "percent", [aidar, nurbek, aigerim],
             {aidar: 50, nurbek: 25, aigerim: 25})
        # Группа 2 (KGS)
        make(g2, "Кофе", "350", nurbek, "food", "equal", [nurbek, daniyar, aidar])
        make(g2, "Учебники", "1500", daniyar, "other", "equal", [nurbek, daniyar])
        make(g2, "Пицца", "900", aidar, "food", "shares", [nurbek, daniyar, aidar],
             {nurbek: 1, daniyar: 1, aidar: 2})
        make(g2, "Такси", "400", nurbek, "taxi", "equal", [nurbek, daniyar])
        # Группа 3 (USD, архивная)
        make(g3, "Бензин", "25.50", aigerim, "taxi", "equal", [aigerim, daniyar])
        make(g3, "Еда в горах", "40.00", daniyar, "food", "exact", [aigerim, daniyar],
             {aigerim: Decimal("20.00"), daniyar: Decimal("20.00")})
        make(g3, "Палатка", "60.00", aigerim, "other", "equal", [aigerim, daniyar])

    def _create_payments(self, groups, users):
        if Payment.objects.exists():
            return
        aidar, nurbek, aigerim, daniyar = users
        g1 = groups[0]
        Payment.objects.create(group=g1, from_user=nurbek, to_user=aidar,
                               amount=Decimal("500"), status="pending")
        Payment.objects.create(group=g1, from_user=aigerim, to_user=aidar,
                               amount=Decimal("300"), status="confirmed", confirmed_at=timezone.now())
