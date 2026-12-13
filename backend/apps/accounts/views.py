from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import Customer, PhoneOTP, User
from .serializers import (
    CustomerSerializer,
    MeSerializer,
    OTPRequestSerializer,
    OTPVerifySerializer,
    PasswordLoginSerializer,
)
from .tasks import send_otp_sms

INVALID_CODE = gettext_lazy("Invalid or expired code.")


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
    portal="staff": admin/driver portal. The user must already exist and belong to
        at least one company; staff accounts are never created here.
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

        if portal == OTPVerifySerializer.PORTAL_SITE and company is None:
            raise NotFound(_("Company not found."))

        otp = PhoneOTP.objects.latest_open(phone)
        if otp is None or not otp.check_code(ser.validated_data["code"]):
            return Response({"detail": INVALID_CODE}, status=status.HTTP_400_BAD_REQUEST)

        if portal == OTPVerifySerializer.PORTAL_STAFF:
            user = User.objects.filter(phone=phone, is_active=True).first()
            if user is None or not user.memberships.filter(is_active=True).exists():
                return Response(
                    {"detail": _("No staff account for this phone number.")},
                    status=status.HTTP_403_FORBIDDEN,
                )
            return Response({**tokens_for(user), "user": MeSerializer(user).data})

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


class PasswordLoginView(TokenObtainPairView):
    serializer_class = PasswordLoginSerializer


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
