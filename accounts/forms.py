from django.contrib.auth import forms as auth_forms
from django.core.exceptions import ValidationError

from config.forms import BootstrapFormMixin

from .models import DUPLICATE_EMAIL_MESSAGE, User


class NoAutofocusMixin:
    """Django puts the cursor in the first field on its own. On phones that
    opens the keyboard and hides the page, so people tap a field when ready."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.pop("autofocus", None)


class RegistrationForm(NoAutofocusMixin, BootstrapFormMixin, auth_forms.BaseUserCreationForm):
    """Only email and password are accepted, so staff flags cannot be posted."""

    class Meta:
        model = User
        fields = ("email",)

    def clean_email(self):
        # Checked here so the message shows once, next to the email field.
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError(DUPLICATE_EMAIL_MESSAGE, code="unique")
        return email


class LoginForm(NoAutofocusMixin, BootstrapFormMixin, auth_forms.AuthenticationForm):
    pass


class PasswordResetForm(NoAutofocusMixin, BootstrapFormMixin, auth_forms.PasswordResetForm):
    pass


class SetPasswordForm(NoAutofocusMixin, BootstrapFormMixin, auth_forms.SetPasswordForm):
    pass
