from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token


def entry(request):
    token = get_token(request)
    return HttpResponse(f'<meta name="csrf-token" content="{token}">')


def pending(request):
    return JsonResponse({"error": {"code": "NOT_IMPLEMENTED"}}, status=501)
