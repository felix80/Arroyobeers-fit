import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("training", "0012_scientificdailyamendment")]
    operations = [
        migrations.CreateModel(
            name="ActivitySeries",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("version", models.PositiveSmallIntegerField(default=1, editable=False)),
                ("source_digest", models.CharField(max_length=64, editable=False)),
                ("payload", models.BinaryField(editable=False)),
                ("plain_bytes", models.PositiveIntegerField(editable=False)),
                ("stored_bytes", models.PositiveIntegerField(editable=False)),
                ("captured_at", models.DateTimeField(auto_now_add=True)),
                ("activity", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="observed_series", to="training.activity")),
            ],
        ),
    ]
