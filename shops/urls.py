from django.urls import path

from . import views

app_name = "shops"

# No shop ID appears in any URL: the shop is always the logged-in user's own.
urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("shop/new/", views.ShopCreateView.as_view(), name="create"),
    path("shop/edit/", views.ShopUpdateView.as_view(), name="edit"),
]
