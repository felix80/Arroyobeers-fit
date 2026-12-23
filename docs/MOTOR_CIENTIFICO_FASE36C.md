# Fase 36C — cociente potencia/pulso en una ventana revisada

Comando privado de solo lectura `review_archived_field_window`: requiere
fecha cerrada, desplazamiento exacto del candidato 36B, alias de potencia
y pulso, consentimiento del titular y revisión explícita del montaje,
calentamiento y condiciones. Solo rodillo en esta fase. Revalida el
candidato, unicidad de actividad del día, sobres archivados no superpuestos
y 1200 muestras consecutivas emparejadas. Cualquier falta invalida la
ventana; no hay interpolación, reparación ni sustitución por cero. Un cero
de potencia registrado no demuestra que la transmisión fuese correcta.
Los fallos de batería/conexión no se pueden clasificar retrospectivamente
a partir de muestras ausentes.

Comparte exclusivamente la aritmética de `cycling_physiology.profile`
con el cálculo nativo; no llama a la ruta de evaluación fisiológica ni
cambia su requisito de calendario completo. Calcula 100*(1-(P2/HR2)/(P1/HR1))
en dos mitades de 600 segundos. El resultado solo describe la ventana
revisada, no atribuye cada muestra a un dispositivo, ni acredita prueba
submáxima, estado de forma o adaptación. No establece un umbral universal.
Valores agregados ocultos salvo `--include-aggregate-values`; nunca exporta
series ni identificadores originales. Sin persistencia, red, migraciones,
aprendizaje o prescripción. La revisión de tres sesiones por el titular
permite empezar por una sola ventana; no presupone calendario completo.
La actividad no archivada queda fuera, según decisión del titular.
