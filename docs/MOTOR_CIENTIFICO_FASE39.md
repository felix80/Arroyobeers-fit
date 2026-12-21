# Fase 39 — interfaz Android e identidad Arroyobeers
Versión Android 0.23.0+24. Rama develop/motor-cientifico-fase31.

- Tema claro de alto contraste con verde profundo, blanco y ámbar inspirado en
  el maillot del club. Cabecera y acceso con un símbolo original simplificado
  de torre-jarra; no es el logotipo oficial exacto. No se publica la imagen
  comercial de la equipación ni se incorpora dependencia de imágenes externas.
- Navegación Inicio, Entrenador, Actividad, Calendario y Club. Inicio da prioridad
  a la próxima sesión y los indicadores de los últimos 7 días; objetivos y
  carga detallada son desplegables. Los valores ausentes no se imputan.
- Entrenador: cuatro acciones principales y herramientas menos frecuentes en
  un desplegable, conservando las ocho operaciones y sus controles explícitos.
- Actividad conserva agrupación año/mes, título y fecha, detalles desplegables,
  actualización Garmin y paginación. Calendario conserva edición, borrado y FIT.
  Club conserva las salidas existentes, no simula desafíos.
- Se actualiza el manual y las pruebas Flutter de navegación y entrenador.
  Sin cambios Django, migraciones, datos personales ni puesta en producción.
  La compilación y ejecución de pruebas Flutter se delegan al CI de la rama;
  no hay SDK Flutter disponible en el entorno de edición.

## Siguientes fases
40: perfil individual, apodo, foto y gestión de conexión Garmin personal
    (ocultar formulario de clave cuando válida, estado sin revelar el secreto).
41: desafíos del club, aceptación voluntaria, asociación de actividades y
    comparación de resultados con reglas y permisos explícitos.
42: validación integral, instalación controlada y ensayo multiusuario real.
    Mantener pendientes de 38D, compatibilidad de sensores, calendario verificado,
    recuperación consentida, durabilidad y aprendizaje prospectivo. No declarar
    validación fisiológica ni activar decisiones automáticas por el rediseño.
