"""Session families and conservative template parameters (not physiological cutoffs)."""
from cycling_engine import InputError

VERSION = "1.0"
ALL_MODES = ("open","power","hr")
# The catalog is not a prescription. Interval ranges are product conventions,
# relative to an athlete-declared dated FTP, never measured metabolic zones.
CATALOG = {
    "deload": dict(label="Descarga",title="Recuperación suave",role="recovery",modes=ALL_MODES,min_minutes=20,
        purpose="Disminuir duración y esfuerzo.",limit="Máximo 45 min por sesión; no redistribuye minutos.",refs=["periodization"]),
    "easy": dict(label="Resistencia",title="Resistencia aeróbica suave",role="endurance",modes=ALL_MODES,min_minutes=20,
        purpose="Continuidad aeróbica cómoda.",limit="No presume zona fisiológica individual.",refs=["periodization"]),
    "tempo": dict(label="Tempo",title="Tempo",role="hard",modes=("power",),min_minutes=50,
        purpose="Bloques sostenidos por encima del rodaje suave.",limit="Referencia FTP fechada y una sesión exigente como máximo.",refs=["periodization"]),
    "sweet_spot": dict(label="Sweet spot",title="Sweet spot",role="hard",modes=("power",),min_minutes=50,
        purpose="Bloques sostenidos próximos, pero inferiores, al FTP declarado.",limit="Etiqueta de entrenamiento, no umbral metabólico validado.",refs=["periodization"]),
    "threshold": dict(label="Umbral",title="Umbral",role="hard",modes=("power",),min_minutes=50,
        purpose="Bloques próximos al FTP declarado.",limit="No equivale a LT2 o máximo estado estable medido.",refs=["ftp_test"]),
    "vo2": dict(label="VO₂max",title="VO₂max",role="hard",modes=("power",),min_minutes=50,
        purpose="Intervalos aeróbicos exigentes.",limit="No garantiza alcanzar VO₂max.",refs=["intervals"]),
    "anaerobic": dict(label="Intervalos cortos",title="Intervalos cortos sobre FTP",role="hard",modes=("power",),min_minutes=50,advanced=True,
        purpose="Esfuerzos breves por encima del FTP.",limit="Avanzados; no estima capacidad anaeróbica ni W′.",refs=["intervals"]),
    "sprint": dict(label="Aceleraciones",title="Aceleraciones controladas",role="hard",modes=("open",),min_minutes=50,advanced=True,
        purpose="Aceleraciones breves, no máximas, con recuperación amplia.",limit="Avanzados; no objetivo de vatios ni esfuerzo máximo; lugar seguro.",refs=["cadence"]),
    "cadence": dict(label="Técnica de cadencia",title="Técnica de cadencia",role="endurance",modes=ALL_MODES,min_minutes=30,
        purpose="Variaciones moderadas de cadencia a esfuerzo cómodo.",limit="Indicaciones en texto; no objetivo FIT de rpm.",refs=["cadence"]),
    "durability": dict(label="Fondo estable",title="Fondo estable",role="endurance",modes=ALL_MODES,min_minutes=90,
        purpose="Mantener un esfuerzo estable en una salida larga ya prevista.",limit="Sin añadir duración o fatiga artificial; no mide durabilidad.",refs=["durability"]),
    "simulation": dict(label="Simulación suave",title="Simulación suave de competición",role="endurance",modes=ALL_MODES,min_minutes=90,
        purpose="Ensayar recorrido, material y logística de una prueba próxima.",limit="No reproduce intensidad de carrera ni aumenta minutos.",refs=["periodization","durability"]),
    "evaluation": dict(label="Evaluación submáxima",title="Evaluación submáxima",role="endurance",modes=("power",),min_minutes=40,
        purpose="Veinte minutos estables dentro de una sesión de 40 min.",limit="No calcula FTP, CP, VT1, VT2 ni prueba máxima.",refs=["ftp_test","durability"]),
}
# seconds, FTP percent bounds, normal repeat count, fragmented count, rest seconds.
# FTP bands below are software defaults chosen conservatively, not research claims.
INTERVALS = {
    "tempo": (480,76,85,2,4,240),
    "sweet_spot": (360,88,92,2,4,240),
    "threshold": (300,95,100,2,4,240),
    "vo2": (120,105,110,2,4,240),
    "anaerobic": (30,115,120,4,4,150),
    "sprint": (8,None,None,4,4,180),
}
DRAFT_HARD=set(INTERVALS)
SPECIAL_EASY={"cadence","durability","simulation","evaluation"}

def library():
    return [{"id":k,**v,"modes":list(v["modes"]),"refs":list(v["refs"]),
             "requires_review":True,"physiologically_validated":False}
            for k,v in CATALOG.items()]

def eligible_modes(profile,references):
    """Equipment and experience only. Calendar, dose and recovery checked separately."""
    modes={"open":[]}
    modes.update({m:[] for m in ("power","hr") if m in references})
    dated_power="power" in references and references["power"].get("date") is not None
    for kind,spec in CATALOG.items():
        if spec.get("advanced") and profile.get("experience")!="advanced":continue
        if kind in DRAFT_HARD and profile.get("experience")=="beginner":continue
        if (kind in DRAFT_HARD and kind!="sprint" or kind=="evaluation") and not dated_power:continue
        for mode in spec["modes"]:
            if mode in modes:modes[mode].append(kind)
    return modes

def workout_kinds():
    return {v["title"]:v["role"] for v in CATALOG.values()}

def interval_range(kind,watts):
    _,lo,hi,*_=INTERVALS[kind]
    if lo is None:return "open",None,None
    if type(watts) is not int or not 40<=watts<=700:raise InputError("FTP no utilizable")
    return "power",round(watts*lo/100),round(watts*hi/100)

def interval_steps(item,kind,watts,*,fragmented=False,evidence=None):
    """Returns bounded FIT steps and planned dose; never evaluates real compliance."""
    if kind not in INTERVALS:raise InputError("Plantilla no disponible")
    seconds,_,_,normal,split,rest=INTERVALS[kind]
    target,low,high=interval_range(kind,watts)
    if fragmented and kind not in ("anaerobic","sprint"):
        seconds//=2;repeats=split
    else:repeats=normal
    full=bool(evidence and evidence["total_seconds"]>=repeats*seconds
              and evidence["longest_seconds"]>=seconds)
    if not full:repeats//=2
    if evidence:
        seconds=min(seconds,evidence["longest_seconds"])
        if seconds<=0:raise InputError("Dosis anterior no válida")
        repeats=min(repeats,evidence["total_seconds"]//seconds)
    if repeats<1:raise InputError("Dosis anterior insuficiente")
    if kind not in ("anaerobic","sprint") and repeats>2:rest=120
    warm,main,cool=item["steps"]
    remaining=item["minutes"]*60-warm["seconds"]-cool["seconds"]-repeats*(seconds+rest)
    if remaining<0:raise InputError("La plantilla no cabe en la sesión")
    steps=[warm]
    for _ in range(repeats):
        steps.extend([dict(main,seconds=seconds,intensity="interval",target=target,low=low,high=high),
                      dict(cool,seconds=rest,intensity="recovery")])
    if remaining:steps.append(dict(main,seconds=remaining))
    steps.append(cool)
    return steps,{"repeats":repeats,"work_seconds":seconds,"rest_seconds":rest,
        "interval_seconds":seconds*repeats,"prior_planned_dose_used":evidence is not None,
        "real_interval_compliance_verified":False}
