from django.contrib import admin
from .models import Profile,Activity,Workout,Event,Reference,FTPRecord,HRThresholdRecord,Competition,SeasonBlock
for model in [Profile,Activity,Workout,Event,Reference,FTPRecord,HRThresholdRecord,Competition,SeasonBlock]: admin.site.register(model)
