# Chicken Shop Management

A website where many chicken shops each manage their own data.
Built with Django 5.2 LTS, PostgreSQL, Bootstrap 5 and JavaScript.

**Phase 1:** accounts, shop profiles, data isolation and a dashboard.

**Phase 2:** daily price and sales entry. Total = weight (kg) × price per kg,
calculated on the server with `Decimal` and rounded to the nearest paisa.

**Phase 3 (current):** sales ledger with today's summary, date filter, period totals and
Excel (.xlsx) download.

## Setup (Windows PowerShell)

Requires Python 3.12+ and PostgreSQL 14+.

```powershell
# 1. Dependencies
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Database (asks for the postgres password, then for a new app password)
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -h localhost -f scripts/create_database.sql

# 3. Settings: set DJANGO_SECRET_KEY and DB_PASSWORD in .env
Copy-Item .env.example .env
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"

# 4. Tables, optional site admin, and the server
python manage.py migrate
python manage.py createcachetable
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. With `EMAIL_HOST` empty, password reset emails
are printed in the `runserver` terminal.

## Tests

```powershell
python manage.py test                  # everything
python manage.py test accounts         # authentication and security
python manage.py test shops            # shop profiles and data isolation
python manage.py test sales            # totals, daily price, ledger, Excel export, history, isolation
python manage.py makemigrations --check
python manage.py check --deploy        # with DJANGO_DEBUG=False
```

## Backups

Each backup is one file holding the whole database. The newest 30 are kept.

```powershell
# Back up now
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\backup_database.ps1

# Back up every day at 10 PM (run once)
schtasks /Create /SC DAILY /ST 22:00 /TN "Chicken Shop backup" /TR "powershell -NoProfile -ExecutionPolicy Bypass -File \"D:\Brototype\chicken_shop_management\scripts\backup_database.ps1\""

# Restore a backup (stop runserver first; this replaces the current data)
& "C:\Program Files\PostgreSQL\17\bin\pg_restore.exe" --clean --if-exists --no-owner -h localhost -U chicken_shop_user -d chicken_shop backups\chicken_shop_YYYY-MM-DD_HHMMSS.dump
```

Results are logged in `backups\backup.log`. Set `BACKUP_DIR` in `.env` to a
Google Drive or OneDrive folder so a copy survives if this PC fails.

## Data isolation rules

Each account owns one shop. Every new feature must follow these rules:

1. Views that touch shop data use `ShopRequiredMixin` and read `self.shop`.
2. Never take a shop or owner from the URL, query string or form data.
3. Look up shops only with `Shop.objects.for_user(request.user)`.
4. Every new model gets a `shop` foreign key, and every query filters on
   `shop=self.shop` (see `for_shop()` in `sales/models.py`), so another shop's record returns 404.
5. Add a two-shop isolation test for every new view.

`LoginRequiredMiddleware` also makes every view private unless it is marked
`@login_not_required`.
