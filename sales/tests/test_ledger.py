import re
from datetime import UTC, date, datetime, time
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from openpyxl import load_workbook

from sales.exports import INR_FORMAT
from sales.models import Sale
from shops.models import Shop

from .test_sales import LIST, ShopTestCase, correct_url, correction, detail_url, make_sale

EXPORT = reverse("sales:export")
HOME = reverse("shops:dashboard")
HEADINGS = ("Date", "Time", "Weight (kg)", "Price per kg (₹)", "Total amount (₹)")
NOW = datetime(2026, 1, 10, 6, 0, tzinfo=UTC)  # 10 Jan 2026, 11:30 AM in Kolkata


def utc(day, hour, minute=0):
    return datetime(2026, 1, day, hour, minute, tzinfo=UTC)


def summary(count, weight, amount):
    return {"count": count, "weight_kg": Decimal(weight), "total_amount": Decimal(amount)}


class LedgerTestCase(ShopTestCase):
    """Four own sales over three Kolkata days, and one sale in another shop."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.jan_8 = make_sale(cls.shop, "0.500", "230.00", sold_at=utc(8, 5))  # ₹115.00
        # 18:29 UTC is 11:59 PM on 9 Jan; 18:30 UTC is midnight, so 10 Jan, in Kolkata.
        cls.jan_9_last_minute = make_sale(cls.shop, "1.250", sold_at=utc(9, 18, 29))  # ₹300.00
        cls.jan_10_midnight = make_sale(cls.shop, "1.500", sold_at=utc(9, 18, 30))  # ₹360.00
        cls.jan_10 = make_sale(cls.shop, "0.333", "235.50", sold_at=utc(10, 4))  # ₹78.42
        cls.other_sale = make_sale(cls.other_shop, "7.777", "199.00", sold_at=utc(10, 4))

    def setUp(self):
        super().setUp()
        clock = patch("django.utils.timezone.now", return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)

    def ledger(self, from_date="", to_date="", **params):
        return self.client.get(LIST, {"from_date": from_date, "to_date": to_date} | params)


class LedgerPageTests(LedgerTestCase):
    def test_shows_all_sales_newest_first_by_default(self):
        self.assertEqual(
            list(self.client.get(LIST).context["sales"]),
            [self.jan_10, self.jan_10_midnight, self.jan_9_last_minute, self.jan_8],
        )

    def test_shows_every_column(self):
        response = self.client.get(LIST)
        for heading in ("Time", "Weight (kg)", "Price/kg (₹)", "Total (₹)"):
            self.assertContains(response, f"{heading}</th>")
        for value in ("10 Jan 2026", "9:30 AM", "0.333", "235.50", "78.42"):
            self.assertContains(response, f">{value}</")

    def test_sales_are_grouped_by_kolkata_day_with_day_totals(self):
        groups = self.client.get(LIST).context["day_groups"]
        self.assertEqual(
            [(g["day"], [s.pk for s in g["sales"]], g["count"], g["total"]) for g in groups],
            [
                (date(2026, 1, 10), [self.jan_10.pk, self.jan_10_midnight.pk], 2, Decimal("438.42")),
                (date(2026, 1, 9), [self.jan_9_last_minute.pk], 1, Decimal("300.00")),
                (date(2026, 1, 8), [self.jan_8.pk], 1, Decimal("115.00")),
            ],
        )
        self.assertContains(self.client.get(LIST), "2 sales · ₹438.42")

    def test_day_totals_cover_the_whole_day_across_pages(self):
        for _ in range(30):
            make_sale(self.shop, "1.000", "100.00", sold_at=utc(5, 6))
        for page in (1, 2):
            with self.subTest(page=page):
                groups = self.ledger("2026-01-05", page=page).context["day_groups"]
                self.assertEqual([(g["count"], g["total"]) for g in groups], [(30, Decimal("3000.00"))])

    def test_day_totals_ignore_other_shops(self):
        groups = self.client.get(LIST).context["day_groups"]
        self.assertEqual(groups[0]["count"], 2)  # the other shop also sold on 10 Jan

    def test_times_are_in_kolkata(self):
        response = self.client.get(LIST)
        self.assertContains(response, "11:59 PM")
        self.assertContains(response, "12:00 AM")

    def test_each_sale_links_to_its_page(self):
        self.assertContains(self.client.get(LIST), f'href="{detail_url(self.jan_8)}"')

    def test_rows_open_a_popup_with_edit_and_delete(self):
        response = self.client.get(LIST)
        self.assertContains(response, "data-sale-dialog")
        self.assertContains(response, "js/ledger.js")
        self.assertContains(response, f'data-edit-url="{correct_url(self.jan_8)}"')
        self.assertContains(response, f'data-delete-url="{reverse("sales:delete", args=[self.jan_8.pk])}"')
        self.assertContains(response, 'data-total="₹115.00"')

    def test_ledger_has_no_today_card(self):
        response = self.client.get(LIST)
        self.assertNotIn("today_summary", response.context)
        self.assertNotContains(response, "Today, 10 Jan 2026")

    def test_todays_summary(self):
        response = self.client.get(HOME)
        self.assertEqual(response.context["today_summary"], summary(2, "1.833", "438.42"))
        self.assertContains(response, "₹438.42")
        self.assertContains(response, "1.833")

    def test_todays_summary_is_zero_without_sales(self):
        Sale.objects.for_shop(self.shop).delete()
        response = self.client.get(HOME)
        self.assertEqual(response.context["today_summary"], summary(0, "0", "0"))
        self.assertContains(response, "₹0.00")
        self.assertContains(response, "0.000")

    def test_summary_follows_a_correction(self):
        data = correction(sold_at="2026-01-10T09:30", weight_kg="1.000", price_per_kg="200.00")
        self.client.post(correct_url(self.jan_10), data)
        self.assertEqual(
            self.client.get(HOME).context["today_summary"], summary(2, "2.500", "560.00")
        )


class LedgerFilterTests(LedgerTestCase):
    def test_filters_and_their_totals(self):
        everything = [self.jan_10, self.jan_10_midnight, self.jan_9_last_minute, self.jan_8]
        cases = [
            ("", "", everything, summary(4, "3.583", "853.42")),
            ("2026-01-09", "2026-01-09", [self.jan_9_last_minute], summary(1, "1.250", "300.00")),
            ("2026-01-09", "", [self.jan_9_last_minute], summary(1, "1.250", "300.00")),
            ("", "2026-01-08", [self.jan_8], summary(1, "0.500", "115.00")),
            ("2026-01-10", "", everything[:2], summary(2, "1.833", "438.42")),
            ("2026-01-08", "2026-01-09", everything[2:], summary(2, "1.750", "415.00")),
            ("2026-01-08", "2026-01-10", everything, summary(4, "3.583", "853.42")),
            ("2026-01-01", "2026-01-07", [], summary(0, "0", "0")),
        ]
        for from_date, to_date, sales, totals in cases:
            with self.subTest(from_date=from_date, to_date=to_date):
                response = self.ledger(from_date, to_date)
                self.assertEqual(list(response.context["sales"]), sales)
                self.assertEqual(response.context["period_summary"], totals)

    def test_to_calendar_starts_at_the_from_date(self):
        def to_min(response):
            tag = re.search(r'<input[^>]*name="to_date"[^>]*>', response.content.decode()).group()
            return re.search(r'min="([^"]*)"', tag).group(1)

        self.assertEqual(to_min(self.ledger("2026-01-08")), "2026-01-08")
        self.assertEqual(to_min(self.client.get(LIST)), "2000-01-01")
        self.assertEqual(to_min(self.ledger("not-a-date")), "2000-01-01")

    def test_invalid_dates_show_an_error_and_no_sales(self):
        cases = [
            ("2026-01-10", "2026-01-08", "to_date"),
            ("not-a-date", "", "from_date"),
            ("2026-02-30", "", "from_date"),
            ("0001-01-01", "", "from_date"),
            ("", "9999-12-31", "to_date"),
        ]
        for from_date, to_date, field in cases:
            with self.subTest(from_date=from_date, to_date=to_date):
                response = self.ledger(from_date, to_date)
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["filter_form"].errors)
                self.assertEqual(list(response.context["sales"]), [])

    def test_totals_cover_every_page_and_paging_keeps_the_dates(self):
        for _ in range(30):
            make_sale(self.shop, "1.000", "100.00", sold_at=utc(5, 6))
        response = self.ledger("2026-01-05", "2026-01-05")
        self.assertEqual(len(response.context["sales"]), 25)
        self.assertEqual(response.context["period_summary"], summary(30, "30.000", "3000.00"))
        self.assertContains(response, "Showing 1–25 of 30")
        self.assertContains(response, "?from_date=2026-01-05&amp;to_date=2026-01-05&amp;page=2")
        second = self.ledger("2026-01-05", "2026-01-05", page=2)
        self.assertEqual(len(second.context["sales"]), 5)
        self.assertEqual(second.context["period_summary"], summary(30, "30.000", "3000.00"))


class ExportTests(LedgerTestCase):
    def download(self, **params):
        response = self.client.get(EXPORT, params)
        self.assertEqual(response.status_code, 200)
        return response, load_workbook(BytesIO(b"".join(response.streaming_content))).active

    def rows(self, **params):
        return list(self.download(**params)[1].values)

    def test_response_is_an_excel_download(self):
        response, _ = self.download()
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertEqual(
            response["Content-Disposition"],
            'attachment; filename="sales_ledger_all_until_2026-01-10.xlsx"',
        )
        self.assertIn("no-store", response["Cache-Control"])

    def test_all_sales_are_exported_oldest_first_with_totals(self):
        self.assertEqual(
            self.rows(),
            [
                HEADINGS,
                (datetime(2026, 1, 8), time(10, 30), 0.5, 230, 115),
                (datetime(2026, 1, 9), time(23, 59), 1.25, 240, 300),
                (datetime(2026, 1, 10), time(0, 0), 1.5, 240, 360),
                (datetime(2026, 1, 10), time(9, 30), 0.333, 235.5, 78.42),
                ("Total", None, 3.583, None, 853.42),
            ],
        )

    def test_cells_are_real_dates_and_numbers_with_formats(self):
        _, sheet = self.download()
        self.assertEqual([cell.data_type for cell in sheet[2]], ["d", "d", "n", "n", "n"])
        self.assertEqual(
            [cell.number_format for cell in sheet[2]],
            ["dd-mm-yyyy", "h:mm AM/PM", "0.000", INR_FORMAT, INR_FORMAT],
        )

    def test_selected_period_is_exported(self):
        response, sheet = self.download(from_date="2026-01-08", to_date="2026-01-09")
        self.assertIn("sales_ledger_2026-01-08_to_2026-01-09.xlsx", response["Content-Disposition"])
        rows = list(sheet.values)
        self.assertEqual([row[4] for row in rows[1:]], [115, 300, 415])

    def test_single_day_is_exported(self):
        response, sheet = self.download(from_date="2026-01-09")
        self.assertIn("sales_ledger_2026-01-09.xlsx", response["Content-Disposition"])
        self.assertEqual([row[4] for row in list(sheet.values)[1:]], [300, 300])

    def test_export_is_not_limited_to_one_page(self):
        for _ in range(30):
            make_sale(self.shop, "1.000", "100.00", sold_at=utc(5, 6))
        self.assertEqual(len(self.rows(page=2)), 1 + 34 + 1)

    def test_export_without_sales(self):
        self.assertEqual(self.rows(from_date="2026-01-01"), [HEADINGS, ("Total", None, 0, None, 0)])

    def test_largest_amount_is_exact(self):
        make_sale(self.shop, "9999.999", "999999.99", sold_at=utc(2, 6))
        self.assertEqual(self.rows(from_date="2026-01-02")[1][2:], (9999.999, 999999.99, 9999998900))

    def test_invalid_dates_go_back_to_the_ledger(self):
        response = self.client.get(EXPORT, {"from_date": "2026-01-10", "to_date": "2026-01-08"})
        self.assertRedirects(response, f"{LIST}?from_date=2026-01-10&to_date=2026-01-08")


class LedgerIsolationTests(LedgerTestCase):
    def test_home_page_shows_only_own_sales_and_price_for_today(self):
        response = self.client.get(reverse("shops:dashboard"))
        self.assertEqual(response.context["today_summary"], summary(2, "1.833", "438.42"))
        self.assertEqual(response.context["today_price"], Decimal("240.00"))
        self.assertContains(response, "₹438.42")
        self.assertNotContains(response, "7.777")

    def test_ledger_and_summaries_ignore_other_shops(self):
        response = self.client.get(LIST, {"shop": self.other_shop.pk})
        self.assertNotIn(self.other_sale, response.context["sales"])
        self.assertNotContains(response, "7.777")
        self.assertEqual(response.context["period_summary"]["count"], 4)

    def test_filter_ignores_other_shops(self):
        response = self.client.get(LIST, {"from_date": date(2026, 1, 10)})
        self.assertNotIn(self.other_sale, response.context["sales"])
        self.assertEqual(response.context["period_summary"]["count"], 2)

    def test_each_shop_downloads_only_its_own_sales(self):
        for shop, weights in (
            (self.shop, [0.5, 1.25, 1.5, 0.333, 3.583]),
            (self.other_shop, [7.777, 7.777]),
        ):
            self.client.force_login(shop.owner)
            for params in ({}, {"shop": self.other_shop.pk}, {"shop_id": self.shop.pk}):
                with self.subTest(shop=shop.name, params=params):
                    response = self.client.get(EXPORT, params)
                    sheet = load_workbook(BytesIO(b"".join(response.streaming_content))).active
                    self.assertEqual([row[2] for row in list(sheet.values)[1:]], weights)

    def test_anonymous_users_cannot_download(self):
        self.client.logout()
        self.assertRedirects(self.client.get(EXPORT), f"{reverse('accounts:login')}?next={EXPORT}")

    def test_user_without_a_shop_cannot_download(self):
        user = get_user_model().objects.create_user("new@example.com", "Str0ng-Murgh-Pass!")
        self.client.force_login(user)
        self.assertFalse(Shop.objects.for_user(user).exists())
        self.assertRedirects(self.client.get(EXPORT), reverse("shops:create"))
