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
  Future<void> analyze({bool review=false}) async {
    setState((){busy=true;report=null;error=null;});
    try {
      final result=await widget.request(review?{"action":"review_plan"}:{});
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
      const Text('Motor científico v0.28.0. El análisis utiliza tu historial registrado; todavía no crea ni guarda entrenamientos.'),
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
      ],
      if(busy)const LinearProgressIndicator(),
      if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
      if(r!=null)...[
        const SizedBox(height:12),
        Text(isReview?'Revisión de planificación':r['status']=='analysis_only'?'Datos registrados':'Datos pendientes de revisión',style:Theme.of(context).textTheme.titleLarge),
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
