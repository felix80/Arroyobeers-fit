# Interfaz — fases 156–165, candidata 0.50.0

Este bloque corresponde al alcance aprobado de la hoja de ruta. No añade un motor,
nuevos permisos, modelos de rendimiento ni automatización de decisiones.

| Alcance aprobado | Criterio técnico | Comprobación física pendiente |
|---|---|---|
| Identidad del club | Verde, blanco y ámbar; marca provisional original, no logotipo oficial acreditado | Confirmar identidad visual con el titular |
| Organización y modo oscuro | Cinco pestañas y menú Mi cuenta; tema del sistema; contraste de texto, botones y series; navegación de demostración en ambos temas | Abrir las cinco pestañas en ambos temas |
| Perfil | Apodo no modifica usuario; foto opcional privada validada por el backend; no decodificar la selección antes de guardarla; reintento tras error | Comprobar perfil propio, guardar y retirar foto solo si se desea |
| Integración Garmin | Estado y acciones existentes; clave no visible cuando es válida; consentimientos separados | Revisar estado sin reconectar ni cambiar permisos |
| Retos | Mantiene aceptación/participación voluntaria, confirmación para compartir y retirada | Consultar la página, sin publicar resultados reales para una prueba |
| Rendimiento | Gráficas legibles y periodos 30/90/365; mantiene cobertura y métricas desconocidas; no mezcla TSS y TRIMP | Consultar gráficos y cambiar periodo, sin modificar referencias |
| Manual | Disponible offline antes de iniciar sesión; actualizado para navegación, tema y perfil | Abrirlo con la app sin conexión |

## Criterios de entrega

1. CI del SHA exacto: Django check, ausencia de migraciones pendientes del
   código, suite backend, pruebas DuckDNS, Flutter analyze/test y APK debug.
2. Prueba en Android de sesión, ambas apariencias, navegación, perfil, actividad,
   calendario, rendimiento, Garmin, club y manual. No es necesario crear retos,
   aceptar entrenamientos, compartir datos de terceros ni cambiar consentimientos.
3. Servidor: actualizar el código solo tras verificar el estado real de la
   Raspberry y el SHA de origen. Sin cambios de esquema o dependencias respecto
   a 0.39.0 y 0.40.0. Preparar copia privada verificada; detener los temporizadores,
   esperar a trabajos one-shot, detener API, comprobar Django y reiniciar
   exclusivamente los servicios originalmente activos. No cambiar configuración ni
   restaurar datos como parte de una actualización normal.
4. Si el APK es de depuración, la firma puede no coincidir con una instalación
   anterior; no desinstalar por rutina. Para una instalación firmada con la clave
   del club, generar el artefacto release firmado por el flujo previsto.
5. Registrar resultado real y diferencias; mantener la candidata abierta si falla
   alguna comprobación. La interfaz no valida la eficacia del motor científico ni
   autoriza incorporar otros socios.

## Evidencia de la candidata

- Código y APK: `91ec87b25c44979307393f1eb5d7c1ec4ee15ba7`. [CI 51361242325](https://github.com/felix80/Arroyobeers-fit/actions/runs/51361242325): backend (459 pruebas), DuckDNS (4 pruebas), análisis Flutter, pruebas de widgets en ambos temas y compilación APK debug correctos.
- Raspberry Pi, 23-12-2026: el titular comunicó la salida de terminal de la actualización desde 0.39.0. Copia SQLite verificada, Django check y migrate --check correctos; versión 0.50.0 y respuesta local de salud OK tras reintento de arranque. API, temporizador Garmin individual y temporizador de copia activos. Se conservó la configuración y no se aplicaron migraciones. El primer intento se detuvo por estado residual failed del servicio Garmin legado; se comprobó ausencia de procesos y se limpió el estado sin iniciar el servicio. No se afirma un ensayo de carga ni una nueva sincronización Garmin real.
- Android: el titular confirmó instalación y prueba de 0.50.0 el 23-12-2026; no comunicó fallos bloqueantes y aplazó sus comentarios de interfaz y uso hasta después de la versión estable. Confirmación general, no registro desglosado de cada pantalla y dispositivo. El emblema sigue siendo provisional. La instalación no prueba eficacia científica ni autorización de socios. Se cierra el bloque de interfaz a nivel de entrega y se inicia infraestructura 166–175.

Este registro de entrega no modifica el código ni requiere reinstalar el APK o el servidor.
