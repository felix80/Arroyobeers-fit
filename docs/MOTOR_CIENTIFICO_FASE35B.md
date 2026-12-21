# Fase 35B — ensayo real del ciclo de recuperación aislado

`trial_garmin_recovery --consent-own-account` verifica la cuenta configurada
en la BD de ensayo, adquiere el lock de sincronización y crea un directorio
temporal privado. Subprocesos con settings exclusivos montan una SQLite
nueva con migraciones y un usuario local correspondiente al titular.
Nunca usan las filas, clave o anclajes de recuperación de producción.

- Prueba ausencia de acceso sin consentimiento, autorización explícita,
  obtención real desde Garmin, snapshot cifrado en disco, cierre y nueva
  conexión a SQLite, lectura autorizada, repetición sin red y aislamiento
  frente a segundo usuario.
- Revoca y comprueba que recrear una fila anterior de BD sin restaurar el
  anclaje externo no reactiva el permiso. Elimina las filas de ensayo.
- Al finalizar, borra el directorio aislado, incluido DB y clave descartable.
  No es un borrado seguro físico de bloques; una interrupción abrupta podría
  dejar restos en el temporal privado. No se crean secretos en el repositorio
  ni se publican observaciones individuales.
- La prueba no activa el almacenamiento persistente real ni modifica planes.
  No certifica fisiología, comparación entre dispositivos, borrado de copias
  históricas ni configuración de servicio de producción.
- Siguiente: validar contexto de medición y consumo seguro por el entrenador;
  activación real únicamente mediante consentimiento separado.

Configuración ordinaria sin cambios: usa la ruta de clave previa salvo en
settings exclusivos del ensayo. El worker exige dichos settings.
