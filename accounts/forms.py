from django.contrib.auth import forms as auth_forms
from django.core.exceptions import ValidationError

from config.forms import BootstrapFormMixin

from .models import User


# Short, friendly messages for empty fields
REQUIRED = {
    "email": "Enter your email.",
    "username": "Enter your email.",  # the login form calls the email "username"
    "password": "Enter your password.",
    "password1": "Enter a password.",
    "password2": "Enter the password again.",
    "new_password1": "Enter a password.",
    "new_password2": "Enter the password again.",
}
PASSWORD_MISMATCH = "Passwords don't match."
TAKEN_EMAIL = "This email is already registered."


class NoAutofocusMixin:
    """Django puts the cursor in the first field on its own. On phones that
    opens the keyboard and hides the page, so people tap a field when ready.
    Also gives every field short, friendly error messages."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.widget.attrs.pop("autofocus", None)
            if name in REQUIRED:
                field.error_messages["required"] = REQUIRED[name]
            if name == "email":
                field.error_messages["invalid"] = "Enter a valid email."


class RegistrationForm(NoAutofocusMixin, BootstrapFormMixin, auth_forms.BaseUserCreationForm):
    """Only email and password are accepted, so staff flags cannot be posted."""

    error_messages = {"password_mismatch": PASSWORD_MISMATCH}

    class Meta:
        model = User
        fields = ("email",)

    def clean_email(self):
        # Checked here so the message shows once, next to the email field.
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError(TAKEN_EMAIL, code="unique")
        return email


class LoginForm(NoAutofocusMixin, BootstrapFormMixin, auth_forms.AuthenticationForm):
    error_messages = {
        "invalid_login": "Wrong email or password.",
        "inactive": "This account is turned off.",
    }


class PasswordResetForm(NoAutofocusMixin, BootstrapFormMixin, auth_forms.PasswordResetForm):
    pass


class SetPasswordForm(NoAutofocusMixin, BootstrapFormMixin, auth_forms.SetPasswordForm):
    error_messages = {"password_mismatch": PASSWORD_MISMATCH}
