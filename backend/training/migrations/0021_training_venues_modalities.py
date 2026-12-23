from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[("training","0020_traininginterruption")]
    operations=[
        migrations.AddField(model_name="profile",name="training_venues",
                            field=models.JSONField(blank=True,default=None,null=True)),
        migrations.AddField(model_name="profile",name="preferred_discipline",
            field=models.CharField(max_length=16,null=True,blank=True,default=None,choices=[
                ("mtb","MTB (sin especificar)"),("mtb_xco","MTB · XCO"),
                ("mtb_marathon","MTB · XCM"),("road","Carretera"),
                ("gran_fondo","Gran fondo"),("gravel","Gravel"),
                ("indoor","Ciclismo indoor"),("other","Otra")])),
        migrations.AlterField(model_name="competition",name="discipline",
            field=models.CharField(max_length=16,choices=[
                ("mtb","MTB (sin especificar)"),("mtb_xco","MTB · XCO"),
                ("mtb_marathon","MTB · XCM"),("road","Carretera"),
                ("gran_fondo","Gran fondo"),("gravel","Gravel"),
                ("indoor","Ciclismo indoor"),("other","Otra")])),
    ]
