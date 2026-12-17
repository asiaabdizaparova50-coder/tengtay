from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.expenses.models import Expense, RecurringExpense, Split
from apps.expenses.utils import split_equal


class Command(BaseCommand):
    help = "Создать расходы по активному расписанию повторяющихся расходов"

    def handle(self, *args, **options):
        today = timezone.localdate()
        created = 0
        for recurring in RecurringExpense.objects.filter(active=True, next_run__lte=today).select_related("group", "paid_by"):
            members = list(recurring.group.members.values_list("user", flat=True))
            members = [User.objects.get(pk=user_id) for user_id in members]
            expense = Expense.objects.create(
                group=recurring.group,
                title=recurring.title,
                amount=recurring.amount,
                paid_by=recurring.paid_by,
                category=recurring.category,
                split_type="equal",
            )
            for user, share in zip(members, split_equal(recurring.amount, members)):
                Split.objects.create(expense=expense, user=user, share=share)
            recurring.next_run = today + (timedelta(days=7) if recurring.interval == "weekly" else timedelta(days=30))
            recurring.save(update_fields=["next_run"])
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Создано повторяющихся расходов: {created}"))
