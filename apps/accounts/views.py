import json
from functools import wraps

from django.core.exceptions import RequestDataTooBig
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache

from . import services


def error_response(error: services.AccountError) -> JsonResponse:
    payload = {"code": error.code, "message": str(error)}
    if error.fields:
        payload["fields"] = error.fields
    return JsonResponse({"error": payload}, status=error.status)


def api_operation(method):
    def decorate(view):
        @never_cache
        @wraps(view)
        def operation(request: HttpRequest):
            if request.method != method:
                response = error_response(
                    services.AccountError("METHOD_NOT_ALLOWED", "Метод недоступен", 405)
                )
                response["Allow"] = method
                return response
            try:
                return view(request)
            except services.AccountError as error:
                return error_response(error)

        return operation

    return decorate


def read_fields(request: HttpRequest, expected: tuple[str, ...]) -> dict[str, str]:
    try:
        values = json.loads(request.body)
        if isinstance(values, dict) and all(isinstance(values.get(key), str) for key in expected):
            fields = {key: values[key] for key in expected}
            if all("\x00" not in value for value in fields.values()):
                for value in fields.values():
                    value.encode("utf-8")
                return fields
    except (ValueError, RecursionError, RequestDataTooBig):
        pass
    raise services.AccountError("INVALID_INPUT", "Проверьте поля", 400)


@never_cache
def entry(request: HttpRequest) -> HttpResponse:
    token = get_token(request)
    return HttpResponse(f'<meta name="csrf-token" content="{token}">')


@api_operation("POST")
def register(request: HttpRequest) -> JsonResponse:
    account = services.register(read_fields(request, ("email", "password", "name")))
    services.start_session(request, account)
    return JsonResponse({"id": str(account.id), "name": account.name}, status=201)


@api_operation("POST")
def login(request: HttpRequest) -> JsonResponse:
    values = read_fields(request, ("email", "password"))
    account = services.authenticate(values["email"], values["password"])
    services.start_session(request, account)
    return JsonResponse({"id": str(account.id), "name": account.name})


@api_operation("POST")
def logout(request: HttpRequest) -> HttpResponse:
    request.session.flush()
    return HttpResponse(status=204)


@api_operation("GET")
def trips(request: HttpRequest) -> JsonResponse:
    services.require_user(request)
    services.record_activity(request)
    return JsonResponse({"trips": []})


@never_cache
def csrf_failure(request: HttpRequest, reason: str = "") -> JsonResponse:
    return error_response(
        services.AccountError("CSRF_FAILED", "Обновите страницу и повторите действие", 403)
    )
