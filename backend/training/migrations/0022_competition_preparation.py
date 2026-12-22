from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[("training","0021_training_venues_modalities")]
    operations=[
        migrations.AddField(model_name="competition",name="route_profile",field=models.JSONField(blank=True,default=None,editable=False,null=True)),
        migrations.AddField(model_name="competition",name="race_scenario",field=models.JSONField(blank=True,default=None,editable=False,null=True)),
    ]
