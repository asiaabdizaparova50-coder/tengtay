"""Формы приложения expenses."""
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _

from .models import Group, Expense, RecurringExpense, CATEGORY_CHOICES, SPLIT_CHOICES, CURRENCY_CHOICES


class GroupForm(forms.ModelForm):
    """Создание группы."""
    class Meta:
        model = Group
        fields = ("name", "color", "emoji", "currency")
        widgets = {
            "color": forms.TextInput(attrs={"type": "color"}),
            "emoji": forms.TextInput(attrs={"maxlength": 4}),
        }


class ExpenseForm(forms.Form):
    """Форма расхода с выбором участников и типа деления."""
    group = forms.ModelChoiceField(queryset=Group.objects.none(), label=_("В какой группе?"))
    title = forms.CharField(max_length=200, label=_("Название"))
    amount = forms.CharField(label=_("Сумма"))
    category = forms.ChoiceField(choices=CATEGORY_CHOICES, label=_("Категория"))
    paid_by = forms.ModelChoiceField(queryset=User.objects.none(), label=_("Кто оплатил"))
    participants = forms.ModelMultipleChoiceField(queryset=User.objects.none(), label=_("Кто участвовал"))
    split_type = forms.ChoiceField(choices=SPLIT_CHOICES, label=_("Тип деления"))
    receipt = forms.ImageField(label=_("Фото чека"), required=False)

    def __init__(self, *args, user=None, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user is not None:
            self.fields["group"].queryset = Group.objects.filter(members__user=user, is_archived=False)
        if group is not None:
            self.fields["group"].initial = group
            self.fields["group"].queryset = Group.objects.filter(pk=group.pk)
            members = User.objects.filter(group_memberships__group=group)
            self.fields["paid_by"].queryset = members
            self.fields["participants"].queryset = members
            self.fields["paid_by"].initial = user
            self.fields["participants"].initial = list(members)

    def clean_amount(self):
        """Принимает «1250,50» и «1250.50», > 0 и < 10 000 000."""
        raw = str(self.cleaned_data["amount"]).replace(" ", "").replace(",", ".")
        try:
            val = Decimal(raw)
        except (InvalidOperation, ValueError):
            raise forms.ValidationError(_("Введите корректную сумму"))
        if val <= 0:
            raise forms.ValidationError(_("Сумма должна быть больше нуля"))
        if val >= Decimal("10000000"):
            raise forms.ValidationError(_("Сумма слишком большая"))
        return val.quantize(Decimal("0.01"))

    def clean(self):
        data = super().clean()
        participants = data.get("participants")
        if participants is not None and len(participants) < 1:
            raise forms.ValidationError(_("Выберите хотя бы одного участника"))
        return data


class RecurringExpenseForm(forms.ModelForm):
    class Meta:
        model = RecurringExpense
        fields = ("title", "amount", "paid_by", "category", "interval", "next_run")
        widgets = {"next_run": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, group=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if group is not None:
            members = User.objects.filter(group_memberships__group=group)
            self.fields["paid_by"].queryset = members
            self.fields["paid_by"].initial = user


class PaymentForm(forms.Form):
    """Создание платежа «Я оплатил»."""
    to_user = forms.ModelChoiceField(queryset=User.objects.none(), label=_("Кому"))
    amount = forms.CharField(label=_("Сумма"))

    def __init__(self, *args, group=None, **kwargs):
        super().__init__(*args, **kwargs)
        if group is not None:
            self.fields["to_user"].queryset = User.objects.filter(group_memberships__group=group)

    def clean_amount(self):
        raw = str(self.cleaned_data["amount"]).replace(" ", "").replace(",", ".")
        try:
            val = Decimal(raw)
        except (InvalidOperation, ValueError):
            raise forms.ValidationError(_("Введите корректную сумму"))
        if val <= 0:
            raise forms.ValidationError(_("Сумма должна быть больше нуля"))
        return val.quantize(Decimal("0.01"))
