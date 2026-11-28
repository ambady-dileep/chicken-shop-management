from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from shops.models import Shop

from .formatting import format_inr

PAISA = Decimal("0.01")


def calculate_total(weight_kg, price_per_kg):
    """Weight × price, rounded to the nearest paisa (half a paisa rounds up)."""
    return (weight_kg * price_per_kg).quantize(PAISA, rounding=ROUND_HALF_UP)


class ShopOwnedQuerySet(models.QuerySet):
    def for_shop(self, shop):
        """The only way views may look up records: limited to one shop."""
        return self.filter(shop=shop)


class DailyPriceQuerySet(ShopOwnedQuerySet):
    def price_on(self, shop, date):
        """The price set for that day, or the shop's default price."""
        price = self.for_shop(shop).filter(date=date).values_list("price_per_kg", flat=True)
        return price.first() or shop.default_price_per_kg


class DailyPrice(models.Model):
    """A shop's selling price for one day."""

    shop = models.ForeignKey(
        Shop, on_delete=models.PROTECT, related_name="daily_prices", editable=False
    )
    date = models.DateField()
    price_per_kg = models.DecimalField(
        "price per kg (₹)",
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(PAISA)],
    )

    objects = DailyPriceQuerySet.as_manager()

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(fields=["shop", "date"], name="sales_dailyprice_unique_day"),
            models.CheckConstraint(
                condition=models.Q(price_per_kg__gt=0), name="sales_dailyprice_price_positive"
            ),
        ]

    def __str__(self):
        return f"{self.date}: ₹{format_inr(self.price_per_kg)}"


def start_of_day(date):
    return timezone.make_aware(datetime.combine(date, time.min))


class SaleQuerySet(ShopOwnedQuerySet):
    def between(self, first_day, last_day):
        """Sales from first_day to last_day, both included, in Kolkata time."""
        return self.filter(
            sold_at__gte=start_of_day(first_day),
            sold_at__lt=start_of_day(last_day + timedelta(days=1)),
        )

    def summary(self):
        zero = Decimal("0")
        return self.aggregate(
            count=models.Count("pk"),
            weight_kg=models.Sum("weight_kg", default=zero),
            total_amount=models.Sum("total_amount", default=zero),
        )


class Sale(models.Model):
    """One sale. It keeps its own price, so later price changes never alter it."""

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name="sales", editable=False)
    sold_at = models.DateTimeField("date and time", default=timezone.now)
    weight_kg = models.DecimalField(
        "weight (kg)",
        max_digits=7,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    price_per_kg = models.DecimalField(
        "price per kg (₹)",
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(PAISA)],
    )
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SaleQuerySet.as_manager()

    class Meta:
        ordering = ["-sold_at", "-pk"]
        indexes = [models.Index(fields=["shop", "-sold_at"], name="sales_sale_shop_sold_at")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(weight_kg__gt=0), name="sales_sale_weight_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(price_per_kg__gt=0), name="sales_sale_price_positive"
            ),
        ]

    def __str__(self):
        return f"{self.weight_kg:.3f} kg × ₹{format_inr(self.price_per_kg)} = ₹{format_inr(self.total_amount)}"

    def save(self, *args, **kwargs):
        """The total is always calculated here, never taken from the browser."""
        self.total_amount = calculate_total(Decimal(self.weight_kg), Decimal(self.price_per_kg))
        super().save(*args, **kwargs)


class SaleChange(models.Model):
    """A copy of a sale's values just before it was corrected or deleted."""

    class Action(models.TextChoices):
        CORRECTED = "corrected", "Corrected"
        DELETED = "deleted", "Deleted"

    shop = models.ForeignKey(
        Shop, on_delete=models.PROTECT, related_name="sale_changes", editable=False
    )
    # Empty once the sale itself has been deleted.
    sale = models.ForeignKey(
        Sale,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="changes",
        editable=False,
    )
    action = models.CharField(max_length=10, choices=Action.choices)
    changed_at = models.DateTimeField(default=timezone.now)
    sold_at = models.DateTimeField()
    weight_kg = models.DecimalField(max_digits=7, decimal_places=3)
    price_per_kg = models.DecimalField(max_digits=8, decimal_places=2)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)

    objects = ShopOwnedQuerySet.as_manager()

    class Meta:
        ordering = ["-changed_at", "-pk"]
        indexes = [models.Index(fields=["shop", "-changed_at"], name="sales_change_shop_time")]

    def __str__(self):
        return f"{self.get_action_display()} {self.changed_at:%Y-%m-%d %H:%M}"

    @classmethod
    def record(cls, sale, action):
        """Save the sale's current values. Call before changing or deleting it."""
        return cls.objects.create(
            shop_id=sale.shop_id,
            sale=sale if action == cls.Action.CORRECTED else None,
            action=action,
            sold_at=sale.sold_at,
            weight_kg=sale.weight_kg,
            price_per_kg=sale.price_per_kg,
            total_amount=sale.total_amount,
        )
