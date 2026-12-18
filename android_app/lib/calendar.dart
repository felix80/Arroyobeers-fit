import 'package:flutter/material.dart';
import 'athlete.dart';

String isoDay(DateTime d)=>'${d.year.toString().padLeft(4,'0')}-${d.month.toString().padLeft(2,'0')}-${d.day.toString().padLeft(2,'0')}';
DateTime dayOffset(DateTime d,int n)=>DateTime(d.year,d.month,d.day+n);
DateTime monday(DateTime d)=>dayOffset(d,1-d.weekday);
const months=['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
const focuses={'base':'Base','build':'Desarrollo','specific':'Específico','taper':'Puesta a punto','recovery':'Recuperación','other':'Otro'};

class TrainingCalendar extends StatefulWidget {
  final Future<Map<String,dynamic>> Function(String,String) fetch;
  final Future<void> Function(int,int?) link;
  final VoidCallback onBack;
  final bool demo;
  const TrainingCalendar({super.key,required this.fetch,required this.link,required this.onBack,required this.demo});
  @override State<TrainingCalendar> createState()=>_TrainingCalendarState();
}
class _TrainingCalendarState extends State<TrainingCalendar>{
  DateTime anchor=DateTime.now(),selected=DateTime.now();
  bool month=true,busy=true;
  String? error;
  Map<String,dynamic> data={};
  DateTime get start=>monday(month?DateTime(anchor.year,anchor.month,1):anchor);
  DateTime get end=>dayOffset(start,month?41:6);
  @override void initState(){super.initState();load();}
  Future<void> load()async{
    setState((){busy=true;error=null;data={};});
    try{
      final result=await widget.fetch(isoDay(start),isoDay(end));
      if(mounted)setState(()=>data=result);
    }catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  void move(int delta){
    setState((){
      anchor=month?DateTime(anchor.year,anchor.month+delta,1):dayOffset(anchor,7*delta);
      selected=anchor;
    });
    load();
  }
  List<Map> rows(String key)=>List<Map>.from(data[key]??[]);
  List<Map> onDay(String key,DateTime date)=>rows(key).where((r)=>r['date']==isoDay(date)).toList();
  bool isRest(DateTime d)=>(data['rest_days']??[]).contains(d.weekday-1);
  Widget dayCell(DateTime d){
    final selectedDay=isoDay(d)==isoDay(selected);
    final planned=onDay('workouts',d),actual=onDay('activities',d),races=onDay('competitions',d);
    final theme=Theme.of(context);
    return InkWell(
      key:ValueKey('calendar-day-${isoDay(d)}'),
      onTap:()=>setState(()=>selected=d),
      child:Container(height:49,margin:const EdgeInsets.all(1),decoration:BoxDecoration(
        borderRadius:BorderRadius.circular(8),color:selectedDay?theme.colorScheme.primaryContainer:theme.colorScheme.surface,
        border:Border.all(color:selectedDay?theme.colorScheme.primary:theme.colorScheme.outlineVariant)),
        child:Column(mainAxisAlignment:MainAxisAlignment.center,children:[
          Text('${d.day}',style:TextStyle(fontWeight:selectedDay?FontWeight.bold:FontWeight.normal,color:month&&d.month!=anchor.month?theme.colorScheme.outline:null)),
          Row(mainAxisAlignment:MainAxisAlignment.center,children:[
            if(planned.isNotEmpty)Icon(Icons.circle,size:8,color:Colors.blue.shade700),
            if(actual.isNotEmpty)Icon(Icons.circle,size:8,color:Colors.green.shade700),
            if(races.isNotEmpty)Icon(Icons.flag,size:11,color:Colors.deepOrange.shade700),
            if(isRest(d)&&planned.isEmpty&&actual.isEmpty&&races.isEmpty)const Icon(Icons.horizontal_rule,size:10),
          ]),
        ])));
  }
  Future<void> changeLink(Map workout)async{
    if(widget.demo||busy)return;
    final current=workout['linked_activity'];
    final used=rows('workouts').where((w)=>w['id']!=workout['id']).map((w)=>w['linked_activity']).toSet();
    final candidates=onDay('activities',selected).where((a)=>!used.contains(a['id'])).toList();
    final choice=await showDialog<int>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Vincular actividad a sesión'),
      content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
        const Text('Elige la actividad que corresponde a esta sesión. Esto no confirma que la hayas completado según lo previsto.'),
        if(candidates.isEmpty)const Text('No hay actividades de ese día disponibles.'),
        for(final a in candidates)ListTile(title:Text(a['title']),subtitle:Text('${a['minutes']} min · ${a['distance_km']} km'),trailing:a['id']==current?const Icon(Icons.check):null,onTap:()=>Navigator.pop(ctx,a['id'] as int)),
        if(current!=null)TextButton(onPressed:()=>Navigator.pop(ctx,-1),child:const Text('Desvincular actividad')),
      ])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancelar'))]));
    if(choice==null||!mounted)return;
    setState(()=>busy=true);
    try{await widget.link(workout['id'] as int,choice==-1?null:choice);await load();}
    catch(e){if(mounted)setState((){error=e.toString();busy=false;});}
  }
  @override Widget build(BuildContext context){
    final summary=Map.from(data['summary']??{});
    final planned=onDay('workouts',selected),actual=onDay('activities',selected),races=onDay('competitions',selected);
    final phases=rows('blocks').where((b)=>b['start'].toString().compareTo(isoDay(selected))<=0&&b['end'].toString().compareTo(isoDay(selected))>=0);
    return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      TextButton.icon(onPressed:widget.onBack,icon:const Icon(Icons.arrow_back),label:const Text('Volver a Plan')),
      Text('Calendario de entrenamiento',style:Theme.of(context).textTheme.headlineSmall),
      SegmentedButton<bool>(segments:const [ButtonSegment(value:true,label:Text('Mes')),ButtonSegment(value:false,label:Text('Semana'))],selected:{month},onSelectionChanged:busy?null:(s){setState((){month=s.single;anchor=selected;});load();}),
      Row(children:[IconButton(tooltip:'Periodo anterior',onPressed:busy?null:()=>move(-1),icon:const Icon(Icons.chevron_left)),
        Expanded(child:Text(month?'${months[anchor.month-1]} ${anchor.year}':'${isoDay(start)} — ${isoDay(end)}',textAlign:TextAlign.center)),
        IconButton(tooltip:'Periodo siguiente',onPressed:busy?null:()=>move(1),icon:const Icon(Icons.chevron_right))]),
      if(busy)const LinearProgressIndicator(),
      if(error!=null)...[Text(error!),TextButton(onPressed:busy?null:load,child:const Text('Reintentar'))],
      Row(children:[for(final n in ['L','M','X','J','V','S','D'])Expanded(child:Text(n,textAlign:TextAlign.center))]),
      for(var week=0;week<(month?6:1);week++)Row(children:[for(var d=0;d<7;d++)Expanded(child:dayCell(dayOffset(start,week*7+d)))]),
      const Wrap(spacing:12,children:[Text('🔵 Plan'),Text('🟢 Actividad'),Text('🚩 Competición'),Text('— Descanso previsto')]),
      const SizedBox(height:8),
      if(summary.isNotEmpty)Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('Periodo visible · ${summary['planned_sessions']} sesiones · ${summary['planned_minutes']} min previstos'),
        Text('Hasta hoy: ${summary['confirmed_completed']}/${summary['due_sessions']} marcadas como realizadas · ${summary['completion_pct']??'—'} %'),
        Text('Vinculadas: ${summary['linked_sessions']} · minutos asociados o declarados: ${summary['matched_minutes']??'—'}'),
        Text('Actividad registrada: ${summary['recorded_minutes']} min · sin vincular: ${summary['unlinked_recorded_minutes']} min'),
        const Text('El cumplimiento de intensidad no se verifica automáticamente.'),
      ]))),
      const SizedBox(height:8),Text(isoDay(selected),style:Theme.of(context).textTheme.titleLarge),
      for(final b in phases)ListTile(leading:const Icon(Icons.timeline),title:Text(b['title']),subtitle:Text(focuses[b['focus']]??'Bloque')),
      if(isRest(selected))const Text('Descanso previsto en el perfil.'),
      if(planned.isEmpty&&actual.isEmpty&&races.isEmpty&&!busy)const Text('Sin registros en este día.'),
      for(final w in planned)Card(child:ListTile(
        leading:Icon(w['completed']==true?Icons.check_circle_outline:Icons.calendar_today),
        title:Text(w['title']),subtitle:Text('Previsto: ${w['minutes']} min · vinculado: ${w['linked_minutes']??'—'} min · declarado: ${w['actual_minutes']??'—'} min'),
        trailing:IconButton(tooltip:'Vincular actividad',onPressed:widget.demo||busy?null:()=>changeLink(w),icon:Icon(w['linked_activity']==null?Icons.link:Icons.link_off)))),
      for(final a in actual)Card(child:ListTile(leading:const Icon(Icons.directions_bike),title:Text(a['title']),subtitle:Text('Registrado: ${a['minutes']} min · ${a['distance_km']} km'))),
      for(final r in races)Card(child:ListTile(leading:const Icon(Icons.flag),title:Text(r['title']),subtitle:Text('Prioridad ${r['priority']} · ${r['distance_km']??'—'} km'))),
    ]);
  }
}

class SeasonPage extends StatefulWidget {
  final Future<dynamic> Function(String,{required String method,Map<String,dynamic>? body}) call;
  final bool demo;
  final VoidCallback onBack;
  const SeasonPage({super.key,required this.call,required this.demo,required this.onBack});
  @override State<SeasonPage> createState()=>_SeasonPageState();
}
class _SeasonPageState extends State<SeasonPage>{
  bool busy=true;
  String? error;
  List<Map> blocks=[],races=[];
  @override void initState(){super.initState();load();}
  Future<void> load()async{
    setState((){busy=true;error=null;});
    try{
      final today=DateTime.now();
      final b=widget.demo?[{'id':1,'title':'Base (ejemplo)','start':isoDay(today),'end':isoDay(dayOffset(today,20)),'focus':'base','weekly_minutes':300,'notes':'Ficticio'}]:List<Map>.from(await widget.call('season-blocks/',method:'GET'));
      final r=widget.demo?[{'id':1,'title':'Competición de ejemplo','date':isoDay(dayOffset(today,30)),'priority':'A'}]:List<Map>.from(await widget.call('competitions/',method:'GET'));
      if(mounted)setState((){blocks=b;races=r;});
    }catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> edit([Map? row])async{
    final result=await athleteDialog(context,row??{},'season');
    if(result==null||!mounted)return;
    setState(()=>busy=true);
    try{await widget.call(row==null?'season-blocks/':'season-blocks/${row['id']}/',method:row==null?'POST':'PATCH',body:result);await load();}
    catch(e){if(mounted)setState((){error=e.toString();busy=false;});}
  }
  Future<void> remove(Map row)async{
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Eliminar bloque'),content:Text('¿Eliminar ${row['title']}? No se borrarán las sesiones.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Eliminar'))]));
    if(confirmed!=true||!mounted)return;
    setState(()=>busy=true);
    try{await widget.call('season-blocks/${row['id']}/',method:'DELETE');await load();}
    catch(e){if(mounted)setState((){error=e.toString();busy=false;});}
  }
  @override Widget build(BuildContext context){
    final timeline=<Map>[...blocks.map((b)=>{...b,'kind':'block'}),...races.map((r)=>{...r,'kind':'race','start':r['date']})]..sort((a,b)=>a['start'].toString().compareTo(b['start'].toString()));
    return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      TextButton.icon(onPressed:widget.onBack,icon:const Icon(Icons.arrow_back),label:const Text('Volver a Plan')),
      Text('Temporada',style:Theme.of(context).textTheme.headlineMedium),
      const Text('Organiza bloques y objetivos. Consulta Entrenador para preparar una propuesta de temporada y registra los bloques que decidas.'),
      FilledButton.icon(key:const ValueKey('new-season'),onPressed:busy||widget.demo?null:()=>edit(),icon:const Icon(Icons.add),label:const Text('Añadir bloque')),
      if(busy)const LinearProgressIndicator(),
      if(error!=null)...[Text(error!),TextButton(onPressed:busy?null:load,child:const Text('Reintentar'))],
      if(timeline.isEmpty&&!busy)const Text('Sin bloques ni competiciones.'),
      for(final b in timeline)Card(child:ListTile(
        leading:Icon(b['kind']=='race'?Icons.flag:Icons.timeline),
        title:Text(b['title']),
        subtitle:Text(b['kind']=='race'?'${b['start']} · Prioridad ${b['priority']}':'${b['start']} – ${b['end']} · ${focuses[b['focus']]}\n${b['weekly_minutes']??'—'} min/semana\n${b['notes']??''}'),
        trailing:b['kind']=='race'?null:PopupMenuButton<String>(enabled:!widget.demo&&!busy,onSelected:(v){if(v=='edit'){edit(b);}else{remove(b);}},itemBuilder:(_)=>const [PopupMenuItem(value:'edit',child:Text('Editar')),PopupMenuItem(value:'delete',child:Text('Eliminar'))]))),
    ]);
  }
}
