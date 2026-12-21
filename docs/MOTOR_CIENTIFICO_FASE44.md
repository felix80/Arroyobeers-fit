# Fase 44 · Revisión de planificación semanal · 0.26.2+29

## Qué cambia

En preparación y adaptación semanal, la app pide revisar recuperación y límite total para las fases de puesta a punto, competición y vuelta. Solo solicita la duración de las pruebas de la semana propuesta. Antes, el servidor enviaba siempre duraciones desconocidas y el cliente carecía de campos para resolver el bloqueo.

La API comprueba las pruebas de la cuenta y la semana exactas. Rechaza duraciones ausentes, ajenas o inválidas. Los datos se incorporan a la revisión firmada y se vuelven a comprobar al aceptar. No modifican permanentemente la ficha de competición. Los clientes anteriores conservan los bloqueos. El día anterior, el de carrera y el posterior quedan reservados. El límite semanal es un máximo, incluye entrenamientos existentes y carreras y puede dejar la semana sin margen. No se asignan horas a partir de kilómetros o desnivel.

## Alcance del entrenador

- El esquema de temporada usa fechas y prioridad. La plantilla semanal solo genera resistencia o recuperación suave. No modela el recorrido, el objetivo personal, el desnivel ni la especificidad de cada prueba. Las fases son orientativas.
- Los pasos son libres por diseño. La aplicación entrega una calibración vacía al motor y verifica el resultado en previsualización y aceptación. Cambiar un FTP registrado de 238 a 230 W cambia la referencia mostrada y caduca la revisión anterior, sin alterar los pasos. Los umbrales registrados se identifican por fecha. Sin conversión de FC máxima a umbrales.
- El volumen semanal parte de minutos observados en semanas cerradas revisadas y disponibilidad. La adaptación añade el límite menor entre realización y plan anterior. Las sesiones parciales, omitidas y actividades sin enlace requieren revisión. No hay progresión automática ni se recuperan sesiones de forma automática.
- Las sensaciones manuales de hoy son un control de entrada. El sueño y la VFC de Garmin se consultan aparte con consentimiento. La revisión diaria mantiene los controles de comparabilidad y la confirmación humana. Los registros prospectivos no equivalen a predicciones empleadas por el planificador.
- Pendiente validar en campo las referencias por dispositivo y disciplina, la disponibilidad temporal del historial, los resultados longitudinales y el uso de objetivos numéricos en todo el ciclo de adaptación y FIT.

## Comprobación en instalación

Actualizar primero el servidor desde 37fce07. Sin migraciones ni dependencias nuevas. Actualizar después Android. Si la semana termina el 3 de enero de 2027 y hay una prueba A el 24 de enero, el esquema actual pide revisión de puesta a punto por su regla de 21 días. Es una ventana de revisión, no una indicación de reducir automáticamente durante tres semanas. Verificar el total de minutos y abrir la explicación de intensidad antes de aceptar. La previsualización no escribe entrenamientos.
