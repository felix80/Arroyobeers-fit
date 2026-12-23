"""Synthetic local HTTP load test using one Gunicorn worker over a private Unix socket."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import http.client
import json
import math
from pathlib import Path
import platform
import resource
import socket
import subprocess
import sys
import threading
import time

from django.contrib.auth import get_user_model
from django.db import connection
from django.utils import timezone
from rest_framework.authtoken.models import Token
from .models import Activity, Profile, Workout, FTPRecord, HRThresholdRecord

USERS=20
ACTIVITIES=400

class UnixHTTP(http.client.HTTPConnection):
    def __init__(self,path):
        super().__init__("testserver",timeout=60)
        self.path=str(path)

    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def get(path,endpoint,token=None):
    client=UnixHTTP(path)
    headers={"Host":"testserver"}
    if token:headers["Authorization"]="Token "+token
    begin=time.perf_counter()
    try:
        client.request("GET",endpoint,headers=headers)
        response=client.getresponse()
        data=response.read()
        elapsed=time.perf_counter()-begin
        return response.status,json.loads(data),elapsed,len(data)
    finally:
        client.close()


def seed():
    User=get_user_model()
    if User.objects.exists() or Activity.objects.exists() or Workout.objects.exists():
        raise ValueError("trial must begin empty")
    today=timezone.localdate()
    users=[]
    for i in range(USERS):
        name=f"synthetic-rider-{i:02d}"
        user=User.objects.create(username=name,password="!")
        Profile.objects.create(user=user,ftp=230,weekly_hours=7)
        FTPRecord.objects.create(user=user,date=today-timedelta(days=365),watts=230)
        HRThresholdRecord.objects.create(user=user,date=today-timedelta(days=365),vt1_bpm=135,vt2_bpm=165)
        power={"samples":3600,"histogram":{str(w):120 for w in range(130,190,2)},"best":{"5":250,"60":200}}
        hr={"samples":3600,"histogram":{str(b):120 for b in range(115,145)}}
        rows=Activity.objects.bulk_create([
            Activity(user=user,title=f"{name}: activity {j}",date=today-timedelta(days=1+j%364),
                     minutes=60,duration_seconds=3600,distance_km=25,elevation_m=200,
                     normalized_power=175,avg_power=155,avg_hr=130,power_summary=power,
                     heart_rate_summary=hr,source="manual") for j in range(ACTIVITIES)],batch_size=100)
        Workout.objects.bulk_create([
            Workout(user=user,title=f"{name}: workout {j}",date=rows[j].date,minutes=60,
                    completed=True,linked_activity=rows[j]) for j in range(24)])
        users.append((name,Token.objects.create(user=user).key))
    return today,users


def rss_sample(pid):
    try:
        children=Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
        rss=[]
        for value in [str(pid),*children]:
            line=next(l for l in Path(f"/proc/{value}/status").read_text().splitlines() if l.startswith("VmRSS:"))
            rss.append(int(line.split()[1]))
        return sum(rss)
    except (OSError,ValueError,StopIteration,IndexError):
        return None


def burst(sock,endpoint,users,check):
    barrier=threading.Barrier(len(users))
    def request(pair):
        name,token=pair
        barrier.wait(timeout=15)
        status,data,elapsed,size=get(sock,endpoint,token)
        if status!=200 or not check(name,data):
            raise ValueError("response or owner check failed")
        return elapsed,size
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=len(users)) as pool:
        values=list(pool.map(request,users))
    elapsed=time.perf_counter()-start
    times=sorted(v[0] for v in values)
    return {"requests":len(values),"successful":len(values),
            "seconds_wall":round(elapsed,3),"p50_ms":round(times[math.ceil(.5*len(times))-1]*1000,1),
            "p95_ms":round(times[math.ceil(.95*len(times))-1]*1000,1),
            "maximum_ms":round(max(times)*1000,1),"maximum_response_bytes":max(v[1] for v in values)}


def run_trial(root):
    today,users=seed()
    connection.close()
    sock=root/"api.sock"
    # No TCP socket, no production service, no provider calls.
    proc=subprocess.Popen([sys.executable,"-m","gunicorn","config.wsgi:application",
                           "--bind",f"unix:{sock}","--workers","1","--worker-class","sync",
                           "--timeout","60","--graceful-timeout","10","--umask","0077",
                           "--access-logfile",str(root/"access.log"),"--error-logfile",str(root/"error.log"),
                           "--log-level","warning"],
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    rss=[]
    results={}
    try:
        started=False
        for _ in range(60):
            if proc.poll() is not None:raise ValueError("test server stopped")
            try:
                status,body,_,_=get(sock,"/api/health/")
                if status==200 and body=={"status":"ok"}:
                    started=True
                    break
            except (OSError,http.client.HTTPException,ValueError):
                time.sleep(.25)
        if not started:raise ValueError("test server not ready")
        # No authorization token must never retrieve a private dashboard.
        if get(sock,"/api/dashboard/")[0] not in (401,403):raise ValueError("missing auth guard")
        def own(name,rows):
            return all(row["title"].startswith(name+":") for row in rows)
        checks=[
            ("dashboard","/api/dashboard/",lambda n,d:d["username"]==n),
            ("activity_page","/api/activities/?offset=0",lambda n,d:len(d["activities"])==50 and d["next_offset"]==50 and own(n,d["activities"])),
            ("calendar",f"/api/calendar/?start={today-timedelta(days=27)}&end={today}",lambda n,d:len(d["workouts"])==24 and own(n,d["workouts"]) and own(n,d["activities"])),
            ("performance_365","/api/performance/?days=365",lambda n,d:len(d["activities"])==ACTIVITIES and own(n,d["activities"])),
        ]
        for label,endpoint,check in checks:
            results[label]=burst(sock,endpoint,users,check)
            value=rss_sample(proc.pid)
            if value is not None:rss.append(value)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    return {"synthetic_only":True,"architecture":platform.machine(),"users":USERS,
            "activities_per_user":ACTIVITIES,"activities_total":USERS*ACTIVITIES,
            "concurrent_clients_per_burst":USERS,"gunicorn_workers":1,
            "transport":"private_unix_socket","no_auth_guard_verified":True,
            "owner_isolation_checked_per_response":True,"results":results,
            "max_sampled_server_rss_kib":max(rss) if rss else None,
            "runner_peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "sqlite_bytes":(root/"trial.sqlite3").stat().st_size,
            "production_database_modified":False,"real_garmin_calls":0,
            "recovery_or_learning_enabled":False,
            "scope":"summary rows only; no encrypted FIT series, TLS, WAN, or real provider latency"}
