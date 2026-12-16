"""Команда update_rates: обновление курса USD/KGS.

Основной источник — Нацбанк КР (nbkr.kg, XML), запасной — открытый API.
Обновление не чаще раза в сутки; при недоступности API используется сохранённый курс.
"""
import urllib.request
import xml.etree.ElementTree as ET
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.expenses.models import ExchangeRate


class Command(BaseCommand):
    help = "Обновляет курс USD/KGS из Нацбанка КР или запасного API"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Обновить даже если курс свежий")

    def handle(self, *args, **options):
        last = ExchangeRate.objects.filter(base_currency="USD", target_currency="KGS").order_by("-updated_at").first()
        if last and not options["force"]:
            if timezone.now() - last.updated_at < timedelta(seconds=settings.RATE_CACHE_SECONDS):
                self.stdout.write(self.style.WARNING(
                    f"Курс свежий ({last.rate}), обновление не требуется. Используйте --force."))
                return

        rate = self._fetch_nbkr() or self._fetch_fallback()
        if rate is None:
            if last:
                self.stdout.write(self.style.WARNING(
                    f"API недоступен. Используется сохранённый курс {last.rate} от {last.updated_at}."))
            else:
                self.stdout.write(self.style.ERROR(
                    "API недоступен и сохранённого курса нет. Будет использован курс по умолчанию из настроек."))
            return

        ExchangeRate.objects.create(
            base_currency="USD", target_currency="KGS",
            rate=rate, source="nbkr/fallback", updated_at=timezone.now(),
        )
        self.stdout.write(self.style.SUCCESS(f"Курс обновлён: 1 USD = {rate} KGS"))

    def _fetch_nbkr(self):
        """Парсинг XML Нацбанка КР."""
        try:
            with urllib.request.urlopen(settings.NBKR_RATE_URL, timeout=10) as resp:
                tree = ET.fromstring(resp.read())
            for currency in tree.iter("Currency"):
                code = currency.attrib.get("ISOCode", "")
                if code == "USD":
                    nominal = Decimal(currency.findtext("Nominal", "1"))
                    value = Decimal(currency.findtext("Value", "0").replace(",", "."))
                    return (value / nominal).quantize(Decimal("0.0001"))
        except Exception as e:
            self.stderr.write(f"NBKR недоступен: {e}")
        return None

    def _fetch_fallback(self):
        """Запасной открытый API."""
        try:
            import json
            with urllib.request.urlopen(settings.FALLBACK_RATE_URL, timeout=10) as resp:
                data = json.loads(resp.read())
            rate = data.get("rates", {}).get("KGS")
            if rate:
                return Decimal(str(rate)).quantize(Decimal("0.0001"))
        except Exception as e:
            self.stderr.write(f"Запасной API недоступен: {e}")
        return None
