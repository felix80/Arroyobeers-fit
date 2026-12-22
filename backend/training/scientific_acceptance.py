"""Explicit commit of a recomputed scientific draft, never client-supplied sessions."""
from datetime import date,timedelta
from django.contrib.auth import get_user_model
from django.core import signing
from django.db import IntegrityError,transaction,OperationalError
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from rest_framework.exceptions import ValidationError
from cycling_engine import InputError
from cycling_adaptive.adaptive import digest
from .local_coach import StaleDraftReview,planning_inputs
from .models import ScientificPlanBaseline,Workout
from .workout_fit import validate_steps

SALT="cycling-explicit-plan-acceptance-v1"


def _week(today):
    return today-timedelta(days=today.weekday())+timedelta(days=7)


def _digest(value):
    try:return digest(value)
    except (ValueError,TypeError,OverflowError):raise InputError("Datos inválidos") from None


def _validated_rows(rows,week,structured=False):
    if not isinstance(rows,list) or not 1<=len(rows)<=5:raise InputError("Borrador no válido")
    dates=set();out=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"date","minutes","title","description","steps"}:raise InputError("Sesión no válida")
        try:d=date.fromisoformat(row["date"])
        except (ValueError,TypeError):raise InputError("Fecha no válida") from None
        if d.isoformat()!=row["date"] or not week<=d<=week+timedelta(days=6) or d in dates:
            raise InputError("Fecha fuera de semana o repetida")
        dates.add(d)
        if type(row["minutes"]) is not int or not 20<=row["minutes"]<=180:raise InputError("Duración no válida")
        if not isinstance(row["title"],str) or not 1<=len(row["title"])<=150 or not isinstance(row["description"],str) or len(row["description"])>4000:
            raise InputError("Texto no válido")
        try:steps=validate_steps(row["steps"],row["minutes"],allow_empty=False)
        except ValidationError:raise InputError("Pasos FIT no válidos") from None
        if not structured and any(s["target"]!="open" or s["low"] is not None or s["high"] is not None or s["intensity"] not in ("warmup","active","recovery","cooldown") for s in steps):
            raise InputError("Objetivo no autorizado")
        out.append({**row,"steps":steps})
    return sorted(out,key=lambda r:r["date"])


def offer_draft(user,today,review,out,native_rows,existing):
    """Expose exactly the validated soft timed steps and an expiring offer."""
    from .interruption import state as interruption_state,weekly_guard
    live=interruption_state(user,today)
    week=_week(today)
    structured="structure" in review
    if live["status"]=="paused" or (live["status"]=="return_review" and structured and
            (not isinstance(review["structure"],dict) or review["structure"].get("kind") not in ("easy","deload"))):
        reason=weekly_guard(user,today,review,[],existing,current=live)
        out.update(status="blocked",can_accept=False,plan_creation_enabled=False,sessions=[],draft_minutes=0)
        out["reasons"].append(reason)
        return out
    from .structured import structure
    from garmin_bridge.django_source import snapshot_from_models
    from . import models
    native_rows=structure(snapshot_from_models(models,user.pk,today),today,review,out["basis"],native_rows,user=user)
    out["draft_minutes"]=sum(r["minutes"] for r in native_rows)
    rows=_validated_rows(native_rows,week,structured)
    from cycling_planner.periodization import distribution
    out["basis"]["planned_distribution"]=distribution(rows,out["basis"]["budget"])
    reason=weekly_guard(user,today,review,rows,existing,current=live)
    if reason:
        out.update(status="blocked",can_accept=False,plan_creation_enabled=False,sessions=[],draft_minutes=0)
        out["reasons"].append(reason)
        return out
    out["sessions"]=rows
    out["can_accept"]=False
    if len(existing)+len(rows)>100 or any(r["completed"] or r["actual_minutes"] is not None or not 1<=r["minutes"]<=1440 for r in existing):
        out["reasons"].append("Revisa las sesiones futuras antes de aceptar la referencia semanal.")
        return out
    baseline=ScientificPlanBaseline.objects.filter(user=user,week_start=week,superseded_at=None).first()
    out["calendar_dates"]=sorted({r["date"].isoformat() for r in existing})
    if baseline:
        from .adaptive_coach import archived_notice, can_replan
        if not can_replan(baseline,existing):
            out.update(status="baseline_conflict",sessions=[],draft_minutes=0,
                       notice=archived_notice(baseline,existing))
            return out
        out["replanning"]=True
    payload={"uid":user.pk,"date":today.isoformat(),"week":week.isoformat(),
             "prior":baseline.pk if baseline else None,"interruption_revision":live["revision"],
             "review_digest":_digest(review),"draft_digest":_digest(rows)}
    out.update(can_accept=True,plan_creation_enabled=True,acceptance_offer=signing.dumps(payload,salt=SALT),
               notice="Borrador de pasos libres. Puedes aceptarlo explícitamente para añadirlo al calendario y conservar su referencia semanal; no se guarda automáticamente.",
               expires_in_seconds=900)
    if structured:out["notice"]="Revisa los objetivos FIT. Los intervalos solo se pueden cambiar por recuperación o cancelar en la adaptación diaria."
    if baseline:
        out["notice"]="La semana está vacía. Al aceptar se guardará el nuevo plan y la referencia anterior quedará en el historial."
    return out


def _receipt(row,already=False):
    ids=row.content.get("accepted_workout_ids",[])
    dates=sorted(d.isoformat() for d in Workout.objects.filter(user_id=row.user_id,pk__in=ids,
        date__range=(row.week_start,row.week_start+timedelta(days=6))).values_list("date",flat=True))
    return {"calendar_dates":dates,"mode":"accepted_scientific_plan","status":"already_accepted" if already else "accepted",
            "week_start":row.week_start.isoformat(),"created":0 if already else len(ids),
            "accepted_sessions":len(ids),"remaining_sessions":len(dates),
            "automatic_save":False,"prescription_enabled":False,
            "notice":"Referencia y sesiones guardadas en Calendario." if not already else "La aceptación ya se registró; no se recrearán sesiones borradas."}


def accept_scientific_draft(user,today,body):
    from .adaptive_coach import _baseline_contents,_archive_digest,preview_adaptation
    from .local_coach import preview_draft
    if set(body)!={"action","offer","review","confirm"} or body["confirm"] is not True:
        raise InputError("Se necesita confirmación explícita")
    token=body["offer"];review=body["review"]
    if not isinstance(token,str) or len(token)>2048 or not isinstance(review,dict) or review.get("action") not in ("preview_draft","preview_adaptation"):
        raise InputError("Oferta inválida")
    try:signed=signing.loads(token,salt=SALT,max_age=900)
    except signing.BadSignature:raise StaleDraftReview("Oferta caducada o inválida") from None
    week=_week(today)
    if not isinstance(signed,dict) or signed.get("uid")!=user.pk or signed.get("date")!=today.isoformat() or signed.get("week")!=week.isoformat():
        raise StaleDraftReview("Oferta de otra cuenta, fecha o semana")
    if not constant_time_compare(signed.get("review_digest",""),_digest(review)):
        raise StaleDraftReview("Revisión modificada")
    acceptance_digest=_digest(signed)
    try:
        with transaction.atomic():
            # Same account lock used by normal calendar API writes and manual
            # plan import. Unique weekly baseline also prevents duplicate commits.
            get_user_model().objects.select_for_update().get(pk=user.pk)
            existing_baseline=ScientificPlanBaseline.objects.filter(superseded_at__isnull=True,user=user,week_start=week).first()
            if existing_baseline:
                if existing_baseline.content.get("accepted_offer_digest")==acceptance_digest and constant_time_compare(
                    existing_baseline.content_digest,_archive_digest(user.pk,week,existing_baseline.captured_on,existing_baseline.content)):
                    return _receipt(existing_baseline,already=True)
            from .interruption import state as interruption_state
            if signed.get("interruption_revision")!=interruption_state(user,today)["revision"]:
                raise StaleDraftReview("Ha cambiado la pausa o la vuelta al entrenamiento")
            if signed.get("prior")!=(existing_baseline.pk if existing_baseline else None):
                raise StaleDraftReview("Ha cambiado la referencia de la semana")
            if timezone.localdate()!=today:raise StaleDraftReview("Ha cambiado la fecha")
            # Verify the original review ticket against current server state and
            # recompute the native engine, not a plan sent by the application.
            result=(preview_draft if review["action"]=="preview_draft" else preview_adaptation)(user,today,review)
            if result["status"]!="draft_for_human_review" or not result.get("can_accept"):
                raise StaleDraftReview("Ya no se cumplen los requisitos")
            rows=_validated_rows(result["sessions"],week,"structure" in review)
            if not constant_time_compare(signed.get("draft_digest",""),_digest(rows)):
                raise StaleDraftReview("Borrador modificado")
            dates=[date.fromisoformat(r["date"]) for r in rows]
            if Workout.objects.filter(user=user,date__in=dates).exists():raise StaleDraftReview("Conflicto en el calendario")
            created=[]
            for row in rows:
                values={**row,"date":date.fromisoformat(row["date"])}
                created.append(Workout.objects.create(user=user,**values).pk)
            # Archive the whole calendar (existing + new) as prospectively
            # accepted. Only the baseline is written besides the new workouts.
            snapshot,planning,context,_,existing=planning_inputs(user,today)
            # Recheck the original snapshot after inserting, excluding only our
            # own new rows. Changes detected during the transaction roll back.
            from .local_coach import _review_fingerprint
            from .adaptive_coach import ADAPT_SALT
            salt="cycling-draft-review-v1" if review["action"]=="preview_draft" else ADAPT_SALT
            try:original=signing.loads(review["ticket"],salt=salt,max_age=900)
            except signing.BadSignature:raise StaleDraftReview("Revisión caducada durante el guardado") from None
            before=[r for r in existing if r["id"] not in created]
            check_planning={**planning,"existing_sessions":[{"date":r["date"].isoformat(),"minutes":r["minutes"]} for r in before]}
            if not constant_time_compare(original.get("fingerprint",""),_review_fingerprint(snapshot,check_planning,context,before)):
                raise StaleDraftReview("Datos modificados durante el guardado")
            content=_baseline_contents(planning,existing)
            content.update(accepted_offer_digest=acceptance_digest,accepted_workout_ids=created,source="scientific_draft")
            from .daily_adaptation import archive_daily_plan
            daily_plan=archive_daily_plan(user,week,existing,created,acceptance_digest)
            if daily_plan is not None:content["daily_plan"]=daily_plan
            if existing_baseline:
                if before or ScientificPlanBaseline.objects.filter(pk=existing_baseline.pk,user=user,
                        superseded_at=None).update(superseded_at=timezone.now())!=1:
                    raise StaleDraftReview("Ha cambiado el calendario")
            baseline=ScientificPlanBaseline.objects.create(user=user,week_start=week,captured_on=today,content=content,
                       content_digest=_archive_digest(user.pk,week,today,content))
            return _receipt(baseline)
    except (IntegrityError,OperationalError):
        # SQLite can reject a concurrent write with a busy database; the entire
        # transaction rolls back and the client may safely retry.
        raise StaleDraftReview("Conflicto al guardar; revisa o repite") from None
