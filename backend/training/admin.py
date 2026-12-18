from django.contrib import admin
from .models import Profile,Activity,Workout,Event,Reference,FTPRecord
for model in [Profile,Activity,Workout,Event,Reference,FTPRecord]: admin.site.register(model)
