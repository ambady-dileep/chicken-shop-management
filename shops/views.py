from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db import IntegrityError, transaction
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import CreateView, TemplateView, UpdateView

from sales.models import DailyPrice, Sale

from .forms import ShopForm
from .mixins import ShopRequiredMixin
from .models import Shop


class DashboardView(ShopRequiredMixin, TemplateView):
    template_name = "shops/dashboard.html"

    def get_context_data(self, **kwargs):
        today = timezone.localdate()
        return super().get_context_data(
            today_price=DailyPrice.objects.price_on(self.shop, today),
            today_summary=Sale.objects.for_shop(self.shop).between(today, today).summary(),
            **kwargs,
        )


@method_decorator(never_cache, name="dispatch")
class ShopCreateView(LoginRequiredMixin, CreateView):
    form_class = ShopForm
    template_name = "shops/shop_form.html"
    success_url = reverse_lazy("shops:dashboard")

    def dispatch(self, request, *args, **kwargs):
        if Shop.objects.for_user(request.user).exists():
            return redirect("shops:dashboard")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.owner = self.request.user
        try:
            with transaction.atomic():
                response = super().form_valid(form)
        except IntegrityError:
            # A double submit: the first request already created the shop.
            if not Shop.objects.for_user(self.request.user).exists():
                raise
            return redirect(self.success_url)
        messages.success(self.request, "Your shop is ready.")
        return response


class ShopUpdateView(ShopRequiredMixin, SuccessMessageMixin, UpdateView):
    form_class = ShopForm
    template_name = "shops/shop_form.html"
    success_url = reverse_lazy("shops:dashboard")
    success_message = "Shop profile updated."

    def get_object(self, queryset=None):
        return self.shop
