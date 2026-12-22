"""Тесты расчётов и платежей (не менее 10)."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Group, GroupMember, Expense, Split, Payment
from .utils import (
    split_equal, split_exact, split_shares, split_percent,
    calculate_balances, settle, convert_amount,
)


class SplitTests(TestCase):
    def setUp(self):
        self.u1 = User.objects.create_user("u1", password="x")
        self.u2 = User.objects.create_user("u2", password="x")
        self.u3 = User.objects.create_user("u3", password="x")

    def test_split_equal_1000_3(self):
        """1000 на 3: сумма долей равна 1000, остаток раздан первым."""
        res = split_equal(Decimal("1000"), [self.u1, self.u2, self.u3])
        self.assertEqual(sum(res.values()), Decimal("1000.00"))
        self.assertEqual(res[self.u1], Decimal("333.34"))

    def test_split_equal_partial_participants(self):
        """Частичные участники: только двое из трёх."""
        res = split_equal(Decimal("100"), [self.u1, self.u2])
        self.assertEqual(sum(res.values()), Decimal("100.00"))
        self.assertNotIn(self.u3, res)

    def test_split_exact_sum_mismatch(self):
        """Неверная сумма долей вызывает ошибку."""
        with self.assertRaises(ValueError):
            split_exact(Decimal("100"), {self.u1: Decimal("40"), self.u2: Decimal("50")})

    def test_split_exact_ok(self):
        res = split_exact(Decimal("100"), {self.u1: Decimal("60"), self.u2: Decimal("40")})
        self.assertEqual(sum(res.values()), Decimal("100.00"))

    def test_split_shares_2_1_1(self):
        """Доли 2:1:1 от 400 = 200/100/100."""
        res = split_shares(Decimal("400"), [self.u1, self.u2, self.u3], {self.u1: 2, self.u2: 1, self.u3: 1})
        self.assertEqual(res[self.u1], Decimal("200.00"))
        self.assertEqual(sum(res.values()), Decimal("400.00"))

    def test_split_percent(self):
        """Проценты 50/50 от 100."""
        res = split_percent(Decimal("100"), [self.u1, self.u2], {self.u1: 50, self.u2: 50})
        self.assertEqual(sum(res.values()), Decimal("100.00"))

    def test_split_percent_wrong_total(self):
        with self.assertRaises(ValueError):
            split_percent(Decimal("100"), [self.u1, self.u2], {self.u1: 50, self.u2: 40})

    def test_convert_rounding(self):
        """Округление при конвертации: KGS до целого, USD до 2 знаков."""
        from .models import ExchangeRate
        from django.utils import timezone
        rate = ExchangeRate.objects.create(base_currency="USD", target_currency="KGS",
                                           rate=Decimal("87.5"), updated_at=timezone.now())
        self.assertEqual(convert_amount(Decimal("10"), "USD", "KGS", rate), Decimal("875"))
        self.assertEqual(convert_amount(Decimal("875"), "KGS", "USD", rate), Decimal("10.00"))


class BalanceTests(TestCase):
    def setUp(self):
        self.u1 = User.objects.create_user("u1", password="x")
        self.u2 = User.objects.create_user("u2", password="x")
        self.u3 = User.objects.create_user("u3", password="x")
        self.group = Group.objects.create(name="G", owner=self.u1, currency="KGS")
        GroupMember.objects.create(group=self.group, user=self.u1)
        GroupMember.objects.create(group=self.group, user=self.u2)
        GroupMember.objects.create(group=self.group, user=self.u3)

    def _expense(self, amount, paid_by, shares):
        e = Expense.objects.create(group=self.group, title="t", amount=amount, paid_by=paid_by)
        for u, s in shares.items():
            Split.objects.create(expense=e, user=u, share=s)
        return e

    def test_balances_basic(self):
        """u1 заплатил 100, доли по 50 — u2 должен 50."""
        self._expense(Decimal("100"), self.u1, {self.u1: Decimal("50"), self.u2: Decimal("50")})
        bal = calculate_balances(self.group)
        self.assertEqual(bal[self.u1], Decimal("50.00"))
        self.assertEqual(bal[self.u2], Decimal("-50.00"))

    def test_payment_confirmed_closes_debt(self):
        """Подтверждённый платёж закрывает долг."""
        self._expense(Decimal("100"), self.u1, {self.u1: Decimal("50"), self.u2: Decimal("50")})
        Payment.objects.create(group=self.group, from_user=self.u2, to_user=self.u1,
                               amount=Decimal("50"), status="confirmed")
        bal = calculate_balances(self.group)
        self.assertEqual(bal[self.u1], Decimal("0.00"))
        self.assertEqual(bal[self.u2], Decimal("0.00"))

    def test_payment_pending_does_not_close(self):
        """Pending не закрывает долг."""
        self._expense(Decimal("100"), self.u1, {self.u1: Decimal("50"), self.u2: Decimal("50")})
        Payment.objects.create(group=self.group, from_user=self.u2, to_user=self.u1,
                               amount=Decimal("50"), status="pending")
        bal = calculate_balances(self.group)
        self.assertEqual(bal[self.u2], Decimal("-50.00"))

    def test_payment_rejected_returns_debt(self):
        """Отклонённый платёж возвращает долг."""
        self._expense(Decimal("100"), self.u1, {self.u1: Decimal("50"), self.u2: Decimal("50")})
        Payment.objects.create(group=self.group, from_user=self.u2, to_user=self.u1,
                               amount=Decimal("50"), status="rejected")
        bal = calculate_balances(self.group)
        self.assertEqual(bal[self.u2], Decimal("-50.00"))

    def test_settle_minimizes(self):
        """Минимизация переводов: 3 участника → 2 перевода."""
        self._expense(Decimal("300"), self.u1, {self.u1: Decimal("100"), self.u2: Decimal("100"), self.u3: Decimal("100")})
        bal = calculate_balances(self.group)
        transfers = settle(bal)
        self.assertEqual(len(transfers), 2)


class GroupChartTests(TestCase):
    def test_group_overview_includes_category_totals_and_percentages(self):
        user = User.objects.create_user(username="chart-user", password="SafePass123!")
        group = Group.objects.create(name="Chart group", owner=user)
        GroupMember.objects.create(group=group, user=user)
        Expense.objects.create(group=group, title="Food", amount=Decimal("200"), paid_by=user, category="food")
        Expense.objects.create(group=group, title="Taxi", amount=Decimal("100"), paid_by=user, category="taxi")
        self.client.force_login(user)

        response = self.client.get(reverse("expenses:group_detail", args=[group.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["chart_total"], Decimal("300"))
        stats = {item["key"]: item for item in response.context["category_stats"]}
        self.assertEqual(stats["food"]["percentage"], 66.7)
        self.assertEqual(stats["taxi"]["percentage"], 33.3)
        self.assertContains(response, "66,7%")
        self.assertContains(response, "33,3%")

    def test_invitation_link_adds_authenticated_user_once(self):
        owner = User.objects.create_user(username="group-owner", password="SafePass123!")
        invited = User.objects.create_user(username="invitee", password="SafePass123!")
        group = Group.objects.create(name="Invite group", owner=owner)
        GroupMember.objects.create(group=group, user=owner)
        self.client.force_login(invited)

        response = self.client.get(reverse("expenses:join_group", args=[group.invite_code]))

        self.assertRedirects(response, reverse("expenses:group_detail", args=[group.pk]))
        self.assertTrue(group.members.filter(user=invited).exists())
        self.assertEqual(group.members.count(), 2)

        self.client.get(reverse("expenses:join_group", args=[group.invite_code]))
        self.assertEqual(group.members.count(), 2)

    def test_owner_can_remove_member_with_zero_balance(self):
        owner = User.objects.create_user(username="remove-owner", password="SafePass123!")
        member = User.objects.create_user(username="remove-member", password="SafePass123!")
        group = Group.objects.create(name="Manage group", owner=owner)
        GroupMember.objects.create(group=group, user=owner)
        GroupMember.objects.create(group=group, user=member)
        self.client.force_login(owner)

        response = self.client.post(reverse("expenses:member_remove", args=[group.pk, member.pk]))

        self.assertRedirects(response, reverse("expenses:group_detail", args=[group.pk]))
        self.assertFalse(group.members.filter(user=member).exists())

    def test_owner_cannot_remove_member_with_outstanding_balance(self):
        owner = User.objects.create_user(username="balance-owner", password="SafePass123!")
        member = User.objects.create_user(username="balance-member", password="SafePass123!")
        group = Group.objects.create(name="Debt group", owner=owner)
        GroupMember.objects.create(group=group, user=owner)
        GroupMember.objects.create(group=group, user=member)
        expense = Expense.objects.create(group=group, title="Shared", amount=Decimal("100"), paid_by=owner)
        Split.objects.create(expense=expense, user=owner, share=Decimal("50"))
        Split.objects.create(expense=expense, user=member, share=Decimal("50"))
        self.client.force_login(owner)

        response = self.client.post(reverse("expenses:member_remove", args=[group.pk, member.pk]))

        self.assertRedirects(response, reverse("expenses:group_detail", args=[group.pk]))
        self.assertTrue(group.members.filter(user=member).exists())


class RecurringExpenseViewTests(TestCase):
    def test_recurring_page_returns_to_group_and_uses_kyrgyz_labels(self):
        user = User.objects.create_user(username="recurring-user")
        user.profile.language = "ky"
        user.profile.save(update_fields=["language"])
        group = Group.objects.create(name="Recurring group", owner=user)
        GroupMember.objects.create(group=group, user=user)
        self.client.force_login(user)

        group_response = self.client.get(reverse("expenses:group_detail", args=[group.pk]))
        self.assertContains(group_response, "Кайталануучу")
        self.assertNotContains(group_response, "Повторяющиеся")

        response = self.client.get(reverse("expenses:recurring_list", args=[group.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("expenses:group_detail", args=[group.pk]))
        self.assertContains(response, "Топко кайтуу")
        self.assertContains(response, "Кайталануучу чыгымдар")
        self.assertNotContains(response, "Повторяющиеся расходы")
