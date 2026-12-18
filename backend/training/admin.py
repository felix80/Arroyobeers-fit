from django.contrib import admin
from .models import Profile,Activity,Workout,Event,Reference
for model in [Profile,Activity,Workout,Event,Reference]: admin.site.register(model)
