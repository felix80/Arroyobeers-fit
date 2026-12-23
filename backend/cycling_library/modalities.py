"""Declared modality and venue policies, not inferred fitness or physiological zones."""
from cycling_engine import InputError

COMPETITION_CHOICES=(
    ("mtb","MTB (sin especificar)"),
    ("mtb_xco","MTB · XCO"),
    ("mtb_marathon","MTB · XCM"),
    ("road","Carretera"),
    ("gran_fondo","Gran fondo"),
    ("gravel","Gravel"),
    ("indoor","Ciclismo indoor"),
    ("other","Otra"),
)
LABELS=dict(COMPETITION_CHOICES)
VENUES={"indoor":"Rodillo","outdoor":"Exterior"}
NATIVE={"mtb":"mtb_other","gran_fondo":"road",**{k:k for k in LABELS if k not in ("mtb","gran_fondo")}}

def native_discipline(value):
    if not isinstance(value,str) or value not in NATIVE:
        raise InputError("Disciplina de competición inválida")
    return NATIVE[value]

def declared_focus(profile,event):
    if event:
        native_discipline(event["discipline"])
        return event["discipline"],"competition"
    value=(profile or {}).get("preferred_discipline")
    if value in (None,""):return None,"unknown"
    native_discipline(value)
    return value,"profile"

def venue_map(profile):
    p=profile or {}
    raw=p.get("training_venues")
    if raw is None:return {}
    if not isinstance(raw,dict) or any(
        not isinstance(k,str) or k not in tuple(str(i) for i in range(7)) or
        not isinstance(v,str) or v not in VENUES for k,v in raw.items()):
        raise InputError("Entorno semanal no válido")
    if "indoor" in raw.values() and p.get("has_trainer") is not True:
        raise InputError("Confirma el rodillo antes de asignarlo")
    rest=p.get("rest_days",[])
    if not isinstance(rest,list):raise InputError("Días de descanso no válidos")
    if any(str(d) in raw for d in rest):
        raise InputError("No asignar entorno en días de descanso")
    return dict(raw)

def venue(profile,day):
    return venue_map(profile).get(str(day.weekday()),"unknown")

def course_focus(event):
    disc=event["discipline"]
    km,ascent=event.get("distance_km") or 0,event.get("elevation_m") or 0
    climb=bool(km and ascent/km>=15)
    if disc=="mtb_xco":
        return "XCO · cambios de ritmo y técnica", "En un circuito conocido practica trazadas, frenada y tracción a velocidad controlada; los cambios de ritmo exigentes se reservan al tramo específico revisado."
    if disc=="mtb_marathon":
        return "XCM · fondo y desnivel", "En una ruta conocida practica continuidad, pedaleo regular en subida y tracción; evita perseguir la velocidad en los tramos técnicos."
    if disc=="gran_fondo":
        return "Gran fondo · resistencia prolongada", "Ensaya material, posición cómoda, ritmo regular en puertos y estrategia individual de alimentación e hidratación."
    if disc in ("mtb","mtb_other"):
        return ("MTB en subida","Practica la tracción en subidas conocidas, sin forzar el desarrollo.") if climb else ("Técnica MTB","Practica trazadas y cambios de marcha en un tramo conocido.")
    if disc=="indoor":
        return "Rodillo · continuidad", "Mantén ventilación, hidratación accesible y una posición cómoda en un montaje estable."
    if climb:return "Subidas regulares","Mantén el esfuerzo estable al cambiar de pendiente."
    if km>=100:return "Fondo en carretera","Ensaya la posición y la alimentación de la marcha."
    return "Ritmo estable","Evita acelerones al cambiar de terreno."

def preferred_families(discipline,focus):
    if focus!="specificity_review":return ("tempo","sweet_spot")
    return {
        "mtb_xco":("vo2","anaerobic","tempo"),
        "mtb_marathon":("sweet_spot","tempo","threshold"),
        "gran_fondo":("tempo","sweet_spot","threshold"),
        "road":("threshold","sweet_spot","tempo"),
        "indoor":("threshold","tempo","sweet_spot"),
        "mtb":("vo2","sweet_spot","tempo"),
        "mtb_other":("vo2","sweet_spot","tempo"),
    }.get(discipline,("threshold","sweet_spot","tempo"))

def fragmented_intervals(discipline,focus,specific,setting,kind):
    # The catalog preserves its dose caps in either design.
    if discipline in ("mtb_xco","mtb","mtb_other"):return True
    if specific and discipline in ("mtb_marathon","gran_fondo","road"):return False
    if setting=="indoor" and kind=="vo2":return True
    return focus=="aerobic_foundation_review"

def context_cues(disc,setting,mode,recovery,kind,main_day):
    """Textual execution guidance, never infers an individual physiological threshold."""
    notes=[]
    if setting=="indoor":
        notes.append("Rodillo declarado para este día: comprueba ventilación, acceso a agua y montaje estable. No traslades referencias entre sensores sin revisar.")
        if main_day and disc in ("mtb_xco","mtb_marathon","mtb","mtb_other"):
            notes.append("Esta sesión no sustituye la práctica técnica MTB en exterior.")
    elif setting=="outdoor":
        notes.append("Exterior declarado para este día: prioriza seguridad y recorrido conocido; adapta el esfuerzo al terreno.")
    else:
        notes.append("Entorno sin indicar: elige rodillo o exterior según disponibilidad y condiciones.")
    if mode=="hr":
        notes.append("Pulso: el límite es un techo, no un objetivo que perseguir. Calienta progresivamente y modera el esfuerzo si sube el pulso; no se usa el pulso para regular aceleraciones breves.")
    elif mode=="open":
        if recovery:notes.append("Sensaciones: esfuerzo muy fácil, conversación cómoda; no hay objetivo numérico de pulso o potencia.")
        elif kind=="sprint":notes.append("Aceleraciones controladas no máximas, interrumpe si pierdes control o técnica.")
        else:notes.append("Sensaciones: esfuerzo cómodo y sostenible, capaz de hablar en frases completas; reduce el ritmo si deja de serlo.")
    else:
        notes.append("Potencia: confirma la referencia con el dispositivo que usarás; no se presupone equivalencia entre potenciómetros.")
    return " ".join(notes)
