from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models


class ShopQuerySet(models.QuerySet):
    def for_user(self, user):
        """The only way views may look up shops: limited to the user's own."""
        if not user.is_authenticated:
            return self.none()
        return self.filter(owner=user)


class Shop(models.Model):
    """One tenant of the website. Each account owns exactly one shop."""

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="shop",
        editable=False,
    )
    name = models.CharField("shop name", max_length=120)
    owner_name = models.CharField(max_length=120)
    phone_number = models.CharField(
        max_length=10,
        validators=[
            RegexValidator(r"^[6-9]\d{9}\Z", "Enter a valid 10-digit Indian mobile number.")
        ],
    )
    address = models.TextField(max_length=500)
    default_price_per_kg = models.DecimalField(
        "default price per kg (₹)",
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ShopQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(default_price_per_kg__gt=0),
                name="shops_shop_price_positive",
            ),
        ]

    def __str__(self):
        return self.name
