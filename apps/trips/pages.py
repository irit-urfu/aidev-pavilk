from uuid import UUID

from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.accounts.pages import page_account
from apps.accounts.services import AccountError, record_activity

from . import services
from .models import Currency, Role


@never_cache
@require_GET
def trip_list(request: HttpRequest) -> HttpResponse:
    account = page_account(request)
    if account is None:
        return redirect("/?reason=auth")
    response = render(request, "accounts/trips.html", {
        "account": account,
        "check_save": request.GET.get("reason") == "save",
    })
    record_activity(request)
    return response


@never_cache
@require_GET
def trip_form(request: HttpRequest, trip_id: UUID | None = None) -> HttpResponse:
    account = page_account(request)
    if account is None:
        return redirect("/?reason=auth")

    error = None
    if trip_id is not None:
        try:
            if services.read_trip(trip_id, account.id)["role"] != Role.OWNER:
                error = "Это может сделать только владелец поездки"
        except AccountError as denied:
            error = str(denied)

    response = render(request, "trips/form.html", {
        "account": account,
        "trip_id": trip_id,
        "currencies": Currency.choices,
        "error": error,
    }, status=403 if error else 200)
    if error is None:
        record_activity(request)
    return response
