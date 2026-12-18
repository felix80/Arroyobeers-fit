from rest_framework import serializers
from .models import Profile, Activity, Workout, Event, Reference
from .metrics import activity_metrics

class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model=Profile
        fields=["ftp","weekly_hours","goals","availability"]

class ActivitySerializer(serializers.ModelSerializer):
    metrics=serializers.SerializerMethodField()
    class Meta:
        model=Activity
        fields=["id","title","date","minutes","distance_km","elevation_m","normalized_power","ftp_at_activity","avg_hr","avg_power","avg_cadence","duration_seconds","started_at","source","metrics"]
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
        fields=["id","title","date","minutes","description","completed"]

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
