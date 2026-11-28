from django.urls import path

from . import views

app_name = "sales"

urlpatterns = [
    path("", views.SaleListView.as_view(), name="list"),
    path("export/", views.SaleExportView.as_view(), name="export"),
    path("new/", views.SaleCreateView.as_view(), name="new"),
    path("history/", views.SaleHistoryView.as_view(), name="history"),
    path("price/", views.DailyPriceView.as_view(), name="price"),
    path("<int:pk>/", views.SaleDetailView.as_view(), name="detail"),
    path("<int:pk>/correct/", views.SaleCorrectView.as_view(), name="correct"),
    path("<int:pk>/delete/", views.SaleDeleteView.as_view(), name="delete"),
]
