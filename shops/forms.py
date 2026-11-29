import re

from django import forms

from config.forms import BootstrapFormMixin

from .models import Shop


class ShopForm(BootstrapFormMixin, forms.ModelForm):
    """The owner is never a form field; views set it from request.user."""

    # Longer than the model field so "+91 98765 43210" can be typed, then cleaned.
    phone_number = forms.CharField(
        max_length=20,
        label="Phone",
        widget=forms.TextInput(
            attrs={"type": "tel", "autocomplete": "tel", "placeholder": "10-digit mobile"}
        ),
    )

    class Meta:
        model = Shop
        fields = ("name", "owner_name", "phone_number", "address", "default_price_per_kg")
        widgets = {
            "owner_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "address": forms.Textarea(attrs={"rows": 2}),
            "default_price_per_kg": forms.NumberInput(
                attrs={"step": "0.01", "inputmode": "decimal"}
            ),
        }
        labels = {"default_price_per_kg": "Price per kg (₹)"}

    def clean_phone_number(self):
        """Store only the 10 digits; the model validator checks the result."""
        phone = re.sub(r"[\s-]", "", self.cleaned_data["phone_number"])
        match = re.fullmatch(r"(?:\+?91|0)?(\d{10})", phone, flags=re.ASCII)
        if not match:
            raise forms.ValidationError("Enter a valid 10-digit Indian mobile number.")
        return match.group(1)
