from datetime import UTC, datetime
from decimal import Decimal

from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from sales.exports import INR_FORMAT, inr_number_format
from sales.formatting import format_inr
from sales.models import Sale, SaleChange

from .test_sales import LIST, ShopTestCase, correct_url, correction, detail_url, make_sale

HISTORY = reverse("sales:history")


def delete_url(sale):
    return reverse("sales:delete", args=[sale.pk])


class IndianFormatTests(SimpleTestCase):
    def test_grouping(self):
        cases = [
            (Decimal("0"), "0.00"),
            (Decimal("0.5"), "0.50"),
            (Decimal("999.99"), "999.99"),
            (Decimal("1000"), "1,000.00"),
            (Decimal("99999.99"), "99,999.99"),
            (Decimal("125430"), "1,25,430.00"),
            (Decimal("1234567.891"), "12,34,567.89"),
            (Decimal("9999998900.00"), "9,99,99,98,900.00"),
            (Decimal("0.005"), "0.01"),  # half a paisa rounds up
            (Decimal("-125430"), "-1,25,430.00"),
            ("360.00", "360.00"),
            (240, "240.00"),
            (None, ""),
            ("", ""),
            ("abc", "abc"),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(format_inr(value), expected)


class ExcelFormatTests(SimpleTestCase):
    def test_normal_amounts_share_one_format(self):
        for value in (Decimal("0"), Decimal("125430.00"), Decimal("999999999.99")):
            with self.subTest(value=value):
                self.assertEqual(inr_number_format(value), INR_FORMAT)

    def test_huge_amounts_get_a_format_sized_to_their_digits(self):
        # Checked in Microsoft Excel: shows 9,99,99,98,900.00 and 1,23,45,67,89,012.00
        self.assertEqual(inr_number_format(Decimal("9999998900")), r"##\,##\,##\,##\,##0.00")
        self.assertEqual(inr_number_format(Decimal("123456789012")), r"##\,##\,##\,##\,##\,##0.00")


class IndianFormatOnPagesTests(ShopTestCase):
    def test_amounts_are_grouped_on_every_page(self):
        sale = make_sale(self.shop, "522.625", "240.00")  # ₹1,25,430.00
        for url in (LIST, detail_url(sale), delete_url(sale), reverse("shops:dashboard")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, "1,25,430.00")
                self.assertNotContains(response, "125430")

    def test_saved_message_is_grouped(self):
        response = self.client.post(
            reverse("sales:new"), {"weight_kg": "522.625", "shown_price": "240.00"}, follow=True
        )
        self.assertContains(response, "Saved: 522.625 kg × ₹240.00 = ₹1,25,430.00")


class FaviconTests(TestCase):
    def test_favicon_works_without_login(self):
        response = self.client.get("/favicon.ico")
        self.assertRedirects(response, "/static/img/favicon.svg", 301, fetch_redirect_response=False)

    def test_pages_link_the_icon(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, '<link rel="icon" href="/static/img/favicon.svg"')


class DeleteSaleTests(ShopTestCase):
    def test_confirm_page_shows_the_sale(self):
        sale = make_sale(self.shop)
        response = self.client.get(delete_url(sale))
        self.assertContains(response, "Delete this sale?")
        self.assertContains(response, "₹360.00")
        self.assertTrue(Sale.objects.filter(pk=sale.pk).exists())

    def test_delete_removes_the_sale_and_keeps_a_copy(self):
        sold_at = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)
        sale = make_sale(self.shop, sold_at=sold_at)
        response = self.client.post(delete_url(sale), follow=True)
        self.assertRedirects(response, LIST)
        self.assertContains(response, "Deleted: 1.500 kg × ₹240.00 = ₹360.00")
        self.assertFalse(Sale.objects.filter(pk=sale.pk).exists())
        change = SaleChange.objects.get()
        self.assertEqual(change.action, SaleChange.Action.DELETED)
        self.assertEqual(change.shop, self.shop)
        self.assertIsNone(change.sale)
        self.assertEqual(
            (change.sold_at, change.weight_kg, change.price_per_kg, change.total_amount),
            (sold_at, Decimal("1.500"), Decimal("240.00"), Decimal("360.00")),
        )

    def test_deleted_sale_leaves_totals(self):
        keep = make_sale(self.shop, "1.000")
        self.client.post(delete_url(make_sale(self.shop, "2.000")))
        response = self.client.get(LIST)
        self.assertEqual(list(response.context["sales"]), [keep])
        self.assertEqual(response.context["period_summary"]["total_amount"], Decimal("240.00"))

    def test_delete_needs_post(self):
        sale = make_sale(self.shop)
        self.client.get(delete_url(sale))
        self.assertTrue(Sale.objects.filter(pk=sale.pk).exists())


class CorrectionHistoryTests(ShopTestCase):
    def test_correction_keeps_the_old_values(self):
        sold_at = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)
        sale = make_sale(self.shop, sold_at=sold_at)
        self.client.post(correct_url(sale), correction(weight_kg="2.000", price_per_kg="250.00"))
        change = SaleChange.objects.get()
        self.assertEqual(change.action, SaleChange.Action.CORRECTED)
        self.assertEqual(change.sale, sale)
        self.assertEqual(
            (change.sold_at, change.weight_kg, change.price_per_kg, change.total_amount),
            (sold_at, Decimal("1.500"), Decimal("240.00"), Decimal("360.00")),
        )
        sale.refresh_from_db()
        self.assertEqual(sale.total_amount, Decimal("500.00"))

    def test_each_correction_is_kept(self):
        sale = make_sale(self.shop)
        self.client.post(correct_url(sale), correction(weight_kg="2.000"))
        self.client.post(correct_url(sale), correction(weight_kg="3.000"))
        weights = list(SaleChange.objects.order_by("pk").values_list("weight_kg", flat=True))
        self.assertEqual(weights, [Decimal("1.500"), Decimal("2.000")])

    def test_saving_without_changes_records_nothing(self):
        sold_at = datetime(2026, 1, 5, 5, 0, 42, tzinfo=UTC)  # 10:30 AM in Kolkata
        sale = make_sale(self.shop, sold_at=sold_at)
        data = correction(weight_kg="1.500", price_per_kg="240.00", sold_at="2026-01-05T10:30")
        response = self.client.post(correct_url(sale), data, follow=True)
        self.assertContains(response, "Nothing was changed.")
        self.assertFalse(SaleChange.objects.exists())

    def test_history_is_shown_on_the_sale_and_history_pages(self):
        sale = make_sale(self.shop)
        self.client.post(correct_url(sale), correction(weight_kg="2.000"))
        deleted = make_sale(self.shop, "0.750")
        self.client.post(delete_url(deleted))
        detail = self.client.get(detail_url(sale))
        self.assertContains(detail, "Earlier versions")
        self.assertContains(detail, "1.500 kg × ₹240.00")
        history = self.client.get(HISTORY)
        self.assertEqual(len(history.context["changes"]), 2)
        self.assertContains(history, "Deleted")
        self.assertContains(history, "Corrected")
        self.assertContains(history, "0.750 kg")

    def test_empty_history(self):
        self.assertContains(self.client.get(HISTORY), "No sales have been corrected or deleted.")


class ChangeIsolationTests(ShopTestCase):
    def test_other_shops_sale_cannot_be_deleted(self):
        other = make_sale(self.other_shop)
        self.assertEqual(self.client.get(delete_url(other)).status_code, 404)
        self.assertEqual(self.client.post(delete_url(other)).status_code, 404)
        self.assertTrue(Sale.objects.filter(pk=other.pk).exists())
        self.assertFalse(SaleChange.objects.exists())

    def test_history_shows_only_own_changes(self):
        other = make_sale(self.other_shop, "7.777")
        other_browser = Client()  # the other shop uses its own device
        other_browser.force_login(self.other_shop.owner)
        other_browser.post(delete_url(other))
        self.assertEqual(SaleChange.objects.for_shop(self.other_shop).count(), 1)
        response = self.client.get(HISTORY, {"shop": self.other_shop.pk})
        self.assertEqual(list(response.context["changes"]), [])
        self.assertNotContains(response, "7.777")

    def test_anonymous_users_must_log_in(self):
        sale = make_sale(self.shop)
        self.client.logout()
        for url in (HISTORY, delete_url(sale)):
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")
        self.client.post(delete_url(sale))
        self.assertTrue(Sale.objects.filter(pk=sale.pk).exists())
