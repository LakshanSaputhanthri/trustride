from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Customer, PhoneOTP, User
from .serializers import (
    CustomerSerializer,
    EmailLoginSerializer,
    MeSerializer,
    OTPRequestSerializer,
    OTPVerifySerializer,
    PasswordChangeSerializer,
)
from .tasks import send_otp_sms

INVALID_CODE = gettext_lazy("Invalid or expired code.")
INVALID_LOGIN = gettext_lazy("Wrong email or password.")
NO_STAFF_ACCOUNT = gettext_lazy("This account doesn't belong to any company.")


def tokens_for(user):
    refresh = RefreshToken.for_user(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


class OTPRequestView(APIView):
    """Send a login code by SMS. Always answers the same way, so it can't be used to
    find out which phone numbers have accounts."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp_request"

    def post(self, request):
        ser = OTPRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        phone = ser.validated_data["phone"]

        if PhoneOTP.daily_limit_reached(phone):
            return Response(
                {"detail": _("Too many codes requested for this number today.")},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        wait = PhoneOTP.seconds_until_resend(phone)
        if wait:
            return Response(
                {"detail": _("Please wait before requesting another code."), "resend_in": wait},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        _otp_obj, code = PhoneOTP.issue(phone)
        company = request.company
        send_otp_sms.delay(
            phone,
            code,
            company_name=company.name if company else "",
            language=request.LANGUAGE_CODE,
        )
        return Response({"detail": _("Code sent."), "resend_in": PhoneOTP.seconds_until_resend(phone)})


class OTPVerifyView(APIView):
    """Exchange a phone + code for JWT tokens.

    portal="site": customer login on a company website. Creates the user and the
        company's Customer profile on first login.
    portal="staff": no longer accepted. The admin and driver portals log in with
        email + password (PasswordLoginView).
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "otp_verify"

    def post(self, request):
        ser = OTPVerifySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        phone = ser.validated_data["phone"]
        portal = ser.validated_data["portal"]
        company = request.company

        if portal == OTPVerifySerializer.PORTAL_STAFF:
            return Response(
                {"detail": _("Staff and drivers log in with email and password.")},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if company is None:
            raise NotFound(_("Company not found."))

        otp = PhoneOTP.objects.latest_open(phone)
        if otp is None or not otp.check_code(ser.validated_data["code"]):
            return Response({"detail": INVALID_CODE}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            user, _created = User.objects.get_or_create(
                phone=phone, defaults={"preferred_language": request.LANGUAGE_CODE}
            )
            if not user.is_active:
                return Response({"detail": _("Account disabled.")}, status=status.HTTP_403_FORBIDDEN)
            customer, _created = Customer.objects.get_or_create(company=company, user=user)
        if customer.is_blocked:
            return Response({"detail": _("Account disabled.")}, status=status.HTTP_403_FORBIDDEN)

        return Response(
            {
                **tokens_for(user),
                "user": MeSerializer(user).data,
                "customer": CustomerSerializer(customer).data,
            }
        )


class PasswordLoginView(APIView):
    """Admin and driver portal login: email + password, both set by the platform admin.
    Only users with an active company membership get in."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_login"

    def post(self, request):
        ser = EmailLoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        email, password = ser.validated_data["email"], ser.validated_data["password"]

        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            User().set_password(password)  # same work as a real check, so timing reveals nothing
            return Response({"detail": INVALID_LOGIN}, status=status.HTTP_400_BAD_REQUEST)
        if not user.check_password(password) or not user.is_active:
            return Response({"detail": INVALID_LOGIN}, status=status.HTTP_400_BAD_REQUEST)
        if not user.memberships.filter(is_active=True).exists():
            return Response({"detail": NO_STAFF_ACCOUNT}, status=status.HTTP_403_FORBIDDEN)

        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        return Response({**tokens_for(user), "user": MeSerializer(user).data})


class PasswordChangeView(APIView):
    """A logged-in user changes their own password."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_login"

    def post(self, request):
        ser = PasswordChangeSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        data = MeSerializer(request.user).data
        if request.company:
            customer = Customer.objects.for_company(request.company).filter(user=request.user).first()
            data["customer"] = CustomerSerializer(customer).data if customer else None
        return Response(data)

    def patch(self, request):
        ser = MeSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)
