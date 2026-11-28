from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic import RedirectView

# Browsers ask for /favicon.ico; send them to the real icon.
favicon = RedirectView.as_view(url=static("img/favicon.svg"), permanent=True)

urlpatterns = [
    path("favicon.ico", login_not_required(favicon)),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("sales/", include("sales.urls")),
    path("", include("shops.urls")),
]
