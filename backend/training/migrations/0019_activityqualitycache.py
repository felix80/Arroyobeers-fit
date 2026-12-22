from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("training", "0018_weekly_reference_history")]
    operations = [
        migrations.CreateModel(
            name="ActivityQualityCache",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("fingerprint", models.CharField(editable=False, max_length=64)),
                ("payload", models.BinaryField(editable=False)),
                ("plain_bytes", models.PositiveIntegerField(editable=False)),
                ("series", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to="training.activityseries")),
            ],
        ),
    ]
