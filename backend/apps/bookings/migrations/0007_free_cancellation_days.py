import math

from django.db import migrations, models


def hours_to_days(apps, schema_editor):
    BookingSettings = apps.get_model("bookings", "BookingSettings")
    for bs in BookingSettings.objects.all():
        bs.free_cancellation_days = math.ceil(bs.free_cancellation_hours / 24)
        bs.save(update_fields=["free_cancellation_days"])


def days_to_hours(apps, schema_editor):
    BookingSettings = apps.get_model("bookings", "BookingSettings")
    for bs in BookingSettings.objects.all():
        bs.free_cancellation_hours = bs.free_cancellation_days * 24
        bs.save(update_fields=["free_cancellation_hours"])


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0006_booking_link_key"),
    ]

    operations = [
        migrations.AddField(
            model_name="bookingsettings",
            name="free_cancellation_days",
            field=models.PositiveSmallIntegerField(
                default=2, help_text="Advance is refundable if cancelled at least this many days before pickup"
            ),
        ),
        migrations.RunPython(hours_to_days, days_to_hours),
        migrations.RemoveField(model_name="bookingsettings", name="free_cancellation_hours"),
    ]
