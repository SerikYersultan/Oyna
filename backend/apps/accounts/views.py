from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import IntegrityError, transaction
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from config.errors import EmailExists, InvalidCredentials

from .security import demo_blocks_account, enforce_auth_limit
from .serializers import LoginSerializer, RegistrationSerializer, UserSerializer


@method_decorator([never_cache, csrf_protect], name="dispatch")
class AccountView(APIView):
    pass


class CsrfView(AccountView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"csrfToken": get_token(request._request)})


class AnonymousAccountView(AccountView):
    permission_classes = [AllowAny]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.user.is_authenticated:
            raise PermissionDenied("Sign out before using another account.")


class RegisterView(AnonymousAccountView):
    def post(self, request):
        if settings.ISOLATED_DEMO:
            raise PermissionDenied("Registration is disabled in the public demonstration.")
        enforce_auth_limit(request, "register", 20)
        form = RegistrationSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                user = form.save()
        except IntegrityError as exc:
            constraint = getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None)
            if constraint in {"accounts_user_email_key", "unique_case_insensitive_email"}:
                raise EmailExists from exc
            raise
        return Response(UserSerializer(user).data, status=201)


class LoginView(AnonymousAccountView):
    def post(self, request):
        form = LoginSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        enforce_auth_limit(request, "login", 40, form.validated_data["email"])
        user = authenticate(request._request, **form.validated_data)
        if user is None or demo_blocks_account(user):
            raise InvalidCredentials
        login(request._request, user)
        return Response(UserSerializer(user).data)


class LogoutView(AccountView):
    def post(self, request):
        logout(request._request)
        return Response(status=204)


class MeView(AccountView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)
