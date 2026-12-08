from uuid import uuid4

from django.http import JsonResponse
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.views import exception_handler


class DomainError(APIException):
    def __init__(self, status, code, message, *, fields=None):
        self.fields = fields
        self.status_code = status
        self.default_code = code
        super().__init__(message)


class InvalidCredentials(APIException):
    status_code = 401
    default_code = "INVALID_CREDENTIALS"
    default_detail = "The email or password is incorrect."


class EmailExists(APIException):
    status_code = 409
    default_code = "EMAIL_EXISTS"
    default_detail = "An account with this email already exists."


def envelope(code, message, fields=None):
    return {
        "error": {
            "code": code,
            "message": message,
            "fields": fields or {},
            "request_id": f"req-{uuid4()}",
        },
    }


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ValidationError):
        fields = response.data if isinstance(response.data, dict) else {"non_field_errors": response.data}
        response.data = envelope("VALIDATION_ERROR", "Check the information you entered.", fields)
        return response
    code = {
        400: "VALIDATION_ERROR",
        401: "AUTH_REQUIRED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        415: "UNSUPPORTED_MEDIA_TYPE",
        429: "RATE_LIMITED",
    }.get(response.status_code, "INTERNAL_ERROR")
    if isinstance(exc, (DomainError, InvalidCredentials, EmailExists)):
        code = exc.default_code
    fields = {"email": [str(exc.detail)]} if isinstance(exc, EmailExists) else getattr(exc, "fields", None)
    response.data = envelope(code, response.data.get("detail", "Request failed."), fields)
    return response


def csrf_failure(request, reason=""):
    return JsonResponse(
        envelope("CSRF_FAILED", "Your security token has expired. Refresh the page and try again."),
        status=403,
    )


def not_found(request, exception=None):
    return JsonResponse(envelope("NOT_FOUND", "This resource could not be found."), status=404)


def bad_request(request, exception=None):
    return JsonResponse(envelope("VALIDATION_ERROR", "The request could not be read."), status=400)


def server_error(request):
    return JsonResponse(envelope("INTERNAL_ERROR", "Something went wrong. Try again shortly."), status=500)
