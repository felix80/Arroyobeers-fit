from rest_framework import serializers
from .models import Profile, Activity, Workout, Event, Reference, FTPRecord, HRThresholdRecord
from .metrics import activity_metrics, effective_ftp
from .workout_fit import validate_steps

class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model=Profile
        fields=["ftp","weekly_hours","goals","availability"]

class ActivitySerializer(serializers.ModelSerializer):
    metrics=serializers.SerializerMethodField()
    effective_ftp=serializers.SerializerMethodField()
    def get_effective_ftp(self,obj): return effective_ftp(obj)
    class Meta:
        model=Activity
        fields=["id","title","date","minutes","distance_km","elevation_m","normalized_power","ftp_at_activity","avg_hr","avg_power","avg_cadence","duration_seconds","started_at","source","metrics","effective_ftp"]
        read_only_fields=["source","duration_seconds","started_at"]
    def validate(self,attrs):
        if self.instance and self.instance.source in ("fit","garmin"):
            changed=[key for key,value in attrs.items() if key not in ("title","ftp_at_activity") and getattr(self.instance,key)!=value]
            if changed:
                raise serializers.ValidationError("Los datos medidos de una actividad FIT no se pueden modificar.")
        return attrs
    def get_metrics(self,obj): return activity_metrics(obj)

class WorkoutSerializer(serializers.ModelSerializer):
    class Meta:
        model=Workout
        fields=["id","title","date","minutes","description","completed","steps"]
    def validate(self,attrs):
        minutes=attrs.get("minutes",self.instance.minutes if self.instance else None)
        steps=attrs.get("steps",self.instance.steps if self.instance else [])
        validate_steps(steps,minutes)
        return attrs

class EventSerializer(serializers.ModelSerializer):
    joined = serializers.SerializerMethodField()
    attendance = serializers.SerializerMethodField()
    class Meta:
        model=Event
        fields=["id","title","date","distance_km","notes","joined","attendance"]
    def get_joined(self,obj): return obj.participants.filter(pk=self.context["request"].user.pk).exists()
    def get_attendance(self,obj): return obj.participants.count()

class ReferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model=Reference
        fields=["id","title","url","tags","summary"]

class FTPRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model=FTPRecord
        fields=["date","watts"]
    def validate_date(self,value):
        from django.utils import timezone
        if value > timezone.localdate():
            raise serializers.ValidationError("La fecha no puede ser futura.")
        return value

class HRThresholdSerializer(serializers.ModelSerializer):
    class Meta:
        model=HRThresholdRecord
        fields=["date","vt1_bpm","vt2_bpm"]
    def validate(self,attrs):
        from django.utils import timezone
        if attrs["date"]>timezone.localdate() or attrs["vt1_bpm"]>=attrs["vt2_bpm"]:
            raise serializers.ValidationError("Fecha futura o umbrales cardíacos desordenados.")
        return attrs
