import re
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts import forms as account_forms

User = get_user_model()
PASSWORD = "Str0ng-Murgh-Pass!"
NEW_PASSWORD = "An0ther-Safe-Pass!"


def is_logged_in(client):
    return "_auth_user_id" in client.session


class RegistrationTests(TestCase):
    url = reverse("accounts:register")

    def register(self, **overrides):
        data = {"email": "owner@example.com", "password1": PASSWORD, "password2": PASSWORD}
        return self.client.post(self.url, data | overrides)

    def test_page_loads(self):
        self.assertContains(self.client.get(self.url), "Create your account")

    def test_creates_user_logs_in_and_goes_to_shop_setup(self):
        response = self.register()
        self.assertRedirects(response, reverse("shops:create"))
        self.assertTrue(is_logged_in(self.client))
        user = User.objects.get()
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotEqual(user.password, PASSWORD)

    def test_email_is_saved_in_lowercase(self):
        self.register(email="Owner@Example.COM")
        self.assertEqual(User.objects.get().email, "owner@example.com")

    def test_duplicate_email_is_rejected_ignoring_case(self):
        User.objects.create_user("owner@example.com", PASSWORD)
        response = self.register(email="OWNER@example.com")
        self.assertContains(response, "An account with this email already exists.", count=1)
        self.assertEqual(User.objects.count(), 1)

    def test_database_rejects_duplicate_email_ignoring_case(self):
        User.objects.create_user("owner@example.com", PASSWORD)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.bulk_create([User(email="OWNER@example.com")])

    def test_weak_passwords_are_rejected(self):
        for password in ("Sh0rt!", "password123", "918273645501", "owner@example.com"):
            with self.subTest(password=password):
                response = self.register(password1=password, password2=password)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors)
        self.assertFalse(User.objects.exists())

    def test_mismatched_passwords_are_rejected(self):
        response = self.register(password2=NEW_PASSWORD)
        self.assertIn("password2", response.context["form"].errors)
        self.assertFalse(User.objects.exists())

    def test_staff_flags_cannot_be_posted(self):
        self.register(is_staff="on", is_superuser="on")
        user = User.objects.get()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_logged_in_user_is_redirected(self):
        self.client.force_login(User.objects.create_user("a@example.com", PASSWORD))
        response = self.client.get(self.url)
        self.assertRedirects(response, reverse("shops:dashboard"), fetch_redirect_response=False)


class LoginLogoutTests(TestCase):
    url = reverse("accounts:login")

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("owner@example.com", PASSWORD)

    def log_in(self, email="owner@example.com", password=PASSWORD, **extra):
        return self.client.post(self.url, {"username": email, "password": password, **extra})

    def test_valid_login(self):
        response = self.log_in()
        self.assertRedirects(response, reverse("shops:dashboard"), fetch_redirect_response=False)
        self.assertTrue(is_logged_in(self.client))

    def test_email_is_case_insensitive(self):
        self.log_in(email="OWNER@Example.com")
        self.assertTrue(is_logged_in(self.client))

    def test_wrong_password_and_unknown_email_get_the_same_error(self):
        wrong = self.log_in(password="wrong-password")
        unknown = self.log_in(email="nobody@example.com")
        self.assertFalse(is_logged_in(self.client))
        self.assertTrue(wrong.context["form"].non_field_errors())
        self.assertEqual(
            wrong.context["form"].non_field_errors(),
            unknown.context["form"].non_field_errors(),
        )

    def test_inactive_user_cannot_log_in(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.log_in()
        self.assertFalse(is_logged_in(self.client))

    def test_next_url_on_another_site_is_ignored(self):
        response = self.log_in(next="https://evil.example/")
        self.assertRedirects(response, reverse("shops:dashboard"), fetch_redirect_response=False)

    def test_session_key_changes_on_login(self):
        session = self.client.session
        session["before"] = "login"
        session.save()
        old_key = session.session_key
        self.log_in()
        self.assertNotEqual(self.client.session.session_key, old_key)

    def test_logout_ends_the_session(self):
        self.log_in()
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, self.url)
        self.assertFalse(is_logged_in(self.client))

    def test_header_has_a_logout_icon_with_confirmation(self):
        self.log_in()
        response = self.client.get(reverse("shops:create"))
        self.assertContains(response, 'aria-label="Log out"')
        self.assertContains(response, "data-confirm-logout")
        self.assertContains(response, "data-logout-dialog")
        self.assertNotContains(response, 'class="app-logout"')

    def test_logout_by_get_is_not_allowed(self):
        self.log_in()
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertTrue(is_logged_in(self.client))


class PasswordResetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("owner@example.com", PASSWORD)

    def setUp(self):
        cache.clear()  # reset email limits from other tests

    def request_reset(self, email="owner@example.com"):
        return self.client.post(reverse("accounts:password_reset"), {"email": email})

    def reset_link(self):
        self.request_reset()
        return re.search(r"https?://testserver(/\S+)", mail.outbox[-1].body).group(1)

    def set_password(self, link, password):
        form_url = self.client.get(link, follow=True).request["PATH_INFO"]
        data = {"new_password1": password, "new_password2": password}
        return self.client.post(form_url, data)

    def test_email_is_sent_to_the_owner(self):
        self.assertRedirects(self.request_reset(), reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["owner@example.com"])

    def test_unknown_email_gets_the_same_response_but_no_email(self):
        response = self.request_reset("nobody@example.com")
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(mail.outbox, [])

    def test_link_changes_the_password(self):
        response = self.set_password(self.reset_link(), NEW_PASSWORD)
        self.assertRedirects(response, reverse("accounts:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))

    def test_link_works_only_once(self):
        link = self.reset_link()
        self.set_password(link, NEW_PASSWORD)
        self.assertContains(self.client.get(link, follow=True), "This link is not valid")

    def test_invalid_link_is_rejected(self):
        link = reverse("accounts:password_reset_confirm", args=["MQ", "bad-token"])
        self.assertContains(self.client.get(link), "This link is not valid")

    def test_weak_new_password_is_rejected(self):
        response = self.set_password(self.reset_link(), "password123")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def ask_from_login_page(self, email="owner@example.com"):
        return self.client.post(
            reverse("accounts:password_reset"), {"email": email}, HTTP_ACCEPT="application/json"
        )

    def test_login_page_has_the_reset_window(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, "data-reset-dialog")
        self.assertContains(response, 'id="reset_email"')

    def test_window_gets_the_same_answer_for_known_and_unknown_emails(self):
        known = self.ask_from_login_page()
        unknown = self.ask_from_login_page("nobody@example.com")
        self.assertEqual(known.status_code, 200)
        self.assertEqual(known.json(), unknown.json())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["owner@example.com"])

    def test_window_shows_an_invalid_email_error(self):
        response = self.ask_from_login_page("not-an-email")
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json()["errors"])
        self.assertEqual(mail.outbox, [])

    def test_only_one_email_per_minute_for_an_address(self):
        self.ask_from_login_page()
        second = self.ask_from_login_page("OWNER@example.com")
        self.assertEqual(second.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)

    def test_too_many_requests_from_one_device_are_refused(self):
        for number in range(10):
            self.ask_from_login_page(f"person{number}@example.com")
        response = self.ask_from_login_page()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(mail.outbox, [])

    def test_failed_email_can_be_retried_straight_away(self):
        with mock.patch.object(account_forms.PasswordResetForm, "send_mail", side_effect=OSError):
            with self.assertLogs("accounts.views", "ERROR"):
                first = self.ask_from_login_page()
        self.assertEqual(first.status_code, 200)
        self.ask_from_login_page()
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(BEHIND_HTTPS_PROXY=True)
    def test_limit_counts_each_visitor_behind_the_proxy(self):
        def ask(ip):
            return self.client.post(
                reverse("accounts:password_reset"),
                {"email": "nobody@example.com"},
                HTTP_ACCEPT="application/json",
                REMOTE_ADDR="127.0.0.1",
                HTTP_X_FORWARDED_FOR=f"9.9.9.9, {ip}",  # first part is typed by the visitor
            )

        for _ in range(10):
            ask("1.1.1.1")
        self.assertEqual(ask("1.1.1.1").status_code, 429)
        self.assertEqual(ask("2.2.2.2").status_code, 200)

    def test_reset_logs_out_existing_sessions(self):
        other_device = Client()
        other_device.force_login(self.user)
        self.set_password(self.reset_link(), NEW_PASSWORD)
        response = other_device.get(reverse("shops:create"))
        self.assertRedirects(
            response, f"{reverse('accounts:login')}?next={reverse('shops:create')}"
        )


class SecurityTests(TestCase):
    def test_posts_without_a_csrf_token_are_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(User.objects.create_user("owner@example.com", PASSWORD))
        names = (
            "accounts:register",
            "accounts:login",
            "accounts:logout",
            "accounts:password_reset",
            "shops:create",
            "shops:edit",
        )
        for name in names:
            with self.subTest(view=name):
                self.assertEqual(client.post(reverse(name)).status_code, 403)

    def test_session_cookie_flags(self):
        User.objects.create_user("owner@example.com", PASSWORD)
        response = self.client.post(
            reverse("accounts:login"), {"username": "owner@example.com", "password": PASSWORD}
        )
        cookie = response.cookies[settings.SESSION_COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")

    def test_default_timezone_is_kolkata(self):
        self.assertEqual(settings.TIME_ZONE, "Asia/Kolkata")
        self.assertTrue(settings.USE_TZ)

    def test_superuser_can_open_user_admin_pages(self):
        self.client.force_login(User.objects.create_superuser("admin@example.com", PASSWORD))
        for name in ("changelist", "add"):
            with self.subTest(page=name):
                response = self.client.get(reverse(f"admin:accounts_user_{name}"))
                self.assertEqual(response.status_code, 200)
