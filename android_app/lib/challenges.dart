import 'package:flutter/material.dart';
import 'member_profile.dart';

const challengeMetrics={
 'distance':'Distancia acumulada','elevation':'Desnivel acumulado','minutes':'Tiempo acumulado',
 'pedal_time':'Pedaladas por tiempo','power_time':'Potencia por tiempo',
};
const challengeUnits={'distance':'km','elevation':'m','minutes':'min','pedal_time':'pedaladas','power_time':'W'};
const challengeStates={'upcoming':'Próximo','active':'Activo','closing':'Plazo de registros','closed':'Finalizado','cancelled':'Cancelado'};
bool timedMetric(dynamic metric)=>metric=='pedal_time'||metric=='power_time';
String dayText(DateTime day)=>day.toIso8601String().substring(0,10);
String metricText(Map c)=>'${challengeMetrics[c['metric']]??c['metric']}${c['duration_s']==null?'':' · ${c['duration_s']} s'}';
String scoreText(dynamic value,dynamic unit)=>value==null?'Sin registros':'$value $unit';

class ChallengeForm extends StatefulWidget {
 const ChallengeForm({super.key});
 @override State<ChallengeForm> createState()=>_ChallengeFormState();
}
class _ChallengeFormState extends State<ChallengeForm>{
 final title=TextEditingController(),description=TextEditingController(),target=TextEditingController(),duration=TextEditingController(text:'60');
 final form=GlobalKey<FormState>();
 DateTime start=DateUtils.dateOnly(DateTime.now()),end=DateUtils.dateOnly(DateTime.now()).add(const Duration(days:6));
 String metric='distance';
 @override void dispose(){title.dispose();description.dispose();target.dispose();duration.dispose();super.dispose();}
 Future<void> pick(bool first)async{
   final today=DateUtils.dateOnly(DateTime.now());
   final value=await showDatePicker(context:context,initialDate:first?start:end,
     firstDate:first?today:start,lastDate:first?today.add(const Duration(days:365)):start.add(const Duration(days:89)));
   if(value!=null&&mounted)setState((){if(first){start=value;if(end.isBefore(start)||end.isAfter(start.add(const Duration(days:89))))end=start;}else{end=value;}});
 }
 String? number(String? s,int min,int max){final n=int.tryParse(s??'');return n==null||n<min||n>max?'Introduce un entero entre $min y $max':null;}
 @override Widget build(BuildContext context)=>AlertDialog(
  title:const Text('Crear desafío'),
  content:SingleChildScrollView(child:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.stretch,children:[
   TextFormField(controller:title,maxLength:80,decoration:const InputDecoration(labelText:'Nombre del desafío'),validator:(s)=>(s??'').trim().isEmpty?'Introduce un nombre':null),
   TextFormField(controller:description,maxLength:500,decoration:const InputDecoration(labelText:'Descripción opcional')),
   const SizedBox(height:8),
   DropdownButtonFormField<String>(initialValue:metric,isExpanded:true,decoration:const InputDecoration(labelText:'Tipo de reto'),
      items:challengeMetrics.entries.map((e)=>DropdownMenuItem(value:e.key,child:Text(e.value))).toList(),
      onChanged:(v)=>setState(()=>metric=v??'distance')),
   const SizedBox(height:12),
   if(timedMetric(metric))...[
    TextFormField(controller:duration,keyboardType:TextInputType.number,decoration:const InputDecoration(labelText:'Duración del intervalo (segundos)'),validator:(s)=>number(s,5,3600)),
    const SizedBox(height:8),
    Text(metric=='pedal_time'?'Mejor número estimado de pedaladas en un intervalo continuo.':'Mejor potencia media absoluta en un intervalo continuo.'),
   ],
   TextFormField(controller:target,keyboardType:TextInputType.number,decoration:InputDecoration(labelText:'Objetivo (${challengeUnits[metric]})'),validator:(s)=>number(s,1,metric=='power_time'?3000:metric=='pedal_time'?5*(int.tryParse(duration.text)??0):100000)),
   TextButton.icon(onPressed:()=>pick(true),icon:const Icon(Icons.calendar_today),label:Text('Inicio: ${dayText(start)}')),
   TextButton.icon(onPressed:()=>pick(false),icon:const Icon(Icons.calendar_today),label:Text('Fin: ${dayText(end)}')),
   const Text('Participación voluntaria. El objetivo no modifica el plan de entrenamiento.'),
  ]))),
  actions:[TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancelar')),
   FilledButton(onPressed:(){if(form.currentState!.validate())Navigator.pop(context,{'title':title.text.trim(),'description':description.text.trim(),
     'metric':metric,'target':int.parse(target.text),'start':dayText(start),'end':dayText(end),
     'duration_s':timedMetric(metric)?int.parse(duration.text):null});},child:const Text('Publicar desafío'))]);
}

class ClubChallengesPage extends StatefulWidget {
 const ClubChallengesPage({super.key,required this.request});
 final PrivateRequest request;
 @override State<ClubChallengesPage> createState()=>_ClubChallengesPageState();
}
class _ClubChallengesPageState extends State<ClubChallengesPage>{
 List<dynamic> rows=[];
 int? next;
 bool busy=false;
 String? notice;
 @override void initState(){super.initState();load();}
 Future<void> load({bool more=false})async{
   if(busy)return;
   setState((){busy=true;notice=null;});
   try{
     final data=Map.from(await widget.request('challenges/?offset=${more?next??0:0}','GET',null));
     if(mounted)setState((){rows=[if(more)...rows,...(data['challenges'] as List)];next=data['next_offset'] as int?;});
   }catch(_){if(mounted)setState(()=>notice='Desafíos no disponibles. Revisa la conexión o la versión del servidor.');}
   finally{if(mounted)setState(()=>busy=false);}
 }
 Future<void> create()async{
   final data=await showDialog<Map<String,dynamic>>(context:context,builder:(_)=>const ChallengeForm());
   if(data==null||!mounted)return;
   setState(()=>busy=true);
   try{
     await widget.request('challenges/','POST',data);
   }catch(_){if(mounted)setState(()=>notice='No se pudo publicar. Revisa las fechas, el objetivo y el límite de retos propios.');return;}
   finally{if(mounted)setState(()=>busy=false);}
   if(mounted)await load();
 }
 Future<void> open(Map row)async{
   await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>ChallengeDetailPage(id:row['id'] as int,request:widget.request)));
   if(mounted)await load();
 }
 @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Desafíos del club')),
  body:ListView(padding:const EdgeInsets.all(16),children:[
   FilledButton.icon(onPressed:busy?null:create,icon:const Icon(Icons.add),label:const Text('Crear desafío')),
   OutlinedButton.icon(onPressed:busy?null:()=>load(),icon:const Icon(Icons.refresh),label:const Text('Actualizar desafíos')),
   if(busy)const LinearProgressIndicator(),
   if(notice!=null)Text(notice!),
   if(!busy&&rows.isEmpty&&notice==null)const Text('Todavía no hay desafíos.'),
   for(final row in rows)Card(child:ListTile(
    title:Text(row['title'].toString()),subtitle:Text('${metricText(row)} · ${challengeStates[row['status']]??''}\n${row['start']} — ${row['end']}\n${row['participant_count']} socios${row['joined']==true?' · Participas':''}'),
    trailing:const Icon(Icons.chevron_right),onTap:busy?null:()=>open(row))),
   if(next!=null)OutlinedButton(onPressed:busy?null:()=>load(more:true),child:const Text('Ver más desafíos')),
  ]));
}

class ChallengeDetailPage extends StatefulWidget {
 const ChallengeDetailPage({super.key,required this.id,required this.request});
 final int id;
 final PrivateRequest request;
 @override State<ChallengeDetailPage> createState()=>_ChallengeDetailPageState();
}
class _ChallengeDetailPageState extends State<ChallengeDetailPage>{
 Map? detail;
 List<dynamic> eligible=[];
 int? next;
 bool busy=false;
 String? notice;
 String get path=>'challenges/${widget.id}/';
 bool get joined=>detail?['joined']==true;
 bool get canLink=>joined&&['active','closing'].contains(detail?['status']);
 @override void initState(){super.initState();load();}
 Future<void> load()async{
   if(busy)return;
   setState((){busy=true;notice=null;});
   try{
     final response=Map.from(await widget.request(path,'GET',null));
     if(!mounted)return;
     setState(()=>detail=response);
     await fetchEligible();
   }catch(_){if(mounted)setState(()=>notice='No se pudieron consultar los registros del desafío.');}
   finally{if(mounted)setState(()=>busy=false);}
 }
 Future<void> fetchEligible({bool more=false})async{
   if(!canLink){if(mounted)setState((){eligible=[];next=null;});return;}
   final data=Map.from(await widget.request('${path}eligible/?offset=${more?next??0:0}','GET',null));
   if(mounted)setState((){eligible=[if(more)...eligible,...(data['activities'] as List)];next=data['next_offset'] as int?;});
 }
 Future<void> more()async{
   setState(()=>busy=true);
   try{await fetchEligible(more:true);}
   catch(_){if(mounted)setState(()=>notice='No se pudieron consultar más actividades.');}
   finally{if(mounted)setState(()=>busy=false);}
 }
 Future<bool> confirm(String title,String message,String action)async=>
   await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:Text(title),content:Text(message),actions:[
    TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
    FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:Text(action))]))==true;
 Future<void> mutate(String action,{int? activity})async{
   if(busy)return;
   setState((){busy=true;notice=null;});
   try{
     final data=Map.from(await widget.request(path,'POST',{'action':action,'confirm':true,if(activity!=null)'activity_id':activity}));
     if(!mounted)return;
     setState(()=>detail=data);
     await fetchEligible();
   }catch(_){if(mounted)setState(()=>notice='No se pudo completar la operación. Comprueba el plazo o la validez del registro y actualiza.');}
   finally{if(mounted)setState(()=>busy=false);}
 }
 Future<void> link(Map a)async{
   if(busy)return;
   dynamic score=a['value'];
   if(score==null){
     setState((){busy=true;notice=null;});
     try{
       final data=Map.from(await widget.request(path,'POST',{'action':'preview','confirm':true,'activity_id':a['id']}));
       score=data['value'];
     }catch(_){if(mounted)setState(()=>notice='No hay un intervalo continuo válido o no está disponible el FIT archivado.');return;}
     finally{if(mounted)setState(()=>busy=false);}
   }
   if(!mounted)return;
   if(await confirm('Compartir resultado','${a['title']}\nResultado: ${scoreText(score,detail?['unit'])}. Solo se comparte el valor de este reto y el número de registros, no tu actividad completa.','Compartir')&&mounted){
     await mutate('link',activity:a['id'] as int);
   }
 }
 @override Widget build(BuildContext context){
   final d=detail;
   return Scaffold(appBar:AppBar(title:const Text('Detalle del desafío')),body:ListView(padding:const EdgeInsets.all(16),children:[
    if(busy)const LinearProgressIndicator(),
    if(notice!=null)Text(notice!),
    if(d!=null)...[
      Text(d['title'].toString(),style:Theme.of(context).textTheme.headlineSmall),
      Text('${metricText(d)} · ${challengeStates[d['status']]??''}'),
      Text('${d['start']} — ${d['end']} · ${d['participant_count']} socios'),
      Text('Objetivo: ${d['target']} ${d['unit']}'),
      if((d['description']??'').toString().isNotEmpty)Text(d['description'].toString()),
      if(timedMetric(d['metric']))const Text('Mejor intervalo válido registrado; sensores sin equivalencia garantizada. Las pedaladas se estiman a partir de la cadencia.'),
      if(!joined&&['upcoming','active'].contains(d['status']))
        FilledButton(onPressed:busy?null:()async{if(await confirm('Aceptar desafío','Los participantes podrán ver tu apodo (o alias de socio), número de registros compartidos y resultado. Solo se publicarán los registros que elijas. Puedes retirarte.','Aceptar')&&mounted)await mutate('join');},child:const Text('Aceptar desafío')),
      if(joined)...[
        const SizedBox(height:12),
        Text('Clasificación',style:Theme.of(context).textTheme.titleLarge),
        for(final r in d['results']??[])Card(child:ListTile(
          leading:Text(r['rank']?.toString()??'—'),title:Text('${r['alias']}${r['me']==true?' (tú)':''}'),
          subtitle:Text('${r['count']} registros'),trailing:Text(scoreText(r['value'],d['unit'])))),
        const SizedBox(height:12),
        Text('Mis registros compartidos',style:Theme.of(context).textTheme.titleMedium),
        if((d['own_shared'] as List? ?? []).isEmpty)const Text('No has compartido registros todavía.'),
        for(final a in d['own_shared']??[])ListTile(title:Text(a['title'].toString()),subtitle:Text('${a['date']} · ${scoreText(a['value'],d['unit'])}'),
          trailing:IconButton(tooltip:'Retirar registro',icon:const Icon(Icons.remove_circle_outline),onPressed:busy?null:()=>mutate('unlink',activity:a['id'] as int))),
        if(canLink)...[
          Text('Mis actividades disponibles',style:Theme.of(context).textTheme.titleMedium),
          if(eligible.isEmpty)Text(timedMetric(d['metric'])?'No hay más FIT archivados disponibles en el periodo.':'No hay más actividades Garmin disponibles en el periodo.'),
          for(final a in eligible)ListTile(title:Text(a['title'].toString()),subtitle:Text('${a['date']} · ${a['value']==null?'Calcular intervalo':scoreText(a['value'],d['unit'])}'),
            trailing:TextButton(onPressed:busy?null:()=>link(a),child:const Text('Vincular'))),
          if(next!=null)OutlinedButton(onPressed:busy?null:more,child:const Text('Ver más actividades')),
        ],
        OutlinedButton(onPressed:busy?null:()async{if(await confirm('Abandonar desafío','Se retirarán tus resultados compartidos. Las actividades de tu historial se conservarán.','Abandonar')&&mounted)await mutate('leave');},child:const Text('Abandonar desafío')),
      ]else const Text('Acepta el desafío para ver los resultados de los participantes.'),
      if(d['creator']==true&&d['status']!='cancelled')TextButton(onPressed:busy?null:()async{if(await confirm('Cancelar desafío','Se cerrará el desafío y se retirarán todos los resultados compartidos. No se borrarán las actividades originales.','Cancelar desafío')&&mounted)await mutate('cancel');},child:const Text('Cancelar desafío')),
    ],
    OutlinedButton(onPressed:busy?null:load,child:const Text('Actualizar resultados')),
   ]));
 }
}
