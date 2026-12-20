import 'package:flutter/material.dart';

class LocalCoachPage extends StatefulWidget {
  final Future<Map<String,dynamic>> Function(Map<String,dynamic>) request;
  final bool demo;
  final bool embedded;
  final Map<String,dynamic>? setup;
  final VoidCallback? onEditProfile,onSaved;
  const LocalCoachPage({super.key,required this.request,required this.demo,this.embedded=false,this.setup,this.onEditProfile,this.onSaved});
  @override State<LocalCoachPage> createState()=>_LocalCoachPageState();
}

class _LocalCoachPageState extends State<LocalCoachPage> {
  bool busy=false;
  Map<String,dynamic>? report;
  String? error;
  final confirmedDates=<String>{};
  final checks=<String,bool>{
    'calendar_reviewed':false,
    'efforts_reviewed':false,
    'load_reviewed':false,
    'symptoms_none':false,
  };
  Future<void> analyze({bool review=false}) => requestReport(review?{'action':'review_plan'}:{});
  Future<void> requestReport(Map<String,dynamic> body) async {
    setState((){
      busy=true;report=null;error=null;
      confirmedDates.clear();
      for(final key in checks.keys){checks[key]=false;}
    });
    try {
      final result=await widget.request(body);
      if(mounted)setState(()=>report=result);
    } catch(e) {
      if(mounted)setState(()=>error=e.toString());
    } finally {
      if(mounted)setState(()=>busy=false);
    }
  }
  @override Widget build(BuildContext context){
    final r=report;
    final summary=r?['summary'];
    final windows=summary is Map ? summary['windows'] : null;
    final setup=widget.setup;
    final canAnalyze=setup?['ready']!=false;
    final isReview=r?['mode']=='read_only_native_planning';
    final isChecklist=r?['mode']=='draft_checklist';
    final isPreview=r?['mode']=='supervised_draft_preview';
    final days=isChecklist?(r?['days'] as List? ?? []):[];
    final ready=days.isNotEmpty&&confirmedDates.length==days.length&&checks.values.every((v)=>v);
    const checkLabels={
      'calendar_reviewed':'He revisado mi disponibilidad y el calendario de entrenos y competiciones.',
      'efforts_reviewed':'He revisado los esfuerzos intensos y otras cargas recientes.',
      'load_reviewed':'Considero que la carga reciente es estable para revisar un borrador suave.',
      'symptoms_none':'No tengo síntomas actuales que requieran detener la revisión.',
    };
    const weekDays={'mon':'Lunes','tue':'Martes','wed':'Miércoles','thu':'Jueves','fri':'Viernes','sat':'Sábado','sun':'Domingo'};
    const wellbeingLabels={'sleep':'Sueño','legs':'Piernas','stress':'Estrés','motivation':'Motivación'};
    final availability=r?['availability'] as Map?;
    final daily=availability?['daily_minutes'] as Map?;
    final wellbeing=r?['wellbeing'] as Map?;

    const focuses={
      'competition_review':'Competición: revisar',
      'post_event_review':'Recuperación tras competición: revisar',
      'taper_review':'Puesta a punto: revisar',
      'specificity_review':'Especificidad: revisar',
      'development_review':'Desarrollo: revisar',
      'aerobic_foundation_review':'Base aeróbica: revisar',
    };
    final children=<Widget>[
      if(widget.embedded)Text('Entrenador',style:Theme.of(context).textTheme.headlineMedium),
      Text('Análisis científico de entrenamiento',style:Theme.of(context).textTheme.headlineSmall),
      const SizedBox(height:8),
      const Text('Motor científico v0.28.0. El análisis utiliza tu historial registrado; permite revisar borradores sin guardar entrenamientos.'),
      if(widget.onEditProfile!=null)OutlinedButton.icon(onPressed:busy?null:widget.onEditProfile,icon:const Icon(Icons.edit),label:const Text('Configurar usuario')),
      if(setup!=null&&!canAnalyze)...[
        for(final message in setup['missing']??[])Text(message.toString()),
        for(final day in setup['days']??[])
          Text("${day['day']}: ${day['rest']==true?'Descanso':day['minutes']==null?'Sin indicar':"${day['minutes']} min"}"),
      ],
      if(widget.demo)const Text('Disponible con tu cuenta real.')
      else ...[
        FilledButton.icon(key:const ValueKey('local-generate'),onPressed:busy||!canAnalyze?null:()=>analyze(),icon:const Icon(Icons.analytics_outlined),label:const Text('Analizar mi historial')),
        OutlinedButton.icon(key:const ValueKey('local-review'),onPressed:busy?null:()=>analyze(review:true),icon:const Icon(Icons.calendar_today_outlined),label:const Text('Revisar planificación')),
        OutlinedButton.icon(key:const ValueKey('local-draft'),onPressed:busy||!canAnalyze?null:()=>requestReport({'action':'prepare_draft'}),icon:const Icon(Icons.fact_check_outlined),label:const Text('Preparar borrador semanal')),
      ],
      if(busy)const LinearProgressIndicator(),
      if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
      if(r!=null)...[
        const SizedBox(height:12),
        Text(isChecklist?'Confirmación del historial':isPreview?(r['status']=='draft_for_human_review'?'Borrador semanal para revisión':'Borrador bloqueado'):isReview?'Revisión de planificación':r['status']=='analysis_only'?'Datos registrados':'Datos pendientes de revisión',style:Theme.of(context).textTheme.titleLarge),
        if(isChecklist)...[
          const Text('Marca cada fecha solo si todos sus entrenamientos están registrados o si realmente no entrenaste. Si faltan actividades, sincroniza o corrige el historial antes de continuar. La revisión caduca a los 15 minutos.'),
          for(final day in days)
            CheckboxListTile(
              key:ValueKey("review-day-${day['date']}"),
              contentPadding:EdgeInsets.zero,
              title:Text(day['date'].toString()),
              subtitle:Text(day['sessions']==0?'Sin registros: confirmo que no entrené':"${day['sessions']} actividades · ${day['minutes']} min: confirmo historial completo"),
              value:confirmedDates.contains(day['date']),
              onChanged:(v)=>setState((){if(v==true){confirmedDates.add(day['date'].toString());}else{confirmedDates.remove(day['date']);}}),
            ),
          const Divider(),
          Text("Disponibilidad semanal: ${availability?['weekly_minutes']??'Sin indicar'} min"),
          for(final day in weekDays.entries)
            Text("${day.value}: ${daily?[day.key]??'Sin indicar'} min"),
          const Text('Sesiones ya previstas la próxima semana:'),
          if((r['existing_sessions'] as List? ?? []).isEmpty)const Text('Ninguna registrada.'),
          for(final row in r['existing_sessions']??[])
            Text("${row['date']} · ${row['title']} · ${row['minutes']} min"),
          const Text('Competiciones recientes y próximas:'),
          if((r['competitions'] as List? ?? []).isEmpty)const Text('Ninguna registrada.'),
          for(final row in r['competitions']??[])
            Text("${row['date']} · ${row['discipline']} · prioridad ${row['priority']}"),
          const Text('Sensaciones de hoy (1–5):'),
          for(final item in wellbeingLabels.entries)
            Text("${item.value}: ${wellbeing?[item.key]??'Sin registrar'}"),
          const Text('Si tienes síntomas o necesitas revisar tu recuperación, no confirmes el borrador. Actualiza tus sensaciones desde Inicio.'),
          for(final item in checkLabels.entries)
            CheckboxListTile(key:ValueKey(item.key),contentPadding:EdgeInsets.zero,title:Text(item.value),
              value:checks[item.key],onChanged:(v)=>setState(()=>checks[item.key]=v==true)),
          FilledButton(key:const ValueKey('local-preview'),onPressed:ready?()=>requestReport({
            'action':'preview_draft','ticket':r['ticket'],'confirmed_dates':confirmedDates.toList(),...checks,
          }):null,child:const Text('Consultar borrador sin guardar')),
        ],
        if(isPreview&&r['status']=='draft_for_human_review')...[
          Text("${r['next_week_start']} — ${r['next_week_end']} · ${r['draft_minutes']} min de borrador"),
          for(final row in r['sessions']??[])
            Card(child:ListTile(title:Text("${row['date']} · ${row['title']}"),
              subtitle:Text("${row['minutes']} min · ${row['description']}"))),
        ],
        if(windows is Map)
          for(final key in ['last_7','last_30','last_90'])
            if(windows[key] is Map)Card(child:ListTile(
              title:Text({'last_7':'Últimos 7 días','last_30':'Últimos 30 días','last_90':'Últimos 90 días'}[key]!),
              subtitle:Text("${windows[key]['observed_sessions']} actividades · ${windows[key]['observed_minutes']} min\nMuestras: ${windows[key]['power_samples']} potencia · ${windows[key]['hr_samples']} FC"),
            )),
        for(final reason in r['reasons']??[])Padding(padding:const EdgeInsets.only(top:6),child:Text('• $reason')),
        if(r['notice']!=null)Text(r['notice'].toString()),
        if(isReview&&(r['season'] as List?)?.isNotEmpty==true)
          ExpansionTile(title:const Text('Esquema orientativo de temporada'),children:[
            for(final week in r['season'])
              ListTile(title:Text(focuses[week['focus']]??'Revisión'),subtitle:Text("${week['week_start']} — ${week['week_end']}")),
          ]),
      ],
    ];
    if(widget.embedded)return Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:children);
    return Scaffold(appBar:AppBar(title:const Text('Entrenador científico')),body:SafeArea(child:ListView(padding:const EdgeInsets.all(16),children:children)));
  }
}
