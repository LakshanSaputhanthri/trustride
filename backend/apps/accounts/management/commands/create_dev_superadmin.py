from django.conf import settings
from django.core.management.base import BaseCommand

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Local testing: create the platform admin from DEV_SUPERADMIN_* settings (DEBUG only)."

    def handle(self, *args, **options):
        if not settings.DEBUG or not settings.DEV_SUPERADMIN_PASSWORD:
            self.stdout.write("Skipped: needs DEBUG=true and DEV_SUPERADMIN_PASSWORD.")
            return
        phone = settings.DEV_SUPERADMIN_PHONE
        if User.objects.filter(phone=phone).exists():
            self.stdout.write(f"Platform admin {phone} already exists.")
            return
        User.objects.create_superuser(phone, settings.DEV_SUPERADMIN_PASSWORD, full_name="Super Admin")
        login = settings.DEV_SUPERADMIN_LOGIN or phone
        self.stdout.write(self.style.SUCCESS(f"Created platform admin: log into /super/ as {login}."))
