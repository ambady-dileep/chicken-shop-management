from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    FormView,
    ListView,
    UpdateView,
    View,
)

from shops.mixins import ShopRequiredMixin

from .exports import XLSX_CONTENT_TYPE, build_ledger_workbook
from .formatting import format_inr
from .forms import DailyPriceForm, LedgerFilterForm, SaleCorrectionForm, SaleForm
from .models import DailyPrice, Sale, SaleChange


class OwnSalesMixin(ShopRequiredMixin):
    """Another shop's sale is never in the queryset, so its URL returns 404."""

    def get_queryset(self):
        return Sale.objects.for_shop(self.shop)


class SaleCreateView(ShopRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = SaleForm
    template_name = "sales/sale_new.html"
    success_url = reverse_lazy("sales:new")

    def get_form_kwargs(self):
        price = DailyPrice.objects.price_on(self.shop, timezone.localdate())
        return super().get_form_kwargs() | {
            "instance": Sale(shop=self.shop, price_per_kg=price)
        }

    def get_success_message(self, cleaned_data):
        return f"Saved: {self.object}"


class LedgerMixin(OwnSalesMixin):
    """The shop's own sales, limited to the dates chosen in the query string."""

    def get_queryset(self):
        self.filter_form = LedgerFilterForm(self.request.GET)
        self.period = None
        sales = super().get_queryset()
        if not self.filter_form.is_valid():
            return sales.none()
        self.period = self.filter_form.period
        return sales.between(*self.period) if self.period else sales


class SaleListView(LedgerMixin, ListView):
    template_name = "sales/sale_list.html"
    context_object_name = "sales"
    paginate_by = 25

    def get_context_data(self, **kwargs):
        context = super().get_context_data(
            filter_form=self.filter_form,
            period=self.period,
            period_summary=self.object_list.summary(),
            today=timezone.localdate(),
            **kwargs,
        )
        context["day_groups"] = self.group_by_day(context["sales"])
        return context

    def group_by_day(self, page):
        """The page's sales under one heading per Kolkata day.

        Day totals come from the database, so a day split across two pages
        still shows its full count and amount on both.
        """
        groups = {}
        for sale in page:
            groups.setdefault(timezone.localdate(sale.sold_at), []).append(sale)
        totals = {
            row["day"]: row
            for row in self.object_list.order_by()
            .annotate(day=TruncDate("sold_at", tzinfo=timezone.get_current_timezone()))
            .filter(day__in=groups)
            .values("day")
            .annotate(count=Count("pk"), total=Sum("total_amount"))
        }
        return [
            {"day": day, "sales": sales, "count": totals[day]["count"], "total": totals[day]["total"]}
            for day, sales in groups.items()
        ]


class SaleExportView(LedgerMixin, View):
    def get(self, request):
        sales = self.get_queryset()
        if not self.filter_form.is_valid():
            return redirect(f"{reverse('sales:list')}?{request.GET.urlencode()}")
        if self.period:
            first, last = self.period
            name = f"{first}" if first == last else f"{first}_to_{last}"
        else:
            name = f"all_until_{timezone.localdate()}"
        return FileResponse(
            build_ledger_workbook(sales),
            as_attachment=True,
            filename=f"sales_ledger_{name}.xlsx",
            content_type=XLSX_CONTENT_TYPE,
        )


class SaleDetailView(OwnSalesMixin, DetailView):
    template_name = "sales/sale_detail.html"
    context_object_name = "sale"

    def get_context_data(self, **kwargs):
        changes = SaleChange.objects.for_shop(self.shop).filter(sale=self.object)
        return super().get_context_data(changes=changes, **kwargs)


class SaleCorrectView(OwnSalesMixin, SuccessMessageMixin, UpdateView):
    form_class = SaleCorrectionForm
    template_name = "sales/sale_correct.html"

    def get_success_message(self, cleaned_data):
        return f"Corrected: {self.object}"

    def get_success_url(self):
        return reverse("sales:list")

    def form_valid(self, form):
        """Keep a copy of the old values, then save the correction."""
        with transaction.atomic():
            before = get_object_or_404(self.get_queryset().select_for_update(), pk=self.object.pk)
            fields = ("sold_at", "weight_kg", "price_per_kg")
            if all(getattr(before, name) == getattr(self.object, name) for name in fields):
                messages.info(self.request, "Nothing was changed.")
                return redirect(self.get_success_url())
            SaleChange.record(before, SaleChange.Action.CORRECTED)
            return super().form_valid(form)


class SaleDeleteView(OwnSalesMixin, DeleteView):
    """Asks first (GET), deletes on POST, and keeps a copy in the history."""

    template_name = "sales/sale_delete.html"
    context_object_name = "sale"
    success_url = reverse_lazy("sales:list")

    def form_valid(self, form):
        with transaction.atomic():
            sale = get_object_or_404(self.get_queryset().select_for_update(), pk=self.object.pk)
            SaleChange.record(sale, SaleChange.Action.DELETED)
            sale.delete()
        messages.success(self.request, f"Deleted: {sale}")
        return redirect(self.success_url)


class SaleHistoryView(ShopRequiredMixin, ListView):
    template_name = "sales/history.html"
    context_object_name = "changes"
    paginate_by = 4  # fits one screen

    def get_queryset(self):
        return SaleChange.objects.for_shop(self.shop)


class DailyPriceView(ShopRequiredMixin, FormView):
    """Set the price for a day, or replace it if that day already has one."""

    form_class = DailyPriceForm
    template_name = "sales/daily_price.html"

    def get_initial(self):
        return {"date": timezone.localdate()}

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            today_price=DailyPrice.objects.price_on(self.shop, timezone.localdate()),
            recent_prices=DailyPrice.objects.for_shop(self.shop)[:3],
            **kwargs,
        )

    def form_valid(self, form):
        date, price = form.cleaned_data["date"], form.cleaned_data["price_per_kg"]
        DailyPrice.objects.update_or_create(
            shop=self.shop, date=date, defaults={"price_per_kg": price}
        )
        messages.success(self.request, f"Price for {date:%d %b %Y} is ₹{format_inr(price)} per kg.")
        return redirect("sales:new" if date == timezone.localdate() else "sales:price")
