import 'package:flutter/material.dart';

class TrainingFocus extends StatelessWidget {
  const TrainingFocus({super.key, required this.data, required this.onCoach, required this.onGoals});
  final Map data;
  final void Function(String task, String question)? onCoach;
  final VoidCallback? onGoals;

  Widget goal(Map g, String heading) {
    final days=g['days_remaining'];
    return ListTile(
      contentPadding:EdgeInsets.zero, leading:const Icon(Icons.flag_outlined),
      title:Text(g['title']?.toString()??'Competición'),
      subtitle:Text('$heading · Prioridad ${g['priority']}\n${g['date']}${g['distance_km']==null?'':' · ${g['distance_km']} km'}${g['elevation_m']==null?'':' · ${g['elevation_m']} m+'}'),
      trailing:Text(days==0?'Hoy':'$days días',style:const TextStyle(fontWeight:FontWeight.bold)),
    );
  }
  Widget week(Map w, String title, {required bool current}) => Column(
    crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text(title,style:const TextStyle(fontWeight:FontWeight.bold)),
      Text('${w['start']} — ${w['end']}'),
      Text('${w['planned_sessions']} sesiones previstas · ${w['planned_minutes']} min / ${w['weekly_target_minutes']} min objetivo'),
      if(current)Text('${w['confirmed_completed']}/${w['due_sessions']} marcadas como realizadas hasta hoy · ${w['feedback_sessions']} con feedback'),
      for(final d in w['days']??[]) if((d['warnings'] as List? ?? []).isNotEmpty)
        Text('${d['date']}: ${(d['warnings'] as List).map((x)=>x=='rest_day'?'día de descanso':'supera límite diario').join(' · ')}',style:const TextStyle(fontWeight:FontWeight.w600)),
    ]);
  @override Widget build(BuildContext context) {
    final next=data['next_goal'] as Map?, main=data['main_goal'] as Map?;
    final current=data['current_week'] as Map, following=data['next_week'] as Map;
    return Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(
      crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('Objetivos y próxima semana',style:Theme.of(context).textTheme.titleLarge),
        if(next==null)const Text('No hay competiciones futuras registradas.') else goal(next,'Próxima competición'),
        if(main!=null && (next==null || next['priority']!='A' || main['date']!=next['date']))goal(main,'Objetivo principal'),
        Wrap(spacing:8,children:[
          OutlinedButton(onPressed:onGoals,child:const Text('Mis objetivos')),
          if(next!=null)TextButton(onPressed:onCoach==null?null:()=>onCoach!('event','Ayúdame a preparar la próxima competición del ${next['date']} y el siguiente objetivo principal, respetando mis datos y disponibilidad.'),child:const Text('Preparar objetivo')),
        ]),
        const Divider(),
        week(current,'Esta semana',current:true),
        const SizedBox(height:8),
        week(following,'Próxima semana',current:false),
        const SizedBox(height:8),
        const Text('Los avisos comparan el plan con tu perfil. No indican fatiga ni confirman descanso.'),
        Wrap(spacing:8,children:[
          OutlinedButton(onPressed:onCoach==null?null:()=>onCoach!('review','Revisa mi semana del ${current['start']} al ${current['end']}, lo registrado hasta hoy, el cumplimiento declarado y mis prioridades.'),child:const Text('Revisar semana')),
          FilledButton(onPressed:onCoach==null?null:()=>onCoach!('adapt','Propón una semana del ${following['start']} al ${following['end']}, respetando sesiones existentes, disponibilidad, competiciones y sensaciones si las incluyo. Si los datos son suficientes, proporciona el JSON para importar solo días libres.'),child:const Text('Preparar próxima semana')),
        ]),
      ],
    )));
  }
}

class ObservedRecords extends StatelessWidget {
  const ObservedRecords({super.key,required this.data});
  final Map data;
  @override Widget build(BuildContext context) {
    final windows=List<Map>.from(data['windows']??[]);
    if(windows.length!=3)return const SizedBox.shrink();
    final curves=[for(final w in windows)List<Map>.from(w['curve']??[])];
    return Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(
      crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('Mejores esfuerzos registrados',style:Theme.of(context).textTheme.titleLarge),
        const Text('Potencia media continua. Ventanas solapadas, no récords de por vida ni FTP estimado.'),
        const SizedBox(height:12),
        Row(children:[const Expanded(child:Text('Duración')),for(final w in windows)Expanded(child:Text('${w['days']} d',textAlign:TextAlign.end))]),
        for(final point in curves.first)
          Row(children:[
            Expanded(child:Text((point['seconds'] as int)<60?'${point['seconds']} s':'${(point['seconds'] as int)~/60} min')),
            for(final curve in curves)Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.end,children:[
              for(final p in curve.where((p)=>p['seconds']==point['seconds']))...[
                Text(p['watts']==null?'—':'${p['watts']} W'),
                if(p['date']!=null)Text(p['date'].toString().substring(5),style:Theme.of(context).textTheme.bodySmall),
              ],
            ])),
          ]),
        const SizedBox(height:8),
        for(final w in windows)Text('${w['days']} días: ${w['sessions_with_best']}/${w['sessions']} sesiones con mejores esfuerzos disponibles.'),
      ])));
  }
}
