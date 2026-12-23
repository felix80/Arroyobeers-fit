# Fase 40 — Identidad individual y conexión Garmin
Android 0.24.0+25. Incluye actualización del manual integrado.

- Mi cuenta → Mi perfil: apodo opcional (32 caracteres) independiente del login,
  foto opcional por selector Android, sin permisos generales de almacenamiento.
  La foto se admite JPEG/PNG/WebP no animado, hasta 4 MiB y 20 Mpíxeles, se
  reencodifica JPEG de máximo 384 px y 128 KiB sin EXIF/GPS. Se guarda como
  binario de tamaño acotado en la BBDD, ligado al usuario; sin URL pública.
- Migración 0016: modelo MemberIdentity separado de Profile y de datos deportivos.
  Endpoint HTTPS token autenticado, sin identificador de otro usuario; PATCH
  validado y atómico. Eliminar foto afecta la BBDD activa, no copias anteriores.
  El apodo se usa en Inicio; no se exige unicidad. No se publica al club todavía.
- Mi cuenta → Conexión Garmin usa rutas de fases 38A-D. La entrada de clave
  solo aparece para no conectado o rechazado, jamás si verificada, pendiente
  de comprobación o trabajo activo. Verificar, actualizar y desconectar con
  confirmación; reintentos y verificaciones no bloquean la navegación.
  El backend sigue deshabilitado por defecto, sin activación en producción.
  Si el titular ya tiene historial necesita confirmar misma cuenta; no es
  verificación independiente de identidad del proveedor. El secreto nunca
  se almacena en sesión de Android ni se devuelve del servidor.
- Consentimiento de recuperación separado; no se activa por conectar.
- Pruebas API y Flutter añadidas. Las pruebas específicas de perfil y Garmin (26) y la comprobación de migraciones han pasado localmente; Android se verifica mediante CI. Instalar requiere dependencia Pillow,
  migración 0016 y backend actualizado. Activación Garmin individual requiere
  completar la migración/ensayo descritos en 38D. No modificar la Raspberry aún.
- Siguiente: desafíos del club con aceptación y resultados consentidos, luego
  pruebas integrales y despliegue. Se conservan los pendientes científicos.
