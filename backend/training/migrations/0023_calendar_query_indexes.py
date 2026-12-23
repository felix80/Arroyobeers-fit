from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("training", "0022_competition_preparation")]
    operations = [
        migrations.AddIndex(
            model_name="activity",
            index=models.Index(fields=["user","date","id"],name="activity_user_date_id_idx"),
        ),
        migrations.AddIndex(
            model_name="workout",
            index=models.Index(fields=["user","date","id"],name="workout_user_date_id_idx"),
        ),
    ]
