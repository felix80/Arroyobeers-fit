# Fase 41 — Desafíos Arroyobeers
Android v0.25.0+26; migración 0017_club_challenges.

Club → Desafíos del club. Los socios pueden publicar hasta cinco desafíos
propios activos/futuros, con nombre, descripción, fechas inclusivas (hasta
90 días) y objetivo. La inscripción es voluntaria, también para el creador.
Cinco tipos: kilómetros, desnivel, minutos acumulados, pedaladas por tiempo
y potencia por tiempo. Los acumulados suman solamente registros elegibles
vinculados; los intervalos comparan el mejor valor de las actividades
vinculadas (no suman picos). Todos los tipos incluyen rodillo y exterior.
No se infiere que rutas, disciplinas, equipos o condiciones sean equivalentes.
Las clasificaciones son descriptivas; empate por valor mostrado, sin registro
figura como ausente, no cero. No modifica planificación ni recomienda máximos.

Los dos tipos por tiempo permiten un intervalo entero de 5–3600 s. Se
reconcilia temporalmente el FIT privado cifrado del titular; solo ventanas
activas interiores calificadas sin huecos ni cruce de pausa/fecha. Para
potencia se calcula la mejor media absoluta en W; para pedaladas se integra
cadencia (rpm / 60) sobre ese intervalo, estimación de revoluciones de biela,
no recuento exacto de golpes de pedal. Cero observado válido, ausencia corta
ventana. No se imputan muestras. No hay homologación de sensores ni test
máximo ni W/kg. Cada cálculo lee un archivo existente, limitado a 16 MiB
descomprimidos y frecuencia de 12/min por usuario. El valor se previsualiza
en privado, se recalcula al compartir y se guarda con el digest de la fuente;
si el archivo desaparece o cambia, el resultado deja de contar. No descarga
FIT nuevos ni activa permisos. Se requiere archivado de series autorizado
y operativo para nuevos socios; la fase 38D conserva el despliegue pendiente.

El participante acepta compartir el apodo o alias del desafío, número de
registros y métrica agregada. Solo otros participantes ven la clasificación;
los no inscritos ven nombre, fechas, objetivo y número de socios. No se exponen
credenciales, fotos, login, título de actividades ajenas, coordenadas, series
ni recuperación. El titular ve sus propios registros y puede retirarlos en
cualquier momento; abandonar elimina vínculos, no el historial. Inscripción
hasta el fin del reto; publicación hasta siete días después. Cancelación
por creador retira todos los resultados. No se modifican datos fisiológicos.
Los retos no son pruebas antidopaje ni clasificaciones deportivas oficiales.

Manual Android actualizado. Corrección adicional: suprimir import Dart
redundante que impidió flutter analyze de fase 40.
La Raspberry no se modifica hasta fase 42. Pendientes: verificación Android,
instalación de Pillow y migraciones 0016/0017, prueba real del archivo y Garmin
multiusuario; mantener pendientes de validación científica histórica/prospectiva.
