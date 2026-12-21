import json
from functools import wraps
from logging import getLogger

from django.core.exceptions import RequestDataTooBig
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache

from . import services


logger = getLogger(__name__)


def error_response(error: services.AccountError) -> JsonResponse:
    payload = {"code": error.code, "message": str(error)}
    if error.fields:
        payload["fields"] = error.fields
    return JsonResponse({"error": payload}, status=error.status)


def api_operation(*methods: str, handle_unexpected: bool = False):
    def decorate(view):
        @never_cache
        @wraps(view)
        def operation(request: HttpRequest, *args, **kwargs):
            if request.method not in methods:
                response = error_response(
                    services.AccountError("METHOD_NOT_ALLOWED", "Метод недоступен", 405)
                )
                response["Allow"] = ", ".join(methods)
                return response
            try:
                return view(request, *args, **kwargs)
            except services.AccountError as error:
                return error_response(error)
            except Exception as error:
                if not handle_unexpected:
                    raise
                logger.error("API operation failed [%s]", type(error).__name__)
                if request.method == "GET":
                    message = "Не удалось загрузить. Проверьте интернет"
                else:
                    message = "Не удалось сохранить действие. Проверьте интернет"
                return error_response(services.AccountError("INTERNAL_ERROR", message, 500))

        return operation

    return decorate


def read_body(request: HttpRequest) -> bytes:
    try:
        return request.body
    except RequestDataTooBig:
        raise services.AccountError("INVALID_INPUT", "Проверьте поля", 400) from None


def read_fields(request: HttpRequest, expected: tuple[str, ...]) -> dict[str, str]:
    body = read_body(request)
    try:
        values = json.loads(body)
        if isinstance(values, dict) and all(isinstance(values.get(key), str) for key in expected):
            fields = {key: values[key] for key in expected}
            if all("\x00" not in value for value in fields.values()):
                for value in fields.values():
                    value.encode("utf-8")
                return fields
    except (ValueError, RecursionError):
        pass
    raise services.AccountError("INVALID_INPUT", "Проверьте поля", 400)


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
    if read_body(request):
        raise services.AccountError("INVALID_INPUT", "Проверьте поля", 400)
    request.session.flush()
    return HttpResponse(status=204)


@never_cache
def csrf_failure(request: HttpRequest, reason: str = "") -> JsonResponse:
    return error_response(
        services.AccountError("CSRF_FAILED", "Обновите страницу и повторите действие", 403)
    )
