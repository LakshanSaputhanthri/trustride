from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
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
    CustomerSignupSerializer,
    EmailLoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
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

        user = _check_email_password(email, password)
        if user is None:
            return Response({"detail": INVALID_LOGIN}, status=status.HTTP_400_BAD_REQUEST)
        if not user.memberships.filter(is_active=True).exists():
            return Response({"detail": NO_STAFF_ACCOUNT}, status=status.HTTP_403_FORBIDDEN)

        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        return Response({**tokens_for(user), "user": MeSerializer(user).data})


def _site_customer(user, company):
    """The user's customer profile at this company (created on first login), or None if blocked."""
    customer, _created = Customer.objects.get_or_create(
        company=company, user=user, defaults={"full_name": user.full_name, "email": user.email}
    )
    return None if customer.is_blocked else customer


def _check_email_password(email, password):
    """The active user with this email and password, or None. Same work either way."""
    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        User().set_password(password)  # same work as a real check, so timing reveals nothing
        return None
    if not user.check_password(password) or not user.is_active:
        return None
    return user


class SiteLoginView(APIView):
    """Customer login on a company website: email + password."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_login"

    def post(self, request):
        if request.company is None:
            raise NotFound(_("Company not found."))
        ser = EmailLoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = _check_email_password(ser.validated_data["email"], ser.validated_data["password"])
        if user is None:
            return Response({"detail": INVALID_LOGIN}, status=status.HTTP_400_BAD_REQUEST)
        customer = _site_customer(user, request.company)
        if customer is None:
            return Response({"detail": _("Account disabled.")}, status=status.HTTP_403_FORBIDDEN)
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        return Response({**tokens_for(user), "user": MeSerializer(user).data, "customer": CustomerSerializer(customer).data})


class SiteSignupView(APIView):
    """Customer sign-up on a company website: name, email, mobile (checked by SMS code)
    and password. A mobile already used for office or earlier bookings, with no password
    yet, becomes this account, so those bookings show up under My bookings."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "signup"

    def post(self, request):
        if request.company is None:
            raise NotFound(_("Company not found."))
        ser = CustomerSignupSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data

        otp = PhoneOTP.objects.latest_open(d["phone"])
        if otp is None or not otp.check_code(d["code"]):
            return Response({"code": [INVALID_CODE]}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            user = User.objects.select_for_update().filter(phone=d["phone"]).first()
            if user is not None and (user.has_usable_password() or user.email):
                return Response(
                    {"phone": [_("This mobile number already has an account. Please log in.")]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if user is None:
                user = User(phone=d["phone"], preferred_language=request.LANGUAGE_CODE)
            if not user.is_active:
                return Response({"detail": _("Account disabled.")}, status=status.HTTP_403_FORBIDDEN)
            user.full_name, user.email = d["full_name"], d["email"]
            user.set_password(d["password"])
            user.last_login = timezone.now()
            user.save()
            customer = _site_customer(user, request.company)
            if customer is None:
                transaction.set_rollback(True)
                return Response({"detail": _("Account disabled.")}, status=status.HTTP_403_FORBIDDEN)
            changed = [f for f in ("full_name", "email") if not getattr(customer, f)]
            for f in changed:
                setattr(customer, f, getattr(user, f))
            if changed:
                customer.save(update_fields=[*changed, "updated_at"])
        return Response(
            {**tokens_for(user), "user": MeSerializer(user).data, "customer": CustomerSerializer(customer).data},
            status=status.HTTP_201_CREATED,
        )


class PasswordResetRequestView(APIView):
    """Forgot password on a company website: emails a reset link. Always answers the same,
    so it doesn't reveal which emails have accounts."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        if request.company is None:
            raise NotFound(_("Company not found."))
        ser = PasswordResetRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = User.objects.filter(email__iexact=ser.validated_data["email"], is_active=True).first()
        if user is not None:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            lang = request.LANGUAGE_CODE if request.LANGUAGE_CODE in dict(settings.LANGUAGES) else "en"
            link = (
                settings.SITE_URL_TEMPLATE.format(slug=request.company.slug)
                + f"/{lang}/reset-password?uid={uid}&token={token}"
            )
            send_mail(
                _("Reset your password - %(company)s") % {"company": request.company.name},
                _(
                    "Hello,\n\nOpen this link to choose a new password for %(company)s:\n%(link)s\n\n"
                    "The link works for 3 days. If you didn't ask for this, ignore this email."
                )
                % {"company": request.company.name, "link": link},
                None,
                [user.email],
                fail_silently=True,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetConfirmView(APIView):
    """Sets a new password from the emailed link."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        ser = PasswordResetConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            pk = force_str(urlsafe_base64_decode(ser.validated_data["uid"]))
            user = User.objects.get(pk=pk, is_active=True)
        except (ValueError, TypeError, OverflowError, User.DoesNotExist):
            user = None
        if user is None or not default_token_generator.check_token(user, ser.validated_data["token"]):
            return Response(
                {"detail": _("This reset link is invalid or has expired. Please ask for a new one.")},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            validate_password(ser.validated_data["new_password"], user)
        except DjangoValidationError as exc:
            return Response({"new_password": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(ser.validated_data["new_password"])
        user.save(update_fields=["password"])
        return Response(status=status.HTTP_204_NO_CONTENT)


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
