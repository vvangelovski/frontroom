from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.cache import never_cache
from wagtail.admin.views.account import LoginView as WagtailLoginView
from wagtail.users.models import UserProfile


def places(user):
    """The admins that this person can use, the one with the pages first."""
    found = []
    if user.has_perm("wagtailadmin.access_admin"):
        found.append(reverse("wagtailadmin_home"))
    if user.is_active and user.is_staff:
        found.append(reverse("admin:index"))
    return found


class LoginView(WagtailLoginView):
    """Wagtail's page to log in, also for people who only use Backroom."""

    def get_success_url(self):
        """Where they were going, unless that's an admin which isn't for them."""
        open_to_them = places(self.request.user)
        wanted = self.get_redirect_url()
        admins = [reverse("wagtailadmin_home"), reverse("admin:index")]
        for address in admins:
            if wanted.startswith(address) and address not in open_to_them:
                wanted = ""
        return wanted or (open_to_them[0] if open_to_them else "/")

    def get(self, request, *args, **kwargs):
        # Wagtail's own view would ask those who only use Backroom to log in again.
        if places(request.user):
            return redirect(self.get_success_url())
        return super().get(request, *args, **kwargs)


@never_cache
def look(request):
    """
    Light or dark in Backroom, as chosen under "Account" in Wagtail. Someone who picks a theme in
    Backroom's sidebar gets that one instead, in that browser.
    """
    profile = None
    if request.user.is_authenticated:
        profile = UserProfile.objects.filter(user=request.user).first()
    rule = ""
    if profile and profile.theme in ("light", "dark"):
        rule = f":root:not([data-theme]) {{ color-scheme: {profile.theme}; }}\n"
    return HttpResponse(rule, content_type="text/css")
