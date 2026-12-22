import 'package:flutter/material.dart';

class GuideSection {
  const GuideSection(this.title,this.icon,this.contents);
  final String title;
  final IconData icon;
  final List<String> contents;
}

const guideSections=<GuideSection>[
  GuideSection('Primeros pasos',Icons.login,[
    'En la pantalla de acceso comprueba el servidor HTTPS, introduce tu usuario y contraseña del club y pulsa Entrar. El administrador debe haber creado tu cuenta.',
    'Mantener sesión iniciada guarda un token cifrado, no tu contraseña. Si caduca, tendrás que entrar otra vez. Cerrar sesión revoca el token.',
    'Puedes probar la demostración sin conexión: sus datos son ficticios y no se guardan cambios.',
  ]),
  GuideSection('Configurar mi perfil',Icons.person_outline,[
    'Mi cuenta → Mi perfil: elige una foto JPEG, PNG o WebP (hasta 4 MB y 20 megapíxeles) y escribe tu apodo, de hasta 32 caracteres. Pulsa Guardar perfil. Puedes quitar la foto o borrar el apodo. Tu usuario de acceso no cambia. La foto se reduce y se elimina su metadata; en esta versión es privada. Las copias anteriores pueden conservarse en las copias de seguridad.',
    'Menú Mi cuenta (arriba a la derecha) → Configurar usuario. Indica tu experiencia, objetivos, horas semanales, días de descanso, tiempo disponible por día y sensores que realmente utilizas.',
    'En el mismo menú puedes cambiar tu contraseña o cerrar sesión. Al cambiarla, se revocan las sesiones y debes volver a entrar.',
    'Si conoces tu FTP y sus fechas de vigencia, regístralos en Inicio → Ver rendimiento → Registrar FTP histórico. El FTP de perfil no rellena automáticamente el pasado.',
    'Si entrenas por pulso, registra los umbrales cardíacos individuales solo si los conoces. No inventes valores para completar zonas. Puedes entrenar por sensaciones (RPE) sin potenciómetro.',
  ]),
  GuideSection('Garmin y mis actividades',Icons.directions_bike,[
    'Mi cuenta → Conexión Garmin permite consultar el estado de la conexión personal cuando el administrador habilita la nueva integración. Si todavía no está habilitada, conserva la sincronización anterior.',
    'Si no hay conexión o la clave fue rechazada, introduce tu clave API personal (no tu contraseña Garmin), confirma que es tu propia cuenta y, si ya tienes historial, confirma que corresponde al mismo titular. Pulsa Conectar y verificar. El servidor comprueba la clave en segundo plano; nunca la devuelve ni se muestra cuando es válida. Usa Actualizar estado o Verificar conexión si es necesario.',
    'En Conexión Garmin, Sincronización automática y Archivar series FIT son dos autorizaciones voluntarias e independientes. Activa la segunda antes de solicitar una actualización si quieres usar las nuevas descargas para análisis detallado y retos por tiempo. El historial ya importado sin series no se descarga de nuevo automáticamente. Desactivar cada autorización detiene las nuevas operaciones de ese tipo, sin borrar archivos existentes.',
    'Puedes desconectar Garmin mediante confirmación explícita. Se detiene la sincronización y se retira la clave; las actividades importadas se conservan. La recuperación de sueño y VFC requiere autorización independiente desde Entrenador.',
    'Si tarda en aparecer, comprueba que la salida está en Garmin Connect y vuelve a entrar en Actividad. Contacta con el administrador si sigue ausente. La conexión personal de cada socio requiere que el servidor esté actualizado y habilitado.',
    'Actividad → Actualizar solicita todo el historial de ciclismo de Garmin, sin restricción de fechas. La primera sincronización puede tardar; permanece en segundo plano aunque salgas de la pantalla. Las actividades existentes no se duplican.',
    'Las actividades se agrupan por año y mes, de la más reciente a la más antigua. Toca el título o la flecha para desplegar u ocultar sus datos. Usa Ver más actividades para consultar fechas anteriores.',
  ]),
  GuideSection('Inicio y rendimiento',Icons.insights,[
    'Inicio destaca tu próxima sesión y los últimos siete días. Despliega Objetivos y planificación o Detalle de la carga reciente para consultar el resto.',
    'Ver rendimiento permite consultar 30, 90 o 365 días, evolución semanal, carga, zonas, potencia y pulso. Las mejores potencias son medias continuas observadas en los datos importados, no récords absolutos ni una prueba de FTP.',
    'TSS, CTL, ATL y TSB son estimaciones derivadas de potencia con datos disponibles. TRIMP es una medida de carga por pulso muestreado y no equivale a TSS. Un guion indica dato ausente, no cero. La cobertura puede ser parcial.',
  ]),
  GuideSection('Competiciones y calendario',Icons.flag_outlined,[
    'Desde Mi cuenta → Mis competiciones o Inicio → Objetivos y planificación → Mis objetivos, añade el nombre, fecha, modalidad, distancia, desnivel y prioridad A (principal), B (secundaria) o C (preparación).',
    'Calendario muestra el calendario mensual y la lista de sesiones del mes visible. Usa las flechas para cambiar de mes. Cada sesión se puede editar, borrar o descargar como FIT.',
    'Inicio calcula la cuenta atrás de la siguiente competición y de la principal. Los avisos de descanso o duración comparan el plan con los límites de tu perfil. No son un diagnóstico ni una predicción de rendimiento.',
  ]),
  GuideSection('Entrenador científico (integración)',Icons.analytics_outlined,[
    'Desde Entrenador o Inicio → Objetivos y planificación. Las revisiones menos frecuentes están en Otras herramientas de planificación. Configura tu perfil y sincroniza tus actividades con el método existente.',
    'Pulsa Analizar mi historial. El servidor calcula duración registrada y cobertura de muestras de potencia y FC de los últimos 7, 30 y 90 días cerrados. También muestra cuántas actividades de los últimos 90 días tienen series FIT archivadas. Tener una serie archivada no garantiza que todos sus canales sean utilizables. Despliega Carga observada en FIT para consultar trabajo medido y escenarios de TSS y TRIMP de las ventanas completas de cada canal. Si faltan diagnósticos, el administrador puede actualizar la caché. Los escenarios no se emplean automáticamente para aumentar la carga. El esfuerzo percibido utiliza la duración real y tu valoración de las sesiones completadas y enlazadas.',
    'En Carga observada en FIT puedes desplegar Curvas de potencia observada para los últimos 90 días, separadas por modalidad y candidato de dispositivo. Consulta las referencias de FTP y umbrales de pulso fechadas. Una referencia de más de 180 días requiere revisión. El motor no convierte los picos del historial en potencia crítica, FTP o umbrales medidos. Desacoplamiento y durabilidad necesitan revisar las condiciones de la sesión.',
    'Pulsa Revisar planificación para consultar el esquema conceptual de temporada y los requisitos de revisión. No crea entrenamientos ni establece intensidad o volumen.',
    'La ausencia de una actividad no equivale a descanso. La calibración histórica y la generación de planes están pendientes de validación. Recuperación Garmin requiere autorización separada y habilitación del piloto en el servidor; muestra observaciones de sueño, VFC nocturna y FC en reposo de las últimas 28 fechas cerradas, sin decidir intensidad ni recuperación. Puedes revocar y borrar la copia activa.',
    'En Recuperación Garmin → Revisar carga y sensaciones puedes comparar tus últimas 7 fechas cerradas con las 21 anteriores. Para Garmin confirma antes la comparabilidad del dispositivo y el contexto. El sueño sin ventana confirmada queda fuera de la comparación. Se necesitan al menos 5 datos recientes, 14 anteriores y la última fecha. Las sensaciones se comparan por separado, sin una nota global. Los cambios orientan la revisión; no diagnostican fatiga ni autorizan intensidad.',
    'En Entrenador → Otras herramientas de planificación → Pausa y vuelta al entrenamiento puedes pausar nuevos borradores sin borrar el calendario. Cuando hayas revisado las condiciones, declara los límites semanales y por sesión para una vuelta supervisada. No se ofrecen intervalos intensos ni progresión en esta etapa. Para cerrar la revisión debe constar una actividad de vuelta en una fecha cerrada y debes revisar tu respuesta y restricciones. No supone autorización médica. La adaptación diaria de sesiones existentes queda desactivada durante la pausa o vuelta; revísalas desde Calendario.',
    'Conservar referencia semanal guarda una copia de fechas y duración del calendario de la próxima semana, antes de iniciarla. El calendario y la copia se conservan por separado. Revisar y adaptar semana anterior compara la última semana cerrada con su referencia, enlaces y resultados declarados; permite mantener, reducir o revisar un aumento limitado dentro de lo ya realizado y elegir objetivos suaves si hay referencias vigentes. Puedes aceptar explícitamente el borrador resultante si supera todos los controles.',
    'En Preparar borrador semanal, despliega Plan de temporada. Verás desde el próximo lunes hasta la semana posterior a la última prueba registrada, con un mínimo de seis semanas y un máximo de 52. Los minutos por día ilustran cómo repartir el menor volumen registrado en las dos últimas semanas completas, limitado por tu disponibilidad. Los días sin registro no acreditan descanso. Las semanas con sesiones guardadas o próximas a una prueba requieren revisión. Solo puedes aceptar la semana próxima. La fase general y el trabajo de la semana pueden diferir. Una prueba secundaria puede orientar el recorrido sin convertirse en el objetivo principal. El esquema se recalcula al revisar la semana y no reserva sesiones futuras.',
    'Si eliges potencia, algunos rodajes cortos usan la mitad inferior del rango de resistencia. La sesión principal conserva el rango completo. Cuando hay intervalos, se priorizan fechas sin entrenamientos contiguos. El nivel inicial solo ofrece opciones suaves. No hace falta agotar los minutos disponibles.',
    'En semanas de competición, puesta a punto o recuperación, introduce el límite total de minutos y confirma que has revisado tu recuperación. Añade la duración prevista de cada carrera de esa semana. El límite incluye carreras y entrenamientos existentes. Se reservan el día anterior y el posterior a cada prueba. Las estimaciones solo sirven para esa revisión. Si falta tiempo, revisa tu disponibilidad antes de volver a intentarlo.',
    'En el borrador libre, abre ¿Por qué entrenar por sensaciones? para consultar las referencias registradas. El volumen se limita por las semanas cerradas revisadas. La adaptación semanal permite mantener, reducir o revisar un aumento explícito dentro de la duración ya realizada. Con autorización y datos recientes se muestran el sueño, VFC y FC en reposo comunicados por Garmin. Las medianas comparables se consultan en Revisión diaria tras revisar el contexto. Revisa estas observaciones antes de elegir descarga. La fase de temporada y el MTB pueden dividir los intervalos en tramos más cortos. El modelo experimental no modifica las sesiones.',
    'Preparar borrador semanal permite revisar cada fecha, disponibilidad, calendario, esfuerzos y sensaciones. El entrenador considera fase, prueba A y sensaciones. Para sugerir intervalos exige una sesión similar completada, enlazada y valorada durante los últimos 28 días. Dos sensaciones de 3 pueden sugerir descarga. Siempre puedes cambiar la selección antes de confirmar.',
    'Por defecto se propone resistencia según tu preferencia de potencia o pulso si hay sensor y referencia válida. Si falta un FTP histórico vigente puedes confirmar el FTP del perfil para resistencia o descarga. No se aplica al pasado ni habilita intervalos. La próxima carrera secundaria orienta el recorrido sin cambiar su prioridad. Los pasos de recuperación se programan en sesiones de hasta 45 minutos cuando se elige potencia o pulso. Puedes cambiar la selección antes de confirmar. Descarga reduce por sesión y redondea hacia abajo. En pulso la app muestra el techo, el mínimo de 30 ppm del FIT es técnico. Con sensor y referencia histórica de hasta 180 días al final de semana puedes elegir potencia o pulso. Descarga reduce la duración un 25 % con un mínimo de 20 min. Tempo, umbral y VO₂max requieren potencia y revisión expresa. Comprueba los pasos antes de descargar el FIT.',
    'En Entrenador → Preparar borrador semanal → Biblioteca de sesiones puedes consultar 12 familias. Además de resistencia y descarga hay tempo, sweet spot, umbral, VO₂max, intervalos cortos, aceleraciones controladas, técnica de cadencia, fondo estable, simulación suave y evaluación submáxima. El selector muestra solo las opciones compatibles con tu contexto y sensor; la duración y distribución se revisan al preparar el borrador.',
    'En Configurar usuario puedes elegir la modalidad habitual y, desplegando Entorno de entrenamiento por día, indicar rodillo o exterior. Si no lo indicas, el entrenador no presupone dónde entrenarás. No se asigna entorno en días de descanso y para elegir rodillo debes confirmar que dispones de él. Las competiciones permiten elegir MTB sin especificar, XCO, XCM, carretera, gran fondo, gravel, indoor u otra. Los registros antiguos no se reclasifican.',
    'La competición próxima A o B orienta la especificidad; sin competición se usa la modalidad habitual declarada. XCO prioriza bloques más fragmentados y técnica, XCM esfuerzos sostenidos y desnivel, carretera continuidad en terreno y gran fondo resistencia y logística. El rodillo no sustituye la práctica técnica exterior. El volumen y la dosis conservan los límites ya revisados. La modalidad no permite intensificar por sí sola.',
    'Para entrenar por pulso, confirma el pulsómetro y los umbrales fechados en Rendimiento. En sesiones suaves el límite de pulso es un techo, no un valor que perseguir; si faltan referencias, usa sensaciones. A esfuerzo libre se orienta la conversación cómoda y se distinguen recuperación y resistencia. Los intervalos exigentes por vatios requieren FTP histórico; no se convierten a pulso o sensaciones automáticamente. Confirma la referencia del sensor que usarás, porque no se calibran automáticamente distintos potenciómetros.',
    'Las sesiones específicas requieren una semana sin sesiones previstas, sensaciones favorables y una fase compatible. Los intervalos por potencia necesitan FTP histórico vigente. Los intervalos cortos y aceleraciones están restringidos a experiencia avanzada. Las aceleraciones duran 8 segundos, son no máximas y requieren lugar seguro. No se calculan nuevos umbrales a partir de la evaluación submáxima. La cadencia se indica en texto, no en un objetivo FIT. Si se acorta una sesión específica suave pasa a ser un rodaje, no una evaluación comparable.',
    'Las semanas nuevas de sesiones suaves del entrenador admiten acortar la sesión de hoy conservando sus objetivos. En semanas nuevas del entrenador, si hoy hay intervalos, la revisión manual permite sustituirlos por recuperación libre con un límite más corto de 20 minutos o más. Con cero se revisa la cancelación. Las sesiones manuales quedan fuera. Descarga de nuevo el FIT después de cambiar la duración.',
    'En Preparar borrador semanal puedes elegir Descarga · esfuerzo libre aunque no tengas potenciómetro ni pulsómetro. Tras una sesión prevista de al menos 90 min se limita la sesión del día siguiente a recuperación de 45 min si existe; no se reasignan esos minutos. Una semana de recuperación tras competir también limita cada sesión a 45 min. Las duraciones son límites prudenciales del programa, no umbrales fisiológicos.',
    'En la vista del borrador, despliega Reparto del tiempo previsto para distinguir intervalos, pasos de recuperación, otros pasos y minutos de competiciones o sesiones existentes sin clasificar. No representa tiempo real en zonas ni intensidad fisiológica medida. El margen sin asignar no es una cuota.',
    'Plan de temporada marca puntos de revisión cada tercera semana consecutiva de un bloque de base, desarrollo o especificidad; no crea una descarga fija ni aumenta carga. Las pruebas A conservan su propio horizonte. Una B o C próxima requiere revisar el calendario y su volumen, pero no se promociona a objetivo principal. Dos carreras en la misma fecha bloquean el borrador hasta revisar su compatibilidad.',
    'En Revisar y adaptar semana anterior, Revisar aumento dentro de lo ya realizado permite introducir un límite superior al plan anterior, solo con dos semanas cerradas revisadas, todas las sesiones realizadas y enlazadas, sin registros ajenos al plan ni competición próxima, con buenas sensaciones actuales y sin deterioro reciente relevante. Nunca supera la menor duración verificada ni la duración realizada, y el límite de aumento sobre el plan anterior es del 10 % como norma del software, no como recomendación fisiológica. Solo sesiones suaves. Si no se cumplen los requisitos, mantén o reduce tras revisar. No se guarda nada sin confirmación.',
    'Para orientar los intervalos se verifican pasos completos de una sesión anterior enlazada, sus minutos, el rango declarado y su valoración de esfuerzo. El motor puede repetir una dosis prevista comparable, no presume cumplimiento real de intensidad. Si falta esa evidencia, la plantilla inicial es reducida. No sitúa intervalos junto a salidas largas ni si descienden dos o más medianas de sensaciones.',
    'Revisa los pasos, confirma y pulsa Aceptar y añadir al calendario. Se conserva la referencia semanal; en Calendario puedes descargar los FIT. Si conservas una referencia y quedan sesiones, revisa las fechas indicadas. Si has borrado todas las sesiones de la semana y ninguna se ha trasladado, puedes preparar y aceptar otro borrador. El anterior queda en el historial. En semanas entre dos meses, toca un día marcado del mes contiguo para abrirlo.',
  ]),
  GuideSection('Exportar FIT',Icons.event_note,[
    'En Calendario → Editar → Editar pasos puedes definir intervalos. Descargar FIT guarda el entrenamiento con sus pasos temporizados. Si no tiene pasos, puedes confirmar la creación de un paso libre de la duración prevista, sin objetivo de potencia o pulso. La suma de los pasos debe coincidir con la duración total.',
    'En un Garmin compatible, transfiere el FIT al dispositivo según su procedimiento (por ejemplo, por USB a Garmin/NewFiles en fēnix 6). No hay envío automático a Garmin Connect; verifica el entrenamiento en el dispositivo.',
  ]),
  GuideSection('Seguimiento y sensaciones',Icons.favorite_border,[
    'Desde Inicio puedes registrar voluntariamente sueño, piernas, estrés y motivación. La escala va de 1 (menos favorable) a 5 (más favorable); deja vacío lo que no conozcas.',
    'Los registros previos de seguimiento se conservan; la nueva pestaña Calendario se centra en consultar y editar los entrenamientos previstos.',
    'RPE expresa esfuerzo percibido. El diario no es un examen médico ni una puntuación automática de preparación. El entrenador local considera las percepciones recientes.',
  ]),
  GuideSection('Club, privacidad y ayuda',Icons.help_outline,[
    'Club muestra las salidas compartidas y permite indicar asistencia. En Desafíos del club puedes crear un reto con nombre, fechas y objetivo: distancia, desnivel, tiempo acumulado, pedaladas por tiempo o potencia por tiempo. El reto dura hasta 90 días. Cualquier socio puede crearlo y la inscripción es voluntaria.',
    'Acepta un desafío para consultar la clasificación. Vincula individualmente las actividades Garmin que quieras compartir dentro del periodo. No se comparten rutas, pulso, series FIT, recuperación, fotos ni credenciales: solo apodo (o alias de socio), número de registros y resultado. Sin registros no significa cero.',
    'En los retos por tiempo elige una duración fija de 5 a 3600 segundos. Se compara el mejor intervalo continuo válido de los FIT archivados: pedaladas estimadas a partir de la cadencia o vatios medios absolutos. No se rellenan muestras ausentes ni se cruzan pausas. Potenciómetros y sensores distintos no están homologados entre sí. No es una prueba de FTP ni una indicación de realizar esfuerzos máximos.',
    'Puedes compartir registros hasta siete días después de finalizar el reto. Puedes retirarlos o abandonar el desafío incluso después de su cierre. Quien lo creó puede cancelarlo; se retiran los resultados, pero las actividades originales se conservan. Los desafíos no modifican tu plan de entrenamiento.',
    'Tus competiciones personales, actividades no compartidas, sensaciones y consultas pertenecen a tu cuenta.',
    'Si no conecta, comprueba Internet, el servidor HTTPS y las credenciales. Si el servidor está caído, avisa al administrador; no cambies el puerto ni desactives la seguridad.',
    'Si una actualización de depuración presenta un conflicto de firma, consulta al administrador antes de desinstalar. La actividad guardada en el servidor no se elimina al desinstalar, pero sí podrás perder los datos locales de sesión.',
    'El club sigue en fase piloto. Antes de activar la sincronización de otros socios, debe resolverse su autorización Garmin y verificarse el aislamiento de datos.',
  ]),
];

class UserGuide extends StatelessWidget {
  const UserGuide({super.key});
  @override Widget build(BuildContext context)=>Scaffold(
    appBar:AppBar(title:const Text('Manual de usuario')),
    body:SafeArea(child:ListView(padding:const EdgeInsets.all(16),children:[
      Text('Arroyobeers-fit',style:Theme.of(context).textTheme.headlineSmall),
      const SizedBox(height:8),
      const Text('Guía de uso · v0.26.1\nAbre la sección que necesites. Disponible sin conexión.'),
      const SizedBox(height:12),
      for(final section in guideSections)
        Card(child:ExpansionTile(
          key:PageStorageKey(section.title),leading:Icon(section.icon),
          title:Text(section.title),
          childrenPadding:const EdgeInsets.fromLTRB(16,0,16,16),
          expandedCrossAxisAlignment:CrossAxisAlignment.start,
          children:[for(final paragraph in section.contents)Padding(
            padding:const EdgeInsets.only(top:10),
            child:Text(paragraph),
          )],
        )),
    ])),
  );
}
