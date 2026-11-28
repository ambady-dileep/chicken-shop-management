from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from sales.models import DailyPrice, Sale, calculate_total
from shops.models import Shop

NEW = reverse("sales:new")
LIST = reverse("sales:list")
PRICE = reverse("sales:price")


def detail_url(sale):
    return reverse("sales:detail", args=[sale.pk])


def correct_url(sale):
    return reverse("sales:correct", args=[sale.pk])


def make_shop(email, price="240.00"):
    user = get_user_model().objects.create_user(email, "Str0ng-Murgh-Pass!")
    return Shop.objects.create(
        owner=user,
        name=f"Shop of {email}",
        owner_name="Asha",
        phone_number="9876543210",
        address="1 Market Road",
        default_price_per_kg=Decimal(price),
    )


def make_sale(shop, weight="1.500", price="240.00", **extra):
    return Sale.objects.create(
        shop=shop, weight_kg=Decimal(weight), price_per_kg=Decimal(price), **extra
    )


def correction(**overrides):
    return {"weight_kg": "2.000", "price_per_kg": "250.00", "sold_at": "2026-01-05T10:30"} | overrides


class CalculationTests(TestCase):
    def test_totals(self):
        cases = [
            ("1.5", "240", "360.00"),
            ("0.500", "240.00", "120.00"),
            ("1.250", "240.00", "300.00"),
            ("2.500", "240.00", "600.00"),
            ("0.001", "240.00", "0.24"),
            ("1.255", "199.99", "250.99"),  # 250.98745
            ("0.333", "235.50", "78.42"),  # 78.4215
            ("0.005", "1.00", "0.01"),  # exactly half a paisa rounds up
            ("0.025", "1.00", "0.03"),  # banker's rounding would give 0.02
            ("1.005", "1.00", "1.01"),  # floats would give 1.00
            ("9999.999", "999999.99", "9999998900.00"),  # largest values allowed
        ]
        shop = make_shop("a@example.com")
        for weight, price, total in cases:
            with self.subTest(weight=weight, price=price):
                self.assertEqual(calculate_total(Decimal(weight), Decimal(price)), Decimal(total))
                sale = make_sale(shop, weight, price)
                sale.refresh_from_db()
                self.assertEqual(sale.total_amount, Decimal(total))
                self.assertIsInstance(sale.total_amount, Decimal)

    def test_total_is_recalculated_on_every_save(self):
        sale = make_sale(make_shop("a@example.com"))
        sale.weight_kg = Decimal("2.000")
        sale.total_amount = Decimal("1.00")
        sale.save()
        sale.refresh_from_db()
        self.assertEqual(sale.total_amount, Decimal("480.00"))

    def test_database_rejects_zero_weight_and_price(self):
        shop = make_shop("a@example.com")
        for values in ({"weight": "0"}, {"price": "0"}, {"weight": "-1"}):
            with self.subTest(values), self.assertRaises(IntegrityError), transaction.atomic():
                make_sale(shop, **values)


class ShopTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.shop = make_shop("a@example.com")
        cls.other_shop = make_shop("b@example.com", price="199.00")

    def setUp(self):
        self.client.force_login(self.shop.owner)

    def save_sale(self, weight="1.5", shown_price="240.00", **extra):
        return self.client.post(NEW, {"weight_kg": weight, "shown_price": shown_price, **extra})


class NewSaleTests(ShopTestCase):
    def test_page_shows_weight_price_and_total_before_saving(self):
        response = self.client.get(NEW)
        for text in ("data-weight", "data-price", "data-total", "sale-preview.js"):
            self.assertContains(response, text)
        self.assertContains(response, '<input type="hidden" name="shown_price" value="240.00">')
        self.assertContains(response, 'name="shown_price"', count=1)

    def test_sale_is_saved_with_all_details(self):
        before = timezone.now()
        response = self.save_sale()
        self.assertRedirects(response, NEW)
        sale = Sale.objects.get()
        self.assertEqual(sale.shop, self.shop)
        self.assertEqual(sale.weight_kg, Decimal("1.500"))
        self.assertEqual(sale.price_per_kg, Decimal("240.00"))
        self.assertEqual(sale.total_amount, Decimal("360.00"))
        self.assertTrue(before <= sale.sold_at <= timezone.now())

    def test_saved_message_shows_the_total(self):
        response = self.client.post(NEW, {"weight_kg": "1.5", "shown_price": "240.00"}, follow=True)
        self.assertContains(response, "Saved: 1.500 kg × ₹240.00 = ₹360.00")

    def test_invalid_weights_are_rejected(self):
        for weight in ("", "0", "-1", "abc", "1.2345", "10000", "NaN", "Infinity"):
            with self.subTest(weight=weight):
                self.assertIn("weight_kg", self.save_sale(weight).context["form"].errors)
        self.assertFalse(Sale.objects.exists())

    def test_posted_total_price_and_date_are_ignored(self):
        self.save_sale(total_amount="1.00", price_per_kg="1.00", sold_at="2020-01-01T00:00")
        sale = Sale.objects.get()
        self.assertEqual(sale.total_amount, Decimal("360.00"))
        self.assertEqual(sale.price_per_kg, Decimal("240.00"))
        self.assertEqual(timezone.localdate(sale.sold_at), timezone.localdate())

    def test_sale_is_not_saved_if_the_price_on_screen_is_out_of_date(self):
        DailyPrice.objects.create(
            shop=self.shop, date=timezone.localdate(), price_per_kg=Decimal("250.00")
        )
        for shown_price in ("240.00", "", "abc"):
            with self.subTest(shown_price=shown_price):
                response = self.save_sale(shown_price=shown_price)
                self.assertContains(response, "The price is now ₹250.00 per kg.")
                self.assertContains(response, 'name="shown_price" value="250.00"')
        self.assertFalse(Sale.objects.exists())


class DailyPriceTests(ShopTestCase):
    def set_price(self, price, day=None):
        day = day or timezone.localdate()
        return self.client.post(PRICE, {"date": day.isoformat(), "price_per_kg": price})

    def test_default_price_is_used_until_a_price_is_set(self):
        today = timezone.localdate()
        self.assertEqual(DailyPrice.objects.price_on(self.shop, today), Decimal("240.00"))
        self.set_price("255.50")
        self.assertEqual(DailyPrice.objects.price_on(self.shop, today), Decimal("255.50"))

    def test_setting_a_price_again_updates_it(self):
        self.assertRedirects(self.set_price("250.00"), NEW)
        self.set_price("260.00")
        self.assertEqual(DailyPrice.objects.get().price_per_kg, Decimal("260.00"))

    def test_each_day_has_its_own_price(self):
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        self.set_price("250.00")
        self.assertRedirects(self.set_price("270.00", tomorrow), PRICE)
        self.assertEqual(DailyPrice.objects.price_on(self.shop, today), Decimal("250.00"))
        self.assertEqual(DailyPrice.objects.price_on(self.shop, tomorrow), Decimal("270.00"))

    def test_new_sale_uses_the_daily_price(self):
        self.set_price("250.00")
        self.save_sale("2", "250.00")
        self.assertEqual(Sale.objects.get().total_amount, Decimal("500.00"))

    def test_price_change_does_not_alter_saved_sales(self):
        sale = make_sale(self.shop)
        self.set_price("300.00")
        sale.refresh_from_db()
        self.assertEqual((sale.price_per_kg, sale.total_amount), (Decimal("240"), Decimal("360")))

    def test_invalid_prices_are_rejected(self):
        for price in ("", "0", "-5", "10.999", "abc"):
            with self.subTest(price=price):
                self.assertIn("price_per_kg", self.set_price(price).context["form"].errors)
        self.assertFalse(DailyPrice.objects.exists())

    def test_the_day_changes_at_midnight_in_kolkata(self):
        DailyPrice.objects.create(shop=self.shop, date=date(2026, 1, 1), price_per_kg=Decimal("210"))
        DailyPrice.objects.create(shop=self.shop, date=date(2026, 1, 2), price_per_kg=Decimal("220"))
        cases = (
            (datetime(2026, 1, 1, 18, 29, tzinfo=UTC), "210.00"),  # 11:59 PM in Kolkata
            (datetime(2026, 1, 1, 18, 30, tzinfo=UTC), "220.00"),  # 12:00 AM in Kolkata
        )
        for now, price in cases:
            with self.subTest(now=now), patch("django.utils.timezone.now", return_value=now):
                self.assertContains(self.client.get(NEW), f'value="{price}"')


class SaleListAndCorrectionTests(ShopTestCase):
    def test_list_shows_newest_first_in_kolkata_time(self):
        old = make_sale(self.shop, "0.500", sold_at=datetime(2026, 1, 1, 20, 0, tzinfo=UTC))
        new = make_sale(self.shop, "2.500", sold_at=datetime(2026, 1, 3, 5, 0, tzinfo=UTC))
        response = self.client.get(LIST)
        self.assertEqual(list(response.context["sales"]), [new, old])
        for value in ("2 Jan 2026", "1:30 AM", "0.500", "240.00", "120.00"):
            self.assertContains(response, f">{value}</")

    def test_empty_list(self):
        self.assertContains(self.client.get(LIST), "No sales recorded yet.")

    def test_list_is_paginated(self):
        for _ in range(26):
            make_sale(self.shop)
        self.assertEqual(len(self.client.get(LIST).context["sales"]), 25)
        self.assertEqual(len(self.client.get(LIST, {"page": 2}).context["sales"]), 1)

    def test_view_sale(self):
        response = self.client.get(detail_url(make_sale(self.shop)))
        for text in ("1.500 kg", "₹240.00", "₹360.00"):
            self.assertContains(response, text)

    def test_correction_recalculates_the_total(self):
        sale = make_sale(self.shop)
        response = self.client.post(correct_url(sale), correction(total_amount="1.00"))
        self.assertRedirects(response, detail_url(sale))
        sale.refresh_from_db()
        self.assertEqual(sale.weight_kg, Decimal("2.000"))
        self.assertEqual(sale.price_per_kg, Decimal("250.00"))
        self.assertEqual(sale.total_amount, Decimal("500.00"))
        self.assertEqual(sale.sold_at, datetime(2026, 1, 5, 5, 0, tzinfo=UTC))  # 10:30 AM Kolkata
        self.assertEqual(sale.shop, self.shop)

    def test_unchanged_time_keeps_its_seconds(self):
        sold_at = datetime(2026, 1, 5, 5, 0, 42, tzinfo=UTC)
        sale = make_sale(self.shop, sold_at=sold_at)
        self.assertContains(self.client.get(correct_url(sale)), 'value="2026-01-05T10:30"')
        self.client.post(correct_url(sale), correction())
        sale.refresh_from_db()
        self.assertEqual(sale.sold_at, sold_at)

    def test_invalid_corrections_are_rejected(self):
        sale = make_sale(self.shop)
        future = timezone.localtime() + timedelta(days=1)
        cases = [
            ("weight_kg", "0"),
            ("price_per_kg", "0"),
            ("sold_at", ""),
            ("sold_at", future.strftime("%Y-%m-%dT%H:%M")),
        ]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                response = self.client.post(correct_url(sale), correction(**{field: value}))
                self.assertIn(field, response.context["form"].errors)
        sale.refresh_from_db()
        self.assertEqual(sale.total_amount, Decimal("360.00"))


class SalesIsolationTests(ShopTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.own_sale = make_sale(cls.shop, "1.111")
        cls.other_sale = make_sale(cls.other_shop, "7.777", "199.00")
        cls.other_price = DailyPrice.objects.create(
            shop=cls.other_shop, date=timezone.localdate(), price_per_kg=Decimal("188.00")
        )

    def assert_other_shop_unchanged(self):
        for saved in (self.other_sale, self.other_price):
            model = type(saved)
            fields = [f.attname for f in model._meta.fields if f.attname != "sold_at"]
            row = model.objects.filter(pk=saved.pk).values(*fields).get()
            self.assertEqual(row, {name: getattr(saved, name) for name in fields})

    def test_anonymous_users_must_log_in(self):
        self.client.logout()
        for url in (NEW, LIST, PRICE, detail_url(self.own_sale), correct_url(self.own_sale)):
            for method in (self.client.get, self.client.post):
                with self.subTest(url=url, method=method.__name__):
                    self.assertRedirects(method(url), f"{reverse('accounts:login')}?next={url}")

    def test_user_without_a_shop_is_sent_to_setup(self):
        user = get_user_model().objects.create_user("new@example.com", "Str0ng-Murgh-Pass!")
        self.client.force_login(user)
        for url in (NEW, LIST, PRICE, detail_url(self.own_sale), correct_url(self.own_sale)):
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), reverse("shops:create"))

    def test_list_shows_only_own_sales(self):
        response = self.client.get(LIST, {"shop": self.other_shop.pk})
        self.assertEqual(list(response.context["sales"]), [self.own_sale])
        self.assertNotContains(response, "7.777")

    def test_other_shops_sale_cannot_be_viewed(self):
        self.assertEqual(self.client.get(detail_url(self.other_sale)).status_code, 404)

    def test_other_shops_sale_cannot_be_corrected(self):
        url = correct_url(self.other_sale)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, correction()).status_code, 404)
        self.assert_other_shop_unchanged()

    def test_posted_shop_is_ignored_on_new_sale(self):
        self.save_sale(shop=self.other_shop.pk, shop_id=self.other_shop.pk)
        self.assertEqual(Sale.objects.for_shop(self.shop).count(), 2)
        self.assertEqual(Sale.objects.for_shop(self.other_shop).count(), 1)

    def test_posted_shop_is_ignored_on_correction(self):
        data = correction(shop=self.other_shop.pk, shop_id=self.other_shop.pk)
        self.client.post(correct_url(self.own_sale), data)
        self.own_sale.refresh_from_db()
        self.assertEqual(self.own_sale.shop, self.shop)
        self.assertEqual(self.own_sale.weight_kg, Decimal("2.000"))

    def test_other_shops_daily_price_is_not_used_or_shown(self):
        for url in (NEW, PRICE):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, "240.00")
                self.assertNotContains(response, "188.00")

    def test_setting_a_price_changes_only_own_shop(self):
        data = {"date": timezone.localdate().isoformat(), "price_per_kg": "300.00"}
        self.client.post(PRICE, data | {"shop": self.other_shop.pk})
        self.assertEqual(
            DailyPrice.objects.for_shop(self.shop).get().price_per_kg, Decimal("300.00")
        )
        self.assert_other_shop_unchanged()
