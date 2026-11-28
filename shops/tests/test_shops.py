from datetime import UTC, datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from shops.forms import ShopForm
from shops.models import Shop

User = get_user_model()
DASHBOARD = reverse("shops:dashboard")
CREATE = reverse("shops:create")
EDIT = reverse("shops:edit")


def shop_data(**overrides):
    return {
        "name": "Fresh Chicken",
        "owner_name": "Asha",
        "phone_number": "9876543210",
        "address": "1 Market Road, Kochi",
        "default_price_per_kg": "220.00",
    } | overrides


def make_owner(email, **shop_overrides):
    user = User.objects.create_user(email, "Str0ng-Murgh-Pass!")
    shop = Shop.objects.create(owner=user, **shop_data(**shop_overrides))
    shop.refresh_from_db()  # price becomes a Decimal, as stored
    return user, shop


class ShopFormTests(TestCase):
    def test_phone_number_is_cleaned_to_10_digits(self):
        for phone in ("9876543210", "+91 98765 43210", "09876543210", "98765-43210"):
            with self.subTest(phone=phone):
                form = ShopForm(shop_data(phone_number=phone))
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["phone_number"], "9876543210")

    def test_invalid_values_are_rejected(self):
        cases = [
            ("phone_number", "12345"),
            ("phone_number", "1234567890"),
            ("phone_number", "98765abcde"),
            ("default_price_per_kg", "0"),
            ("default_price_per_kg", "-5"),
            ("default_price_per_kg", "10.999"),
            ("name", "   "),
            ("owner_name", ""),
            ("address", ""),
        ]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                self.assertIn(field, ShopForm(shop_data(**{field: value})).errors)

    def test_owner_is_not_a_form_field(self):
        self.assertNotIn("owner", ShopForm().fields)


class ShopModelTests(TestCase):
    def test_database_rejects_non_positive_price(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_owner("a@example.com", default_price_per_kg=Decimal("0"))

    def test_database_rejects_second_shop_for_same_owner(self):
        user, _ = make_owner("a@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Shop.objects.create(owner=user, **shop_data())


class ShopSetupTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("new@example.com", "Str0ng-Murgh-Pass!")
        self.client.force_login(self.user)

    def test_user_without_shop_is_sent_to_setup(self):
        for url in (DASHBOARD, EDIT):
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), CREATE)

    def test_create_shop(self):
        response = self.client.post(CREATE, shop_data())
        self.assertRedirects(response, DASHBOARD)
        shop = Shop.objects.get()
        self.assertEqual(shop.owner, self.user)
        self.assertEqual(shop.name, "Fresh Chicken")
        self.assertEqual(shop.default_price_per_kg, Decimal("220.00"))

    def test_invalid_form_creates_nothing(self):
        response = self.client.post(CREATE, shop_data(default_price_per_kg="0"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Shop.objects.exists())

    def test_second_shop_cannot_be_created(self):
        self.client.post(CREATE, shop_data())
        response = self.client.post(CREATE, shop_data(name="Second Shop"))
        self.assertRedirects(response, DASHBOARD)
        self.assertEqual(Shop.objects.get().name, "Fresh Chicken")

    def test_dashboard_shows_times_in_kolkata(self):
        self.client.post(CREATE, shop_data())
        Shop.objects.update(updated_at=datetime(2026, 1, 1, 20, 0, tzinfo=UTC))
        self.assertContains(self.client.get(DASHBOARD), "2 Jan 2026, 1:30 AM")

    def test_shop_text_is_escaped(self):
        self.client.post(CREATE, shop_data(name="<script>x</script>"))
        response = self.client.get(DASHBOARD)
        self.assertNotContains(response, "<script>x</script>")
        self.assertContains(response, "&lt;script&gt;x&lt;/script&gt;")


class ShopIsolationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user_a, cls.shop_a = make_owner(
            "a@example.com", name="Shop Alpha", phone_number="9000000001", address="Alpha Street"
        )
        cls.user_b, cls.shop_b = make_owner(
            "b@example.com", name="Shop Beta", phone_number="9000000002", address="Beta Street"
        )

    def setUp(self):
        self.client.force_login(self.user_a)

    def assert_shop_b_unchanged(self):
        before = {f.attname: getattr(self.shop_b, f.attname) for f in Shop._meta.fields}
        self.assertEqual(Shop.objects.filter(pk=self.shop_b.pk).values().get(), before)

    def test_anonymous_users_must_log_in(self):
        self.client.logout()
        for url in (DASHBOARD, CREATE, EDIT):
            for method in (self.client.get, self.client.post):
                with self.subTest(url=url, method=method.__name__):
                    self.assertRedirects(method(url), f"{reverse('accounts:login')}?next={url}")

    def test_for_user_returns_only_own_shop(self):
        self.assertEqual(list(Shop.objects.for_user(self.user_a)), [self.shop_a])
        self.assertEqual(list(Shop.objects.for_user(self.user_b)), [self.shop_b])
        self.assertFalse(Shop.objects.for_user(AnonymousUser()).exists())

    def test_pages_show_only_own_shop(self):
        for user, own, other in (
            (self.user_a, self.shop_a, self.shop_b),
            (self.user_b, self.shop_b, self.shop_a),
        ):
            self.client.force_login(user)
            for url in (DASHBOARD, EDIT):
                with self.subTest(user=user.email, url=url):
                    response = self.client.get(url)
                    self.assertContains(response, own.name)
                    self.assertNotContains(response, other.name)
                    self.assertNotContains(response, other.phone_number)
                    self.assertNotContains(response, other.address)

    def test_shop_ids_in_the_query_string_are_ignored(self):
        params = {"id": self.shop_b.pk, "pk": self.shop_b.pk, "shop": self.shop_b.pk}
        for url in (DASHBOARD, EDIT):
            with self.subTest(url=url):
                response = self.client.get(url, params)
                self.assertEqual(response.context["shop"], self.shop_a)
                self.assertNotContains(response, self.shop_b.name)

    def test_edit_changes_only_own_shop(self):
        response = self.client.post(EDIT, shop_data(name="Alpha Renamed"))
        self.assertRedirects(response, DASHBOARD)
        self.shop_a.refresh_from_db()
        self.assertEqual(self.shop_a.name, "Alpha Renamed")
        self.assert_shop_b_unchanged()

    def test_posted_ids_and_owner_are_ignored(self):
        forged = {
            "id": self.shop_b.pk,
            "pk": self.shop_b.pk,
            "owner": self.user_b.pk,
            "owner_id": self.user_b.pk,
        }
        self.client.post(EDIT, shop_data(name="Forged") | forged)
        self.shop_a.refresh_from_db()
        self.assertEqual(self.shop_a.name, "Forged")
        self.assertEqual(self.shop_a.owner, self.user_a)
        self.assert_shop_b_unchanged()

    def test_new_user_cannot_create_a_shop_for_someone_else(self):
        new_user = User.objects.create_user("c@example.com", "Str0ng-Murgh-Pass!")
        self.client.force_login(new_user)
        self.client.post(CREATE, shop_data(name="Gamma") | {"owner": self.user_b.pk})
        self.assertEqual(Shop.objects.get(name="Gamma").owner, new_user)
        self.assert_shop_b_unchanged()

    def test_shop_owner_cannot_open_the_admin(self):
        for url in (
            reverse("admin:shops_shop_changelist"),
            reverse("admin:shops_shop_change", args=[self.shop_b.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_private_pages_are_not_cached(self):
        for url in (DASHBOARD, EDIT):
            with self.subTest(url=url):
                self.assertIn("no-store", self.client.get(url)["Cache-Control"])
