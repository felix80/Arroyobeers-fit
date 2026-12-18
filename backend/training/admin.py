from django.contrib import admin
from .models import Profile,Activity,Workout,Event,Reference,FTPRecord,HRThresholdRecord
for model in [Profile,Activity,Workout,Event,Reference,FTPRecord,HRThresholdRecord]: admin.site.register(model)
