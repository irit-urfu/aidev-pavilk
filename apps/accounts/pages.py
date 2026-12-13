from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from . import services
from .models import Account


@never_cache
@require_GET
def entry(request: HttpRequest) -> HttpResponse:
    return render(request, "accounts/entry.html", {
        "registration": request.GET.get("mode") == "register",
        "needs_sign_in": request.GET.get("reason") == "auth",
    })


def page_account(request: HttpRequest) -> Account | None:
    try:
        user_id = services.require_user(request)
    except services.AccountError:
        return None

    account = Account.objects.filter(pk=user_id).first()
    if account is None:
        request.session.flush()
    return account
