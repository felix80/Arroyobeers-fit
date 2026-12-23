from django.contrib import admin
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from training import views, garmin_individual_api, member_identity, challenges
router=DefaultRouter()
router.register("coach-notes",views.CoachNotes,basename="coach-note")
router.register("activities",views.Activities,basename="activity")
router.register("workouts",views.Workouts,basename="workout")
router.register("season-blocks",views.SeasonBlocks,basename="season-block")
router.register("competitions",views.Competitions,basename="competition")
router.register("events",views.Events,basename="event")
router.register("references",views.References,basename="reference")
urlpatterns=[path("api/challenges/",challenges.challenges),path("api/challenges/<int:pk>/",challenges.challenge),path("api/challenges/<int:pk>/eligible/",challenges.eligible),path("api/member-profile/",member_identity.member_profile),path("api/garmin-preferences/",garmin_individual_api.preferences),path("api/garmin-recovery/",garmin_individual_api.recovery),path("api/garmin-connection/",garmin_individual_api.connection),path("",views.home),path("admin/",admin.site.urls),path("api/health/",views.health),path("api/login/",views.Login.as_view()),path("api/logout/",views.logout),path("api/change-password/",views.change_password),path("api/profile/",views.profile),path("api/garmin-history/",views.garmin_history),path("api/dashboard/",views.dashboard),path("api/wellbeing/",views.wellbeing),path("api/calendar/",views.training_calendar),path("api/performance/",views.performance_dashboard),path("api/ftp-history/",views.ftp_history),path("api/hr-thresholds/",views.hr_thresholds),path("api/coach-context/",views.coach_context),path("api/coach-plan/",views.coach_plan),path("api/local-coach/",views.local_coach),path("api/",include(router.urls))]
