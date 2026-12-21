"""Synthetic ARM-ready benchmark; all provider operations mocked."""
import platform
import resource
import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from . import garmin_individual as jobs
from .garmin_personal import PersonalAPI
from .models import Activity
from .test_fit_import import sample_fit


def run_trial(root):
    User=get_user_model()
    if User.objects.exists() or Activity.objects.exists():
        raise ValueError("trial must begin empty")
    n=20
    per=40
    fixtures={str(i):sample_fit(seconds=3600+i,records=[160+i%20]*120,hr_records=[125+i%15]*120)
              for i in range(1,per+1)}
    users=[User.objects.create_user(username=f"synthetic-club-{i}") for i in range(n)]
    keys={u.pk:f"synthetic-club-key-{i:032d}" for i,u in enumerate(users)}
    owners={key:u.pk for u,key in ((u,keys[u.pk]) for u in users)}
    calls={"auth":0,"search":0,"download":0}
    def authenticate(client):
        assert client.key in owners
        calls["auth"]+=1
    def search(client,start,end,offset,limit):
        assert client.key in owners
        calls["search"]+=1
        return [{"activityId":i,"activityName":f"Synthetic {owners[client.key]}-{i}"}
                for i in range(offset+1,min(offset+limit,per)+1)]
    def download(client,identity):
        assert client.key in owners
        calls["download"]+=1
        return fixtures[str(identity)]

    with patch.object(PersonalAPI,"authenticate",authenticate),patch.object(PersonalAPI,"search",search),patch.object(PersonalAPI,"download",download),patch.object(PersonalAPI,"_fetch",side_effect=AssertionError("network prohibited")) as network:
        begin=time.perf_counter()
        for u in users:
            jobs.enqueue(u,"connect",candidate=keys[u.pk],own_account_confirmed=True)
        assert jobs.run_pending(20)=={"completed":20}
        connect_seconds=time.perf_counter()-begin
        begin=time.perf_counter()
        for u in users:jobs.enqueue(u,"sync")
        first=jobs.run_pending(20)
        assert first=={"queued":20}
        first_seconds=time.perf_counter()-begin
        assert all(Activity.objects.filter(user=u).count()==25 for u in users)
        connection.close()
        begin=time.perf_counter()
        second=jobs.run_pending(20)
        second_seconds=time.perf_counter()-begin
        assert second=={"completed":20}
        assert all(Activity.objects.filter(user=u).count()==per for u in users)
        for u in users:
            assert all(a.title.startswith(f"Synthetic {u.pk}-") for a in Activity.objects.filter(user=u))
        downloaded=calls["download"]
        begin=time.perf_counter()
        for u in users:jobs.enqueue(u,"sync")
        assert jobs.run_pending(20)=={"completed":20}
        repeat_seconds=time.perf_counter()-begin
        assert calls["download"]==downloaded==n*per
        assert Activity.objects.count()==n*per
        assert network.call_count==0
        assert all(jobs.history_status(u)["counts"]["existing"]==per for u in users)
        storage_bytes=sum(p.stat().st_size for p in (root/"vault").iterdir() if p.is_file())
        for u in users:
            assert jobs.disconnect(u,explicit_confirmation=True)["live_credential_removed"]
        assert not list((root/"vault").glob("*.vault"))
        connection.close()
        return {"synthetic_only":True,"architecture":platform.machine(),"users":n,
                "activities_per_user":per,"activities_imported":Activity.objects.count(),
                "fit_downloads_simulated":downloaded,"fit_samples_per_activity":120,
                "first_round":first,"second_round":second,"fair_first_round":True,
                "resume_after_db_reopen":True,"duplicate_downloads_on_repeat":0,
                "owner_isolation_verified":True,"all_live_credentials_removed":True,
                "connect_seconds":round(connect_seconds,3),"first_round_seconds":round(first_seconds,3),
                "second_round_seconds":round(second_seconds,3),"repeat_seconds":round(repeat_seconds,3),
                "peak_process_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "sqlite_bytes":(root/"trial.sqlite3").stat().st_size,"vault_and_job_bytes_before_disconnect":storage_bytes,
                "real_garmin_calls":0,"production_database_modified":False,
                "recovery_or_learning_enabled":False}
