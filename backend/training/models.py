from cycling_library.modalities import COMPETITION_CHOICES
from django.db import models
from django.conf import settings
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator

class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    ftp = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(40),MaxValueValidator(700)])
    weekly_hours = models.DecimalField(max_digits=4, decimal_places=1, default=7, validators=[MinValueValidator(0),MaxValueValidator(40)])
    goals = models.TextField(blank=True, max_length=4000)
    availability = models.TextField(blank=True, max_length=2000)
    age = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(18),MaxValueValidator(100)])
    weight_kg = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True, validators=[MinValueValidator(25),MaxValueValidator(300)])
    experience = models.CharField(max_length=16, default="unknown", choices=[("unknown","Sin indicar"),("beginner","Inicial"),("intermediate","Intermedia"),("advanced","Avanzada")])
    has_power = models.BooleanField(null=True, blank=True)
    has_hr = models.BooleanField(null=True, blank=True)
    has_trainer = models.BooleanField(null=True, blank=True)
    training_venues = models.JSONField(null=True, blank=True, default=None)
    preferred_discipline = models.CharField(max_length=16,choices=COMPETITION_CHOICES,null=True,blank=True,default=None)
    intensity_preference = models.CharField(max_length=16, default="unknown", choices=[("unknown","Sin indicar"),("power","Potencia"),("heart_rate","Pulso"),("rpe","Sensaciones")])
    max_hr = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(30),MaxValueValidator(250)])
    resting_hr = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(25),MaxValueValidator(200)])
    rest_days = models.JSONField(default=list, blank=True)
    daily_limits = models.JSONField(default=dict, blank=True)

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
        indexes = [models.Index(fields=["user","date","id"],name="activity_user_date_id_idx")]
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
    linked_activity = models.OneToOneField(Activity,null=True,blank=True,on_delete=models.SET_NULL,related_name="planned_workout")
    actual_minutes = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(1),MaxValueValidator(1440)])
    rpe = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(0),MaxValueValidator(10)])
    feedback = models.TextField(blank=True, max_length=1000)
    class Meta:
        ordering = ["date","id"]
        indexes = [models.Index(fields=["user","date","id"],name="workout_user_date_id_idx")]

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


class Competition(models.Model):
    """Private athlete goal, independent of shared club events."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    date = models.DateField()
    discipline = models.CharField(max_length=16, choices=COMPETITION_CHOICES)
    distance_km = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0.1),MaxValueValidator(2000)])
    elevation_m = models.PositiveIntegerField(null=True, blank=True, validators=[MaxValueValidator(30000)])
    priority = models.CharField(max_length=1, default="B", choices=[("A","Principal"),("B","Secundaria"),("C","Preparación")])
    notes = models.TextField(blank=True, max_length=1000)
    # Derived private route geometry only; never raw GPX or coordinates.
    route_profile = models.JSONField(null=True, blank=True, default=None, editable=False)
    race_scenario = models.JSONField(null=True, blank=True, default=None, editable=False)
    class Meta:
        ordering = ["date","id"]

class SeasonBlock(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    start = models.DateField()
    end = models.DateField()
    focus = models.CharField(max_length=16,choices=[("base","Base"),("build","Desarrollo"),("specific","Específico"),("taper","Puesta a punto"),("recovery","Recuperación"),("other","Otro")])
    weekly_minutes = models.PositiveIntegerField(null=True,blank=True,validators=[MaxValueValidator(2400)])
    notes = models.TextField(blank=True,max_length=1000)
    class Meta:
        ordering = ["start","id"]
        constraints = [models.CheckConstraint(condition=models.Q(end__gte=models.F("start")),name="season_block_ordered_dates")]

class CoachNote(models.Model):
    """Private, explicitly saved follow-up; never shared automatically."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    task = models.CharField(max_length=16, choices=[(x,x) for x in ("review","week","season","adapt","event","question")])
    summary = models.TextField(max_length=2000)
    response = models.TextField(max_length=16000, blank=True)

    class Meta:
        ordering = ["-created_at","-pk"]


class Wellbeing(models.Model):
    """Private, optional daily self-report; 1=less favorable, 5=more favorable."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    sleep = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)])
    legs = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)])
    stress = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)])
    motivation = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)])

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(fields=["user", "date"], name="wellbeing_user_date"),
            models.CheckConstraint(condition=models.Q(sleep__isnull=True) | models.Q(sleep__range=(1, 5)), name="wellbeing_sleep_range"),
            models.CheckConstraint(condition=models.Q(legs__isnull=True) | models.Q(legs__range=(1, 5)), name="wellbeing_legs_range"),
            models.CheckConstraint(condition=models.Q(stress__isnull=True) | models.Q(stress__range=(1, 5)), name="wellbeing_stress_range"),
            models.CheckConstraint(condition=models.Q(motivation__isnull=True) | models.Q(motivation__range=(1, 5)), name="wellbeing_motivation_range"),
            models.CheckConstraint(condition=~models.Q(sleep__isnull=True, legs__isnull=True, stress__isnull=True, motivation__isnull=True), name="wellbeing_any_value"),
        ]


class ScientificPlanBaseline(models.Model):
    """Private, append-only weekly reference, not a calendar workout."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    superseded_at = models.DateTimeField(null=True, editable=False)
    week_start = models.DateField()
    captured_on = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    content = models.JSONField()
    content_digest = models.CharField(max_length=64,editable=False)
    class Meta:
        ordering = ["-week_start"]
        constraints = [
            models.UniqueConstraint(fields=["user","week_start"],condition=models.Q(superseded_at__isnull=True),name="scientific_current_week"),
            models.CheckConstraint(condition=models.Q(captured_on__lt=models.F("week_start")),name="scientific_baseline_prospective"),
        ]

    def save(self,*args,**kwargs):
        if not self._state.adding:
            raise ValueError("La referencia semanal no se puede modificar.")
        return super().save(*args,**kwargs)


class GarminRecoveryConsent(models.Model):
    """Separate revocable opt-in and one encrypted rolling wellness snapshot."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    credential_binding = models.CharField(max_length=64,editable=False)
    generation = models.CharField(max_length=64,editable=False)
    granted_at = models.DateTimeField(auto_now_add=True)
    as_of = models.DateField(null=True,blank=True)
    nonce = models.BinaryField(null=True,blank=True,editable=False)
    ciphertext = models.BinaryField(null=True,blank=True,editable=False)


class ScientificDailyAmendment(models.Model):
    """Append-only accepted reduction/cancellation; original baseline stays intact."""
    baseline = models.ForeignKey(ScientificPlanBaseline,on_delete=models.CASCADE)
    date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    content = models.JSONField()
    content_digest = models.CharField(max_length=64,editable=False)

    class Meta:
        ordering = ["date","pk"]
        constraints = [models.UniqueConstraint(fields=["baseline","date"],name="scientific_daily_one_amendment")]

    def save(self,*args,**kwargs):
        if not self._state.adding:
            raise ValueError("La adaptación aceptada no se puede modificar.")
        return super().save(*args,**kwargs)


class ActivitySeries(models.Model):
    """Private observed FIT evidence; never exposed in activity serializers."""
    activity = models.OneToOneField(Activity, on_delete=models.CASCADE, related_name="observed_series")
    version = models.PositiveSmallIntegerField(default=1, editable=False)
    source_digest = models.CharField(max_length=64, editable=False)
    payload = models.BinaryField(editable=False)
    plain_bytes = models.PositiveIntegerField(editable=False)
    stored_bytes = models.PositiveIntegerField(editable=False)
    captured_at = models.DateTimeField(auto_now_add=True)


class DeviceCandidateIdentity(models.Model):
    """Owner-confirmed identity of a metadata candidate, not sample attribution."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    channel = models.CharField(max_length=5, choices=[("power", "Power"), ("hr", "Heart rate")])
    candidate = models.CharField(max_length=64, editable=False)
    label = models.CharField(max_length=80)
    device_type = models.CharField(max_length=16)
    evidence_date = models.DateField()
    reviewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "channel", "candidate"],
                                                name="unique_owner_device_candidate")]


class ScientificLearningConsent(models.Model):
    """Independent owner opt-in for prospective research, no decision authority."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    generation = models.CharField(max_length=64,editable=False)
    scope = models.CharField(max_length=64,editable=False)
    granted_at = models.DateTimeField(auto_now_add=True)

class MemberIdentity(models.Model):
    """Optional club identity, separate from login and physiological profile."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    nickname = models.CharField(max_length=32, blank=True, default="")
    avatar = models.BinaryField(null=True, blank=True, editable=False)


class ClubChallenge(models.Model):
    """Voluntary club comparison, not a training prescription."""
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=80)
    description = models.CharField(max_length=500, blank=True)
    metric = models.CharField(max_length=16, choices=[("distance","Distancia"),("elevation","Desnivel"),("minutes","Tiempo"),("pedal_time","Pedaladas por tiempo"),("power_time","Potencia por tiempo")])
    duration_s = models.PositiveIntegerField(null=True, blank=True)
    target = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(100000)])
    start = models.DateField()
    end = models.DateField()
    cancelled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start","-pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(end__gte=models.F("start")),name="challenge_ordered_dates"),
            models.CheckConstraint(condition=models.Q(target__range=(1,100000)),name="challenge_target_range"),
            models.CheckConstraint(condition=(models.Q(metric__in=("pedal_time","power_time"),duration_s__isnull=False,duration_s__range=(5,3600)) | models.Q(metric__in=("distance","elevation","minutes"),duration_s__isnull=True)),name="challenge_duration_for_metric"),
        ]


class ChallengeParticipant(models.Model):
    challenge = models.ForeignKey(ClubChallenge, on_delete=models.CASCADE, related_name="participants")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["challenge","user"],name="challenge_unique_participant")]


class ChallengeActivity(models.Model):
    participant = models.ForeignKey(ChallengeParticipant, on_delete=models.CASCADE, related_name="shared")
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE)
    measured_value = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True, editable=False)
    source_digest = models.CharField(max_length=64, blank=True, default="", editable=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["participant","activity"],name="challenge_unique_activity")]


class ActivityQualityCache(models.Model):
    """Encrypted, disposable derived evidence, deleted with its source series."""
    series = models.OneToOneField(ActivitySeries, on_delete=models.CASCADE)
    fingerprint = models.CharField(max_length=64, editable=False)
    payload = models.BinaryField(editable=False)
    plain_bytes = models.PositiveIntegerField(editable=False)


class TrainingInterruption(models.Model):
    """Athlete-declared planning pause and supervised return; no diagnosis stored."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    began_on = models.DateField()
    return_on = models.DateField(null=True, blank=True)
    reviewed_on = models.DateField(null=True, blank=True)
    weekly_cap_minutes = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(2400)])
    session_cap_minutes = models.PositiveIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(1440)])
    revision = models.PositiveIntegerField(default=1, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user"], condition=models.Q(reviewed_on__isnull=True), name="one_open_training_interruption"),
            models.CheckConstraint(condition=models.Q(return_on__isnull=True, reviewed_on__isnull=True, weekly_cap_minutes__isnull=True, session_cap_minutes__isnull=True) |
                (models.Q(return_on__isnull=False, return_on__gte=models.F("began_on"), weekly_cap_minutes__gte=1, weekly_cap_minutes__lte=2400,
                          session_cap_minutes__isnull=False, weekly_cap_minutes__isnull=False, session_cap_minutes__gte=1, session_cap_minutes__lte=1440) & models.Q(session_cap_minutes__lte=models.F("weekly_cap_minutes")) &
                 (models.Q(reviewed_on__isnull=True) | models.Q(reviewed_on__gte=models.F("return_on")))),
                name="training_interruption_order_and_caps"),
        ]
