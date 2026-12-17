# Тең-Тай 🤝

**Эсеп тең, достук бекем!**

Современная веб-платформа для совместных расходов: друзья, студенты и небольшие компании
делят траты, видят балансы и рассчитываются минимумом переводов.

## Возможности

- Совместные расходы в нескольких группах
- Расчёт балансов: кто кому и сколько должен
- Оптимизация взаиморасчётов (минимум платежей)
- Подтверждение денежных переводов обеими сторонами
- Командные игры с телефонов
- Шесть мини-игр: колесо оплаты, викторина, угадай цену, Alias, Truth or Dare и «Кто самый?»
- Профиль с загрузкой, заменой и удалением фотографии
- Приглашение в группу по ссылке и управление участниками без потери данных баланса
- Диаграмма расходов по категориям с суммами и процентами
- Три языка интерфейса (ky / ru / en)
- Валюта отображения (KGS / USD) и конвертация по актуальному курсу

## Технологии

Python 3, Django 5, SQLite, Bootstrap Icons, Chart.js, чистый JavaScript.
Деньги — только `Decimal`. Часовой пояс — `Asia/Bishkek`.

## Установка и запуск

```bash
# 1. Клонировать / распаковать проект и перейти в папку
cd tengtay

# 2. Создать виртуальное окружение
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

# 3. Установить зависимости
pip install -r requirements.txt

# 4. Скопировать переменные окружения
cp .env.example .env      # Windows: copy .env.example .env

# 5. Применить миграции
python manage.py migrate

# 6. (Опционально) Загрузить тестовые данные
python manage.py seed

# 7. Запустить сервер
python manage.py runserver
```

Откройте http://127.0.0.1:8000/

Тестовые пользователи (после `seed`): `aidar`, `nurbek`, `aigerim`, `daniyar`,
пароль у всех — `tengtay123`.

### Windows: автозапуск локального сервера

Для этой установки Windows зарегистрирована задача `TengTai Django Server`:
она запускает сервер при входе в систему, пересобирает каталоги переводов и
повторяет запуск после сбоя. Ручной запуск из PowerShell в папке проекта:

```powershell
.\Start-TengTai.ps1
```

На этом компьютере используйте http://127.0.0.1:8000/. Для других устройств
в той же сети используйте LAN-адрес этого компьютера; он может измениться при
переподключении к Wi-Fi или перезагрузке роутера.

## Переводы (i18n)

Строки интерфейса переведены на ky / ru / en. Файлы `.po` лежат в `locale/`.
После установки или изменения переводов соберите runtime-каталоги:

```bash
# Собрать .mo из .po стандартной библиотекой Python
python -m apps.accounts.compile_catalogs

# Альтернатива для GNU gettext
python manage.py compilemessages

# Обновить .po после изменения строк
python manage.py makemessages -l ky -l ru -l en
```

`compile_catalogs` не требует дополнительных пакетов и поддерживает формат PO,
используемый каталогами проекта. GNU gettext нужен для `makemessages` и является
альтернативой для `compilemessages`.

- **Windows:** для `makemessages` установите gettext с https://mlocati.github.io/articles/gettext-iconv-windows.html
  и добавьте `bin` в `PATH`.
- **Ubuntu/Debian:** `sudo apt install gettext`
- **macOS:** `brew install gettext`

Без `compilemessages` интерфейс работает на исходных (русских) строках.

## Обновление курса валют

```bash
python manage.py update_rates          # обновит, если курс старше суток
python manage.py update_rates --force  # принудительно
```

Основной источник — Нацбанк КР (nbkr.kg, XML), запасной — открытый API.
При недоступности API используется последний сохранённый курс.

## Резервное копирование

```bash
cp db.sqlite3 db.sqlite3.backup
```

## Алгоритмы (apps/expenses/utils.py)

- `split_equal(amount, users)` — деление поровну, остаток копеек раздаётся первым участникам.
- `split_exact(amount, shares)` — точные суммы, сумма долей строго равна расходу.
- `split_shares(amount, users, weights)` — деление по долям (2:1:1).
- `split_percent(amount, users, percentages)` — деление по процентам (сумма = 100).
- `calculate_balances(group)` — заплатил − своя доля, учитываются только confirmed-платежи.
- `settle(balances)` — жадный алгоритм минимизации переводов.
- `user_summary(user)` — «мне должны» и «я должен» по всем группам.

## Тесты

```bash
python manage.py test
```

## Структура

```
tengtay/
├── manage.py
├── requirements.txt
├── .env.example
├── tengtay/            # настройки, urls, wsgi, asgi
├── apps/
│   ├── accounts/       # профиль, вход, регистрация, сброс пароля
│   ├── expenses/       # группы, расходы, баланс, платежи, курс
│   └── games/          # игровые сессии и контент
├── templates/          # base.html, partials/, errors/, по папке на app
├── static/css/style.css, static/js/
└── locale/ky, locale/ru, locale/en
```

## Деплой

`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` берутся из `.env`.
Для продакшена: `DEBUG=False`, задайте `ALLOWED_HOSTS` и `CSRF_TRUSTED_ORIGINS`,
выполните `python manage.py collectstatic`.
