# Preparación de competiciones (0.38.0)

## Alcance

131–133. Mis competiciones → tocar competición → Preparación. GPX UTF-8 de
hasta 2 MB, un track, hasta 25 000 puntos y 128 segmentos, sin DTD/entidades;
se limita además la distancia horizontal y el número de elementos XML.
No se conservan coordenadas lat/lon, nombres de vías, tiempos, extensiones ni
archivo original. Se guarda un perfil privado derivado, un hash del archivo,
distancia horizontal, altitud relativa al recorrido y secciones. El GPX no
sobrescribe distancia o desnivel declarados; pueden diferir. El perfil derivado
también es información personal y se puede retirar desde la app.

Las ventanas completas de 100 m no cruzan límites de segmentos. Los extremos
se interpolan únicamente cuando todas las alturas están presentes y la
separación de cada par de puntos no supera 200 m. Se contabilizan por separado
distancia clasificada y desconocida, tanto por pendiente como por secciones de
hasta 5 km. Los límites de 100/200 m, 70 % de cobertura y 25 % de ascenso son
criterios de ingeniería y revisión, no umbrales fisiológicos. La elevación
bruta no está corregida por ruido, modelo del terreno o altímetro; no se supone
el firme ni dificultad técnica a partir de ella. El gráfico no une huecos.

134–135. Escenario previo a la competición con distancia declarada o GPX,
velocidad media supuesta por el titular y minutos de parada. Opcionalmente el
GPX permite indicar velocidades supuestas en ascenso, llano y descenso,
usando la velocidad general para la parte sin pendiente clasificada. Nunca
se sugieren velocidades de descenso, potencia, pulso o tiempos objetivo.
La suma es aritmética, no simulación física ni predicción de rendimiento.
Solo se guarda antes de la fecha de competición. Un cambio de fecha, distancia,
desnivel, modalidad o GPX invalida su uso hasta revisarlo. Si se restaura
exactamente la misma configuración, coincide de nuevo con la referencia.
El borrador semanal muestra los minutos como pista no autocompletada; se
requiere revisión explícita y se mantienen los controles de calendario y carga.

136–137. Inventario voluntario de unidades de alimento, bidones al inicio y
paradas de reposición; los campos vacíos significan desconocido, no cero.
No se calculan calorías, dosis de carbohidratos, agua o electrolitos, ni se
optimiza nutrición. Se muestran pistas descriptivas de preparación según el
recorrido cuando la cobertura permite revisar pendientes; no se cambian
sesiones ni se estima capacidad técnica/potencia requerida.

138. Después de una fecha cerrada, se muestran actividades propias de esa
fecha. El titular selecciona y confirma si corresponde a la prueba.
Se compara el temporizador registrado con la hipótesis de tiempo en movimiento
(si existe) y la distancia; no se presupone tiempo oficial, recorrido idéntico
o esfuerzo equivalente. No se guarda resultado ni se actualiza aprendizaje.

## Validación pendiente

No se ha validado la predicción de tiempos: faltan GPX reales, superficie,
meteorología, calibración, masa total, datos de recorrido comparable, esfuerzo
y tiempo oficial. No se ha implementado modelo físico ni prueba de nutrición.
No se emplea este bloque como autorización fisiológica, incremento de carga
o recomendación individual de ritmo/nutrición.

## Auditoría en Raspberry

```bash
.venv/bin/python manage.py audit_competition_preparation --username NOMBRE --consent-own-account
```

Solo agregados por titular y un GPX sintético local; sin exportar coordenadas,
actividades, valores de salud/sensor ni modificar entrenamientos.
