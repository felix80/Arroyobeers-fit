from rest_framework import serializers
from .models import Profile, Activity, Workout, Event, Reference, FTPRecord, HRThresholdRecord, Competition, SeasonBlock, CoachNote
from .metrics import activity_metrics, effective_ftp
from .workout_fit import validate_steps

class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model=Profile
        fields=["ftp","weekly_hours","goals","availability","age","weight_kg","experience","has_power","has_hr","has_trainer","training_venues","preferred_discipline","intensity_preference","max_hr","resting_hr","rest_days","daily_limits"]

    def validate_rest_days(self,value):
        if not isinstance(value,list) or any(type(day) is not int or not 0<=day<=6 for day in value) or len(set(value))!=len(value):
            raise serializers.ValidationError("Días enteros únicos de 0 (lunes) a 6 (domingo).")
        return sorted(value)

    def validate_daily_limits(self,value):
        if not isinstance(value,dict) or any(day not in "0123456" or len(day)!=1 or type(minutes) is not int or not 0<=minutes<=360 for day,minutes in value.items()):
            raise serializers.ValidationError("Límites de 0 a 360 minutos por día.")
        return value

    def validate(self,attrs):
        def current(key,default=None):
            return attrs.get(key,getattr(self.instance,key,default))
        maximum,resting=current("max_hr"),current("resting_hr")
        if maximum is not None and resting is not None and maximum<=resting:
            raise serializers.ValidationError("La FC máxima debe superar a la FC en reposo.")
        if current("intensity_preference")=="power" and current("has_power") is False:
            raise serializers.ValidationError("No puedes elegir potencia si has indicado que no dispones de medición.")
        if current("intensity_preference")=="heart_rate" and current("has_hr") is False:
            raise serializers.ValidationError("No puedes elegir pulso si has indicado que no dispones de pulsómetro.")
        if any(current("daily_limits",{}).get(str(day),0)>0 for day in current("rest_days",[])):
            raise serializers.ValidationError("Los días de descanso no pueden tener minutos disponibles.")
        from cycling_library.modalities import venue_map
        from cycling_engine import InputError
        try:
            venue_map({k:current(k, [] if k=="rest_days" else None) for k in ("training_venues","has_trainer","rest_days")})
        except InputError as exc:
            raise serializers.ValidationError(str(exc)) from None
        return attrs

class ActivitySerializer(serializers.ModelSerializer):
    metrics=serializers.SerializerMethodField()
    effective_ftp=serializers.SerializerMethodField()
    def get_effective_ftp(self,obj): return effective_ftp(obj,self.context.get("ftp_history"))
    class Meta:
        model=Activity
        fields=["id","title","date","minutes","distance_km","elevation_m","normalized_power","ftp_at_activity","avg_hr","avg_power","avg_cadence","duration_seconds","started_at","source","metrics","effective_ftp"]
        read_only_fields=["source","duration_seconds","started_at"]
    def validate(self,attrs):
        if self.instance and "date" in attrs and attrs["date"]!=self.instance.date and Workout.objects.filter(linked_activity=self.instance).exists():
            raise serializers.ValidationError("Desvincula primero la actividad de la sesión planificada.")
        if self.instance and self.instance.source in ("fit","garmin"):
            changed=[key for key,value in attrs.items() if key not in ("title","ftp_at_activity") and getattr(self.instance,key)!=value]
            if changed:
                raise serializers.ValidationError("Los datos medidos de una actividad FIT no se pueden modificar.")
        return attrs
    def get_metrics(self,obj): return activity_metrics(obj,self.context.get("ftp_history"))

class WorkoutSerializer(serializers.ModelSerializer):
    linked_activity = serializers.PrimaryKeyRelatedField(read_only=True)
    linked_minutes = serializers.SerializerMethodField()
    def get_linked_minutes(self,obj):
        return obj.linked_activity.minutes if obj.linked_activity_id else None
    class Meta:
        model=Workout
        fields=["id","title","date","minutes","description","completed","steps","actual_minutes","rpe","feedback","linked_activity","linked_minutes"]
    def validate(self,attrs):
        minutes=attrs.get("minutes",self.instance.minutes if self.instance else None)
        steps=attrs.get("steps",self.instance.steps if self.instance else [])
        if self.instance and self.instance.linked_activity_id and attrs.get("date",self.instance.date)!=self.instance.date:
            raise serializers.ValidationError("Desvincula primero la actividad asociada.")
        validate_steps(steps,minutes)
        return attrs

class EventSerializer(serializers.ModelSerializer):
    joined = serializers.SerializerMethodField()
    attendance = serializers.SerializerMethodField()
    class Meta:
        model=Event
        fields=["id","title","date","distance_km","notes","joined","attendance"]
    def get_joined(self,obj):
        if hasattr(obj,"joined_for_user"):return obj.joined_for_user
        return obj.participants.filter(pk=self.context["request"].user.pk).exists()
    def get_attendance(self,obj):
        if hasattr(obj,"attendance_count"):return obj.attendance_count
        return obj.participants.count()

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

class CompetitionSerializer(serializers.ModelSerializer):
    class Meta:
        model=Competition
        fields=["id","title","date","discipline","distance_km","elevation_m","priority","notes"]

class SeasonBlockSerializer(serializers.ModelSerializer):
    class Meta:
        model=SeasonBlock
        fields=["id","title","start","end","focus","weekly_minutes","notes"]
    def validate(self,attrs):
        from datetime import timedelta
        start=attrs.get("start",getattr(self.instance,"start",None))
        end=attrs.get("end",getattr(self.instance,"end",None))
        if end<start or end-start>timedelta(days=365):
            raise serializers.ValidationError("Fechas ordenadas y bloque de hasta 366 días.")
        qs=SeasonBlock.objects.filter(user=self.context["request"].user,start__lte=end,end__gte=start)
        if self.instance: qs=qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("El bloque se solapa con otro existente.")
        return attrs

class CoachNoteSerializer(serializers.ModelSerializer):
    class Meta:
        model=CoachNote
        fields=["id","created_at","task","summary","response"]
        read_only_fields=["id","created_at"]
