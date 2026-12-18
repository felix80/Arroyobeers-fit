from django.contrib import admin
from .models import Profile,Activity,Workout,Event,Reference,FTPRecord,HRThresholdRecord,Competition
for model in [Profile,Activity,Workout,Event,Reference,FTPRecord,HRThresholdRecord,Competition]: admin.site.register(model)
