from django.apps import AppConfig


class TrainingConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'training'

    def ready(self):
        from django.db.models.signals import pre_delete
        from .models import GarminRecoveryConsent
        from .garmin_wellness import remove_anchor_on_delete
        pre_delete.connect(remove_anchor_on_delete,sender=GarminRecoveryConsent,
                           dispatch_uid="garmin_recovery_anchor_delete")
