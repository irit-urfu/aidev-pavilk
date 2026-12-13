from urllib.parse import urlencode

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.trips.invite_tokens import valid_invite_token

from . import services
from .models import Account


@never_cache
@require_GET
def entry(request: HttpRequest) -> HttpResponse:
    token = request.GET.get("invite", "")
    invite = token if valid_invite_token(token) else None
    entry_path = reverse("account_entry")
    query = {"invite": invite} if invite else {}
    response = render(request, "accounts/entry.html", {
        "registration": request.GET.get("mode") == "register",
        "needs_sign_in": request.GET.get("reason") == "auth",
        "invite": invite,
        "login_url": entry_path + ("?" + urlencode(query) if query else ""),
        "register_url": entry_path + "?" + urlencode({"mode": "register", **query}),
        "destination": reverse("invitation", kwargs={"token": invite}) if invite else reverse("trip_list"),
    })
    if invite:
        response["Referrer-Policy"] = "no-referrer"
    return response


def page_account(request: HttpRequest) -> Account | None:
    try:
        user_id = services.require_user(request)
    except services.AccountError:
        return None

    account = Account.objects.filter(pk=user_id).first()
    if account is None:
        request.session.flush()
    return account
