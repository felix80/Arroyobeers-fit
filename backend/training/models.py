from django.db import models
from django.conf import settings
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator

class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    ftp = models.PositiveIntegerField(default=230, validators=[MinValueValidator(40),MaxValueValidator(700)])
    weekly_hours = models.DecimalField(max_digits=4, decimal_places=1, default=7, validators=[MinValueValidator(0),MaxValueValidator(40)])
    goals = models.TextField(blank=True, max_length=4000)
    availability = models.TextField(blank=True, max_length=2000)

class Activity(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    date = models.DateField()
    minutes = models.PositiveIntegerField(validators=[MinValueValidator(1),MaxValueValidator(1440)])
    distance_km = models.FloatField(default=0, validators=[MinValueValidator(0)])
    elevation_m = models.PositiveIntegerField(null=True,blank=True,default=0)
    normalized_power = models.PositiveIntegerField(null=True,blank=True,validators=[MaxValueValidator(2000)])
    ftp_at_activity = models.PositiveIntegerField(null=True,blank=True,validators=[MinValueValidator(40),MaxValueValidator(700)])
    avg_hr = models.PositiveIntegerField(null=True,blank=True,validators=[MaxValueValidator(250)])
    avg_power = models.PositiveIntegerField(null=True,blank=True,validators=[MaxValueValidator(2000)])
    avg_cadence = models.PositiveIntegerField(null=True,blank=True,validators=[MaxValueValidator(250)])
    duration_seconds = models.FloatField(null=True,blank=True,validators=[MinValueValidator(1),MaxValueValidator(86400)])
    started_at = models.DateTimeField(null=True,blank=True)
    heart_rate_summary = models.JSONField(null=True, blank=True, editable=False)
    power_summary = models.JSONField(null=True, blank=True, editable=False)
    file_digest = models.CharField(max_length=64,null=True,blank=True,editable=False)
    garmin_activity_id = models.CharField(max_length=32,null=True,blank=True,editable=False)
    source = models.CharField(max_length=20,default="manual",choices=[("manual","Manual"),("demo","Demostración"),("fit","Archivo FIT"),("garmin","Garmin Connect")])
    class Meta:
        ordering = ["-date","-id"]
        constraints = [
            models.UniqueConstraint(fields=["user","file_digest"],name="unique_user_fit_digest"),
            models.UniqueConstraint(fields=["user","garmin_activity_id"],name="unique_user_garmin_activity"),
        ]

class Workout(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    date = models.DateField()
    minutes = models.PositiveIntegerField(validators=[MinValueValidator(1),MaxValueValidator(1440)])
    description = models.TextField(max_length=4000,blank=True)
    completed = models.BooleanField(default=False)
    steps = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(default=timezone.now,editable=False)
    class Meta:
        ordering = ["date","id"]

class Event(models.Model):
    title = models.CharField(max_length=150)
    date = models.DateField()
    distance_km = models.FloatField(default=0,validators=[MinValueValidator(0)])
    notes = models.TextField(blank=True,max_length=2000)
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL,blank=True)
    class Meta:
        ordering = ["date","id"]

class Reference(models.Model):
    title = models.CharField(max_length=240)
    url = models.URLField()
    tags = models.CharField(max_length=250,blank=True)
    summary = models.TextField(max_length=6000)
    reviewed = models.BooleanField(default=False)

class FTPRecord(models.Model):
    """Athlete-confirmed FTP effective from a calendar date."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    watts = models.PositiveIntegerField(validators=[MinValueValidator(40), MaxValueValidator(700)])
    class Meta:
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["user", "date"], name="unique_user_ftp_date")]

class HRThresholdRecord(models.Model):
    """Athlete-confirmed cycling-specific first and second threshold HR."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    vt1_bpm = models.PositiveIntegerField(validators=[MinValueValidator(30),MaxValueValidator(240)])
    vt2_bpm = models.PositiveIntegerField(validators=[MinValueValidator(30),MaxValueValidator(240)])
    class Meta:
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(fields=["user","date"],name="unique_user_hr_threshold_date"),
            models.CheckConstraint(condition=models.Q(vt1_bpm__lt=models.F("vt2_bpm")),name="ordered_hr_thresholds"),
        ]
