from datetime import date

from django import forms
from django.core.validators import MaxValueValidator, MinValueValidator
from django.utils import timezone

from config.forms import BootstrapFormMixin

from .formatting import format_inr
from .models import DailyPrice, Sale


def decimal_input(step, **attrs):
    return forms.NumberInput(attrs={"step": step, "min": step, "inputmode": "decimal", **attrs})


class SaleForm(BootstrapFormMixin, forms.ModelForm):
    """New sale: only the weight is typed. The view sets the shop and the price."""

    # The price the shopkeeper saw on screen. It is only compared, never saved.
    shown_price = forms.DecimalField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Sale
        fields = ("weight_kg",)
        widgets = {
            "weight_kg": decimal_input(
                "0.001", placeholder="0.000", autocomplete="off"
            )
        }

    def clean(self):
        cleaned_data = super().clean()
        price = self.instance.price_per_kg
        if cleaned_data.get("shown_price") != price:
            raise forms.ValidationError(
                f"The price is now ₹{format_inr(price)} per kg. Check the new total and save again."
            )
        return cleaned_data


class SaleCorrectionForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Sale
        fields = ("weight_kg", "price_per_kg", "sold_at")
        widgets = {
            "weight_kg": decimal_input("0.001", autocomplete="off"),
            "price_per_kg": decimal_input("0.01", autocomplete="off"),
            "sold_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
        }

    def clean_sold_at(self):
        sold_at = self.cleaned_data["sold_at"]
        original = self.initial["sold_at"]
        # The input shows minutes only; keep the saved seconds if it was not changed.
        if sold_at == original.replace(second=0, microsecond=0):
            return original
        if sold_at > timezone.now():
            raise forms.ValidationError("The date and time cannot be in the future.")
        return sold_at


class DailyPriceForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = DailyPrice
        fields = ("date", "price_per_kg")
        widgets = {
            "date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "price_per_kg": decimal_input("0.01", autocomplete="off"),
        }


def ledger_date_field(label):
    return forms.DateField(
        label=label,
        required=False,
        validators=[MinValueValidator(date(2000, 1, 1)), MaxValueValidator(date(2100, 12, 31))],
        widget=forms.DateInput(
            format="%Y-%m-%d", attrs={"type": "date", "min": "2000-01-01", "max": "2100-12-31"}
        ),
    )


class LedgerFilterForm(BootstrapFormMixin, forms.Form):
    """No dates: all sales. One date: that day. Two dates: the whole range."""

    from_date = ledger_date_field("From")
    to_date = ledger_date_field("To")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The To calendar starts at the chosen From date (JavaScript keeps it in step).
        try:
            first = date.fromisoformat(self.data.get("from_date", ""))
        except ValueError:
            return
        self.fields["to_date"].widget.attrs["min"] = first.isoformat()

    def clean(self):
        cleaned_data = super().clean()
        first, last = cleaned_data.get("from_date"), cleaned_data.get("to_date")
        if first and last and first > last:
            self.add_error("to_date", "This date must be on or after the From date.")
        return cleaned_data

    @property
    def period(self):
        """(first day, last day), or None for all sales. Call after is_valid()."""
        first, last = self.cleaned_data["from_date"], self.cleaned_data["to_date"]
        if not first and not last:
            return None
        return first or last, last or first
