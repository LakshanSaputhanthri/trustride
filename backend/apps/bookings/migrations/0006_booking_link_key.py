import secrets

from django.db import migrations, models

import apps.bookings.models


def give_each_booking_a_key(apps, schema_editor):
    # A callable default is evaluated once for existing rows, so set a key per booking.
    Booking = apps.get_model("bookings", "Booking")
    for pk in Booking.objects.values_list("pk", flat=True):
        Booking.objects.filter(pk=pk).update(guest_key=secrets.token_urlsafe(32))


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0005_remove_payhere"),
    ]

    operations = [
        migrations.AddField(
            model_name="booking",
            name="guest_key",
            field=models.CharField(db_index=True, default="", editable=False, max_length=64),
            preserve_default=False,
        ),
        migrations.RunPython(give_each_booking_a_key, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="booking",
            name="guest_key",
            field=models.CharField(
                db_index=True, default=apps.bookings.models.new_link_key, editable=False, max_length=64
            ),
        ),
    ]
