import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("training", "0013_activityseries"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="DeviceCandidateIdentity",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("channel", models.CharField(choices=[("power", "Power"), ("hr", "Heart rate")], max_length=5)),
                ("candidate", models.CharField(editable=False, max_length=64)),
                ("label", models.CharField(max_length=80)),
                ("device_type", models.CharField(max_length=16)),
                ("evidence_date", models.DateField()),
                ("reviewed_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("user", "channel", "candidate"), name="unique_owner_device_candidate")]},
        ),
    ]
