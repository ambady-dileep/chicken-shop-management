from django.contrib import admin

from .models import Shop


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    """For site staff only. Shop owners never have admin access."""

    list_display = ("name", "owner_name", "phone_number", "owner", "created_at")
    list_select_related = ("owner",)
    search_fields = ("name", "owner_name", "phone_number", "owner__email")
    readonly_fields = ("owner", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False  # shops are created by their owners
