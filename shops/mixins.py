from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache

from .models import Shop


@method_decorator(never_cache, name="dispatch")
class ShopRequiredMixin(LoginRequiredMixin):
    """Load the logged-in user's own shop into ``self.shop``.

    The shop always comes from the session user, never from the URL or form
    data. Users who have not created a shop yet are sent to the setup page.
    """

    shop = None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.shop = Shop.objects.for_user(request.user).first()
        if self.shop is None:
            return redirect("shops:create")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(shop=self.shop, **kwargs)
