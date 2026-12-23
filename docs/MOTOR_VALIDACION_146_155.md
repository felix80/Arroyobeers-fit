# Validación científica y técnica (0.40.0)

**Estado:** controles reproducibles de ingeniería, no validación fisiológica
ni eficacia demostrada en ciclistas. Las fases 146–155 se abordan con una
separación expresa entre evidencia matemática, evidencia sintética, calidad
real y evaluación prospectiva. Ningún resultado autoriza entrenamiento automático.

## Matriz de evidencia y criterios

| Fase | Entrega | Criterio y límite |
|---|---|---|
| 146 | Trazabilidad de métodos | Fuente, fórmula, unidad, supuestos, población/limitaciones; las convenciones del software no son umbrales universales. |
| 147 | Referencias numéricas independientes | Trabajo, NP, IF, TSS, zonas, Edwards, sRPE, curva, CP y W′, durabilidad y CTL/ATL/TSB. Cálculo por suma directa y recurrencia discreta cerrada, tolerancia compatible con cuatro decimales. |
| 148 | Tiempo y disponibilidad | Origen cronológico y comparación con futuros modificados; disponibilidad posterior, carga desconocida y contexto distinto excluidos. |
| 149 | Simulación | Dos perfiles ficticios, ocho escenarios deterministas cada uno: señal, ruido, constante, corta, huecos, retraso, cambio de sensor, cambio de régimen. |
| 150 | Comparadores | MAE de persistencia, mediana reciente y mediana histórica en exactamente los mismos orígenes, cobertura y p90 de errores. No se agrupan MAE de unidades distintas. |
| 151 | Piloto individual | Procedimiento preregistrado existente de 90 días más 14 de seguimiento. Consentimiento independiente y captura anterior al resultado. |
| 152 | Piloto club | Protocolo voluntario, resultados de cada participante separados, sin entrenamiento impuesto por el estudio. |
| 153 | Error y abstención | Guardia retrospectiva adicional sobre los últimos 28 días, casos desconocidos y control explícito de incertidumbre. |
| 154 | Seguridad | No aprendizaje operativo, no decisión automática, propietario/consentimiento, ausencia de imputación, límites de progresión. |
| 155 | Revisión externa | Lista de evidencias que deberá revisar un profesional independiente; no se declara realizada. |

### Métodos y referencias

- TrainingPeaks, documentación técnica de [NP](https://help.trainingpeaks.com/hc/en-us/articles/204071804-Normalized-Power),
  [IF](https://help.trainingpeaks.com/hc/en-us/articles/204071814-Intensity-Factor-IF)
  y [TSS](https://www.trainingpeaks.com/learn/articles/estimating-training-stress-score-tss/).
  NP: raíz cuarta de la media de potencias cuartas de medias móviles de 30 s;
  IF = NP/FTP; TSS = 100 × horas × IF². Se requieren ventanas completas;
  el mínimo de 600 s y la distinción de alcance son decisiones conservadoras
  del software. No equivalen a certificar el algoritmo de otro fabricante.
- Foster et al. (2001), [A new approach to monitoring exercise training](https://pubmed.ncbi.nlm.nih.gov/11708692/).
  sRPE = duración real en minutos por esfuerzo declarado, no una medida
  intercambiable de potencia o pulso. Edwards: suma de minutos por cinco
  pesos de banda relativos a FCmáx, sin convertir a TSS o sumar con sRPE.
- Jones et al. (2010), [Critical power: implications for determination of VO2max and exercise tolerance](https://pubmed.ncbi.nlm.nih.gov/20195180/).
  W = CP × t + W′; los ensayos deben ser independientes, comparables y
  revisados. La prueba sintética no recomienda ensayos máximos ni estima FTP.
- Hyndman y Athanasopoulos, [Forecasting: Principles and Practice, validación temporal](https://otexts.com/fpp3/toolbox.html).
  Se reentrena solo con observaciones disponibles en cada origen. La suma
  de errores en unidades distintas carece de interpretación. La regla de
  mejora relativa del 5 %, cobertura del 70 % y mínimos de muestra son
  criterios operativos exploratorios y no evidencia clínica.

### Hallazgo y corrección

Una media histórica favorable puede ocultar un cambio reciente de régimen.
En la simulación original ambos escenarios de cambio emitían estimación.
El estimador retrospectivo cambia de versión 0.19.0 a 0.19.1 y conserva la
validación global, pero exige adicionalmente que en los últimos 28 días
cerrados haya al menos 8 orígenes puntuados, 70 % de cobertura de orígenes
candidatos y mejora de al menos 5 % frente a las tres referencias. La
estimación se omite si esta guardia no pasa. Las métricas se muestran en
`recent_28_days`. Ambos escenarios de cambio quedan bloqueados en la
simulación; no se garantiza detectar un cambio futuro o silencioso.

El protocolo prospectivo 0.27.0, con predicciones congeladas versión 0.25.0,
mantiene su contrato para no mezclar versiones ni invalidar pilotos ya
registrados. Dispone de vigilancia descriptiva del aumento de error con
resultados reales y sus propios controles temporales. Antes de promover un
nuevo modelo prospectivo se deberá versionar el protocolo y mantener
legibles por separado las evaluaciones previas. Ninguno modifica el plan.

## Ejecución reproducible

Desde backend:

```bash
python -m cycling_validation.controls
python manage.py test training.test_scientific_validation
```

En el entorno privado de producción:

```bash
.venv/bin/python manage.py audit_scientific_validation --username NOMBRE --consent-own-account
```

El comando privado solo consulta recuentos de la cuenta y días cerrados,
con exclusión de demo. No abre el archivo de aprendizaje (por tanto no
comprueba consentimiento activo, ancla ni integridad cifrada), no modifica
registros, no contacta Garmin ni ajusta datos reales. Los recuentos de
caché y archivos no acreditan días completos, calibración o atribución.
Las métricas desglosadas de error son exclusivamente ficticias en la
ejecución independiente.

## Piloto real antes de declarar eficacia

1. Voluntario, separado del acceso al entrenador y de la autorización
   Garmin. Revisar dispositivos, contexto, protocolo y disponibilidad
   temporal; usar alias estables, separados por cambio de equipo.
2. Capturar jornada cerrada (incluido descanso confirmado, no inferido)
   y resultado comparable con la fecha real de adquisición. No rellenar
   datos antiguos ni inferir descanso de ausencia de una actividad.
3. Elegir y registrar antes de puntuar el grupo carga/resultado (ver
   MOTOR_APRENDIZAJE_119_130.md), horizonte, versión y comparadores. El
   estudio solo observa resultados, no propone tratamientos ni impone
   esfuerzos. Un profesional podrá revisar protocolos de campo.
4. Capturar y congelar predicciones a tiempo sin observar el resultado.
   Registrar abstenciones y causas de datos incompletos; puntuar una
   sola vez al conocerse el resultado. No escoger retrospectivamente
   las fechas o participantes favorables.
5. Con el protocolo existente: mínimo 50 días emparejados y al menos
   70 % de los 90 días (63), mejora del 5 % en MAE frente a cada
   comparador, intervalo exploratorio de diferencias por bloques de
   siete días favorable, al menos 30 intervalos puntuados y cobertura
   empírica de al menos 80 %. El 90 % nominal no es una garantía.
   Revisar errores, sesgo, cobertura, abstenciones y deriva con
   denominadores explícitos. Cambiar versión exige nueva evaluación.
6. Si se invita a los aproximadamente 20 socios, no mezclar su
   historial, credenciales, salud, carga ni error de distintas unidades.
   Cada uno decide si participa o se retira, incluso sin afectar su
   membresía. Usar resúmenes individuales privados. Una eventual
   publicación agregada requerirá autorización específica y revisión
   de riesgo de identificación en un club pequeño. No se generan
   rankings de recuperación/aptitud ni pruebas obligatorias.
7. Si no supera referencias, hay deterioro o falta cobertura, conservar
   el modo supervisado. Incluso un piloto favorable solo permite
   valorar investigación adicional; no demuestra que la IA mejore el
   rendimiento ni que una intervención sea causalmente eficaz.

## Revisión externa y pendientes

Un entrenador cualificado y un revisor de metodología independientes
deben auditar los supuestos, referencia/calibración por sensor, coherencia
de disponibilidad, casos desfavorables, calidad de seguimiento, carga,
recuperación, generalización y seguridad. Registrar versión exacta,
conflictos de interés, observaciones, respuesta y verificación de
correcciones. No se presenta la validación externa como realizada.
Pendientes: pilotos reales consentidos, pruebas físicas Garmin, revisión
de contexto y medición, versión prospectiva sucesora y comparación
prospectiva frente a controles. No se modifican consentimientos.

## Reproducción en Raspberry Pi — 23-12-2026

El titular comunicó una ejecución correcta del comando de auditoría con el
commit instalado 91ec87b2 (versión de aplicación 0.50.0). La suite sintética v1
completó 236 controles: 59 matemáticos de actividad, 156 longitudinales,
10 temporales y de consentimiento, 6 de planificación y 5 prospectivos.
Los 16 escenarios incluyen 4 estimaciones habilitadas (dos de señal y dos
de disponibilidad retrasada bajo el protocolo) y 12 abstenciones (ruido,
constante, serie corta, ausencias, cambios de contexto y de régimen).
Ambos escenarios de cambio de régimen permanecen bloqueados.
Tiempo total comunicado de la orden, incluida consulta de metadatos: 10,94 s;
no mide latencia HTTP, concurrencia ni capacidad del servidor para un club.
La auditoría declara que no ajustó un modelo real, no inició piloto, no exportó
valores privados, no modificó registros ni pidió datos de red; no certifica
validación fisiológica ni revisión externa. No se incluyen los recuentos
personales de disponibilidad en el repositorio público.
