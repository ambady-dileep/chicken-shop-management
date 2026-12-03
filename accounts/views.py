import hashlib
import logging
import threading

from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.core.cache import cache
from django.db import connections
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import FormView

from . import forms

logger = logging.getLogger(__name__)


@method_decorator(
    [login_not_required, never_cache, sensitive_post_parameters()], name="dispatch"
)
class RegisterView(FormView):
    template_name = "registration/register.html"
    form_class = forms.RegistrationForm
    success_url = reverse_lazy("shops:create")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("shops:dashboard")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        login(self.request, form.save())
        return super().form_valid(form)


class LoginView(auth_views.LoginView):
    authentication_form = forms.LoginForm
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        # The "Forgot password?" window on the login page uses this form.
        kwargs.setdefault("reset_form", forms.PasswordResetForm(auto_id="reset_%s"))
        return super().get_context_data(**kwargs)


# Reset emails: at most one per address per minute, and a limit per device.
RESET_EMAIL_GAP = 60  # seconds
RESET_ATTEMPTS_PER_IP = 10
RESET_ATTEMPT_WINDOW = 15 * 60  # seconds
TOO_MANY_RESETS = "Too many reset requests. Please wait a few minutes and try again."


def client_ip(request):
    """The visitor's IP address.

    Behind the HTTPS proxy every request comes from the proxy itself, so use the
    address the proxy appended to X-Forwarded-For (the last one). Earlier entries
    can be typed in by anyone, so they are never trusted.
    """
    if settings.BEHIND_HTTPS_PROXY:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "")


def send_reset_email(form, options, throttle_key):
    """Find the account and send the email. If sending fails, lift the
    one-per-minute block so the person can try again straight away."""
    try:
        form.save(**options)
    except Exception:
        cache.delete(throttle_key)
        logger.exception("Password reset email could not be sent")


def send_in_background(form, options, throttle_key):
    """Every request answers at once, whether or not the email has an account,
    so response times cannot reveal who is registered."""

    def run():
        try:
            send_reset_email(form, options, throttle_key)
        finally:
            connections.close_all()  # this thread's own database connection

    threading.Thread(target=run, daemon=True).start()


class PasswordResetView(auth_views.PasswordResetView):
    """Works as a normal page and for the window on the login page (JSON).

    Every valid request gets the same answer, whether or not the email has an
    account, so nobody can use this form to find out who is registered.
    """

    form_class = forms.PasswordResetForm
    email_template_name = "registration/password_reset_email.txt"
    subject_template_name = "registration/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    def wants_json(self):
        return "application/json" in self.request.headers.get("Accept", "")

    def post(self, request, *args, **kwargs):
        key = "pw-reset:ip:" + client_ip(request)
        cache.add(key, 0, RESET_ATTEMPT_WINDOW)
        try:
            attempts = cache.incr(key)
        except ValueError:  # the counter expired between the two calls
            cache.set(key, 1, RESET_ATTEMPT_WINDOW)
            attempts = 1
        if attempts > RESET_ATTEMPTS_PER_IP:
            if self.wants_json():
                return JsonResponse({"error": TOO_MANY_RESETS}, status=429)
            form = self.get_form()
            form.is_valid()
            form.add_error(None, TOO_MANY_RESETS)
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        email = form.cleaned_data["email"].strip().lower()
        key = "pw-reset:email:" + hashlib.sha256(email.encode()).hexdigest()
        if cache.add(key, True, RESET_EMAIL_GAP):
            options = {
                "domain_override": self.request.get_host(),
                "use_https": self.request.is_secure(),
                "token_generator": self.token_generator,
                "from_email": self.from_email,
                "subject_template_name": self.subject_template_name,
                "email_template_name": self.email_template_name,
                "html_email_template_name": self.html_email_template_name,
                "extra_email_context": self.extra_email_context,
            }
            if settings.PASSWORD_RESET_EMAIL_IN_BACKGROUND:
                send_in_background(form, options, key)
            else:
                send_reset_email(form, options, key)
        if self.wants_json():
            return JsonResponse({"ok": True})
        return redirect(self.get_success_url())

    def form_invalid(self, form):
        if self.wants_json():
            errors = {
                name: [error["message"] for error in field_errors]
                for name, field_errors in form.errors.get_json_data().items()
            }
            return JsonResponse({"errors": errors}, status=400)
        return super().form_invalid(form)


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    form_class = forms.SetPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")
