import 'package:flutter/material.dart';

/// The candidate identity is explicit user review, never sample attribution.
class SensorReviewPage extends StatefulWidget {
  const SensorReviewPage({super.key,required this.request});
  final Future<dynamic> Function(String,Map<String,dynamic>?) request;
  @override State<SensorReviewPage> createState()=>_SensorReviewPageState();
}
class _SensorReviewPageState extends State<SensorReviewPage>{
  Map? data;
  bool busy=true;
  String? error;
  @override void initState(){super.initState();load();}
  Future<void> load([Map<String,dynamic>? body])async{
    setState((){busy=true;error=null;});
    try{
      final r=await widget.request(body==null?'GET':'POST',body);
      if(mounted)setState(()=>data=r as Map);
    }catch(_){if(mounted)setState(()=>error='No se pudo consultar o guardar la revisión.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> identify(Map c,String channel)async{
    String label='',type=channel=='power'?'power_meter':'chest';
    bool confirmed=false;
    final options=channel=='power'?{'power_meter':'Potenciómetro','trainer':'Rodillo','unknown':'Desconocido'}:{'chest':'Banda de pecho','optical':'Sensor óptico','unknown':'Desconocido'};
    final body=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,refresh)=>AlertDialog(
      title:Text('Identificar ${c['alias']}'),
      content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
        TextField(maxLength:80,decoration:const InputDecoration(labelText:'Nombre del dispositivo'),onChanged:(v)=>refresh(()=>label=v)),
        DropdownButtonFormField<String>(initialValue:type,items:[for(final e in options.entries)DropdownMenuItem(value:e.key,child:Text(e.value))],onChanged:(v)=>refresh(()=>type=v??type)),
        CheckboxListTile(value:confirmed,onChanged:(v)=>refresh(()=>confirmed=v==true),title:const Text('He revisado el dispositivo usado en esta actividad.'))
      ])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancelar')),
      FilledButton(onPressed:confirmed&&label.trim().isNotEmpty?()=>Navigator.pop(ctx,{'alias':c['alias'],'label':label.trim(),'device_type':type,'confirm':true}):null,child:const Text('Confirmar'))],
    )));
    if(mounted&&body!=null)await load(body);
  }
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Sensores de la actividad')),body:ListView(padding:const EdgeInsets.all(16),children:[
    const Text('Los metadatos identifican posibles dispositivos; no garantizan la procedencia de las muestras ni una calibración común.'),
    if(busy)const LinearProgressIndicator(),
    if(error!=null)Text(error!),
    if(data?['status']=='not_archived')const Text('No hay serie FIT archivada. No se volverá a descargar automáticamente.'),
    if(data?['status']=='review_pending')const Text('El análisis local de esta actividad aún no está disponible.'),
    for(final channel in (data?['channels'] as List? ?? const []))...[
      Text(channel['channel']=='power'?'Potencia':'Pulso',style:Theme.of(context).textTheme.titleLarge),
      if((channel['candidates'] as List).isEmpty)const Text('Sin candidato identificado.'),
      if(channel['status']!='single_candidate')const Text('Identificación ambigua o incompleta.'),
      for(final c in channel['candidates']) ListTile(title:Text((c['label']??c['alias']).toString()),subtitle:Text(c['label']==null?'Pendiente de revisión':'Identidad declarada por ti'),
        trailing:c['can_review']==true?TextButton(onPressed:busy?null:()=>identify(c as Map,channel['channel'] as String),child:const Text('Identificar')):null),
    ],
    TextButton(onPressed:busy?null:()=>load(),child:const Text('Actualizar estado'))
  ]));
}
