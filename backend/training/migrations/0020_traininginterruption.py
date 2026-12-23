from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("training", "0019_activityqualitycache")]
    operations = [
        migrations.CreateModel(
            name="TrainingInterruption",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("began_on", models.DateField()),
                ("return_on", models.DateField(blank=True, null=True)),
                ("reviewed_on", models.DateField(blank=True, null=True)),
                ("weekly_cap_minutes", models.PositiveIntegerField(blank=True, null=True, validators=[MinValueValidator(1), MaxValueValidator(2400)])),
                ("session_cap_minutes", models.PositiveIntegerField(blank=True, null=True, validators=[MinValueValidator(1), MaxValueValidator(1440)])),
                ("revision", models.PositiveIntegerField(default=1, editable=False)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={"constraints":[
                models.UniqueConstraint(fields=["user"], condition=models.Q(reviewed_on__isnull=True), name="one_open_training_interruption"),
                models.CheckConstraint(condition=models.Q(return_on__isnull=True, reviewed_on__isnull=True, weekly_cap_minutes__isnull=True, session_cap_minutes__isnull=True) |
                    (models.Q(return_on__isnull=False, return_on__gte=models.F("began_on"), weekly_cap_minutes__gte=1, weekly_cap_minutes__lte=2400,
                              session_cap_minutes__isnull=False, weekly_cap_minutes__isnull=False, session_cap_minutes__gte=1, session_cap_minutes__lte=1440) & models.Q(session_cap_minutes__lte=models.F("weekly_cap_minutes")) &
                     (models.Q(reviewed_on__isnull=True) | models.Q(reviewed_on__gte=models.F("return_on")))),
                    name="training_interruption_order_and_caps"),
            ]},
        ),
    ]
