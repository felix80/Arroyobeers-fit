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
    'Inicio → Editar perfil. Indica tu experiencia, objetivos, horas semanales, días de descanso, tiempo disponible por día y sensores que realmente utilizas.',
    'Si conoces tu FTP y sus fechas de vigencia, regístralos en Inicio → Ver rendimiento → Registrar FTP histórico. El FTP de perfil no rellena automáticamente el pasado.',
    'Si entrenas por pulso, registra los umbrales cardíacos individuales solo si los conoces. No inventes valores para completar zonas. Puedes entrenar por sensaciones (RPE) sin potenciómetro.',
  ]),
  GuideSection('Garmin y mis actividades',Icons.directions_bike,[
    'La sincronización personal Garmin se ejecuta en el servidor cuando el administrador la ha configurado para esa cuenta. Graba y sincroniza tu salida con Garmin Connect como de costumbre; después consulta Actividad.',
    'Si tarda en aparecer, comprueba que la salida está en Garmin Connect y vuelve a entrar en Actividad. Contacta con el administrador si sigue ausente. La conexión personal de cada socio aún no se puede activar desde Android.',
    'El archivo FIT original puede importarse desde Actividad → Importar FIT como alternativa, no es necesario para la sincronización personal configurada. No introduzcas claves Garmin ni contraseñas en ChatGPT.',
  ]),
  GuideSection('Inicio y rendimiento',Icons.insights,[
    'Inicio muestra los últimos siete días, tus objetivos y calendario semanal, carga reciente, diario de sensaciones y próxima sesión.',
    'Ver rendimiento permite consultar 30, 90 o 365 días, evolución semanal, carga, zonas, potencia y pulso. Las mejores potencias son medias continuas observadas en los datos importados, no récords absolutos ni una prueba de FTP.',
    'TSS, CTL, ATL y TSB son estimaciones derivadas de potencia con datos disponibles. TRIMP es una medida de carga por pulso muestreado y no equivale a TSS. Un guion indica dato ausente, no cero. La cobertura puede ser parcial.',
  ]),
  GuideSection('Competiciones y calendario',Icons.flag_outlined,[
    'Desde Plan → Mis competiciones o Inicio → Mis objetivos, añade el nombre, fecha, modalidad, distancia, desnivel y prioridad A (principal), B (secundaria) o C (preparación).',
    'Plan → Temporada permite registrar bloques previstos de base, desarrollo, trabajo específico, puesta a punto y recuperación. En Calendario puedes consultar las sesiones e identificar actividades vinculadas.',
    'Inicio calcula la cuenta atrás de la siguiente competición y de la principal. Los avisos de descanso o duración comparan el plan con los límites de tu perfil. No son un diagnóstico ni una predicción de rendimiento.',
  ]),
  GuideSection('Entrenador autónomo (piloto)',Icons.auto_awesome,[
    'Desde Inicio → Preparar próxima semana o Entrenador → Entrenador autónomo. Configura primero tus horas semanales, descansos y disponibilidad diaria en el perfil.',
    'Sincroniza tus actividades y registra sensaciones voluntariamente. Confirma que las dos últimas semanas representan tu entrenamiento y que no tienes síntomas que desaconsejen entrenar.',
    'Pulsa Generar próxima semana. Se calcula un plan conservador de lunes a domingo según tu historial, disponibilidad, competiciones y sesiones ya previstas. No necesita ChatGPT.',
    'Revisa cada sesión y sus pasos. El motor usa potencia con FTP histórico reciente confirmado, pulso con umbral reciente confirmado, o sensaciones si faltan referencias. Los topes son heurísticas de esta versión, no prescripciones clínicas.',
    'Pulsa Añadir propuesta al calendario y confirma si estás conforme. No se modifica ninguna sesión existente. Si cambian los datos, vuelve a generar. Puedes exportar los FIT desde Plan.',
  ]),
  GuideSection('Entrenador: consultar ChatGPT',Icons.chat_bubble_outline,[
    'Desde Entrenador, elige el objetivo de consulta o usa los accesos de Inicio: Revisar semana y Preparar objetivo.',
    'Escribe tus dudas y sensaciones. Puedes seleccionar hasta tres notas de seguimiento e incluir voluntariamente el diario reciente.',
    'Pulsa Preparar contexto → Revisar informe completo. La consulta generada es JSON. Usa Copiar y abrir ChatGPT o Copiar informe y pega el JSON completo en tu conversación. Si quieres empezar de nuevo, pulsa Limpiar consulta.',
    'Copia la respuesta JSON de ChatGPT y pégala en Arroyobeers-fit. El campo summary contiene la explicación y sessions las sesiones propuestas (vacío para análisis o preguntas). La IA puede equivocarse; revisa los datos antes de compartirlos.',
  ]),
  GuideSection('Importar una semana y exportar FIT',Icons.event_note,[
    'El contexto solicita directamente un objeto JSON, sin texto externo. Si quieres una semana importable, elige Planificar la semana o Adaptar próxima semana y copia el JSON completo de la respuesta.',
    'Regresa a Entrenador → Pegar respuesta → Revisar sesiones. Verás el resumen y las posibles sesiones. Los errores aparecen junto al botón. Limpiar respuesta vacía el texto y su revisión, pero no borra sesiones ya guardadas.',
    'Pulsa Añadir al calendario y confirma únicamente si estás conforme. La propuesta debe ocupar hasta siete días consecutivos dentro de los próximos 14 días, con una sesión por fecha.',
    'En Plan, Editar pasos permite definir los intervalos de una sesión y Guardar FIT descarga el entrenamiento cuando los pasos temporizados son válidos. La suma de los pasos debe coincidir con la duración total.',
    'En un Garmin compatible, transfiere el FIT al dispositivo según su procedimiento (por ejemplo, por USB a Garmin/NewFiles en fēnix 6). No hay envío automático a Garmin Connect; verifica el entrenamiento en el dispositivo.',
  ]),
  GuideSection('Seguimiento y sensaciones',Icons.favorite_border,[
    'Desde Inicio puedes registrar voluntariamente sueño, piernas, estrés y motivación. La escala va de 1 (menos favorable) a 5 (más favorable); deja vacío lo que no conozcas.',
    'En Plan, marca las sesiones realizadas, vincula una actividad cuando corresponda y registra minutos reales, RPE de 0 a 10 y comentarios.',
    'RPE expresa esfuerzo percibido. El diario no es un examen médico ni una puntuación automática de preparación. Los datos se incluyen en el informe solo según las opciones indicadas; revisa siempre lo que vas a compartir.',
  ]),
  GuideSection('Club, privacidad y ayuda',Icons.help_outline,[
    'Club muestra eventos compartidos y permite indicar asistencia. Tus competiciones personales, actividades, sensaciones y consultas pertenecen a tu cuenta.',
    'Si no conecta, comprueba Internet, el servidor HTTPS y las credenciales. Si el servidor está caído, avisa al administrador; no cambies el puerto ni desactives la seguridad.',
    'Si una actualización de depuración presenta un conflicto de firma, consulta al administrador antes de desinstalar. La actividad guardada en el servidor no se elimina al desinstalar, pero sí podrás perder los datos locales de sesión.',
    'El club sigue en fase piloto. Antes de activar la sincronización de otros socios, debe resolverse su autorización Garmin y verificarse el aislamiento de datos. El intercambio con ChatGPT es manual y voluntario.',
  ]),
];

class UserGuide extends StatelessWidget {
  const UserGuide({super.key});
  @override Widget build(BuildContext context)=>Scaffold(
    appBar:AppBar(title:const Text('Manual de usuario')),
    body:SafeArea(child:ListView(padding:const EdgeInsets.all(16),children:[
      Text('Arroyobeers-fit',style:Theme.of(context).textTheme.headlineSmall),
      const SizedBox(height:8),
      const Text('Guía de uso · v0.18.0\nAbre la sección que necesites. Disponible sin conexión.'),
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
