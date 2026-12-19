import 'package:flutter/material.dart';
import 'steps.dart';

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
  bool history=false,ready=false,busy=false;
  Map<String,dynamic>? proposal;
  String? error;
  Future<void> generate() async {
    setState((){busy=true;proposal=null;error=null;});
    try {
      final result=await widget.request({'history_confirmed':history,'ready':ready,'confirm':false});
      if(mounted)setState(()=>proposal=result);
    } catch(e) {
      if(mounted)setState(()=>error=e.toString());
    } finally {
      if(mounted)setState(()=>busy=false);
    }
  }
  Future<void> save() async {
    final approved=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Guardar propuesta'),
      content:const Text('Se añadirán únicamente las sesiones nuevas de la propuesta revisada. Las sesiones existentes no se modificarán.'),
      actions:[
        TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Confirmar')),
      ],
    ));
    if(approved!=true||!mounted)return;
    setState((){busy=true;error=null;});
    try {
      final result=await widget.request({'history_confirmed':history,'ready':ready,'confirm':true,'plan':proposal!['plan']});
      if(mounted){
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text('Sesiones añadidas: ${result['created']}')));
        if(widget.onSaved!=null){widget.onSaved!();}else{Navigator.pop(context,true);}
      }
    } catch(e) {
      if(mounted)setState((){error=e.toString();proposal=null;});
    } finally {
      if(mounted)setState(()=>busy=false);
    }
  }
  @override Widget build(BuildContext context){
    final p=proposal;
    final setup=widget.setup;
    final children=<Widget>[
        if(widget.embedded)Text('Entrenador',style:Theme.of(context).textTheme.headlineMedium),
        Text('Planificar la próxima semana',style:Theme.of(context).textTheme.headlineSmall),
        const SizedBox(height:8),
        const Text('El servidor genera sesiones mediante reglas de ciclismo. Revisa siempre la propuesta. No sustituye a un entrenador o profesional sanitario.'),
        if(widget.demo)
          const Text('Disponible con tu cuenta y tu historial real; la demostración no genera planes.')
        else ...[
          if(setup!=null)Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
            Text(setup['ready']==true?'Disponibilidad configurada':'Falta configurar la disponibilidad',style:Theme.of(context).textTheme.titleMedium),
            Text("Tiempo semanal: ${setup['weekly_minutes']} min"),
            for(final day in setup['days']??[])Text("${day['day']}: ${day['rest']==true?'Descanso':day['minutes']==null?'Sin indicar':'${day['minutes']} min'}"),
            for(final reason in setup['missing']??[])Text(reason.toString(),style:TextStyle(color:Theme.of(context).colorScheme.error)),
            const Text('El peso, FTP y umbrales son opcionales; sin referencias válidas se utilizan sensaciones.'),
            if(widget.onEditProfile!=null)OutlinedButton.icon(onPressed:busy?null:widget.onEditProfile,icon:const Icon(Icons.edit),label:const Text('Configurar usuario')),
          ]))),
          CheckboxListTile(key:const ValueKey('local-history'),contentPadding:EdgeInsets.zero,
            title:const Text('Mis actividades de las últimas dos semanas representan mi entrenamiento real.'),
            value:history,onChanged:busy?null:(v)=>setState((){history=v??false;proposal=null;error=null;})),
          CheckboxListTile(key:const ValueKey('local-ready'),contentPadding:EdgeInsets.zero,
            title:const Text('No tengo dolor, enfermedad ni síntomas que desaconsejen entrenar.'),
            value:ready,onChanged:busy?null:(v)=>setState((){ready=v??false;proposal=null;error=null;})),
          FilledButton.icon(key:const ValueKey('local-generate'),onPressed:busy||!ready||!history||(widget.embedded&&setup?['ready']!=true)?null:generate,icon:const Icon(Icons.auto_awesome),label:const Text('Generar próxima semana')),
        ],
        if(busy)const LinearProgressIndicator(),
        if(error!=null)Padding(padding:const EdgeInsets.symmetric(vertical:12),child:Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error))),
        if(p!=null)...[
          const SizedBox(height:16),
          Text('${p['start']} — ${p['end']}',style:Theme.of(context).textTheme.titleLarge),
          Text(p['status']=='preview'?'Propuesta sin guardar':'No se puede generar una propuesta'),
          if(p['budget_minutes']!=null)Text("Tope: ${p['budget_minutes']} min · Ya previstos: ${p['existing_minutes']} min · Nuevos: ${p['minutes']} min"),
          for(final reason in p['reasons']??[])Padding(padding:const EdgeInsets.only(top:6),child:Text('• $reason')),
          const SizedBox(height:12),
          for(final session in p['sessions']??[])Card(child:ExpansionTile(
            title:Text("${session['date']} · ${session['title']}"),
            subtitle:Text("${session['minutes']} min"),
            childrenPadding:const EdgeInsets.all(12),
            expandedCrossAxisAlignment:CrossAxisAlignment.start,
            children:[
              Text(session['description'].toString()),
              for(final step in session['steps']??[])Text(describeStep(step)),
            ],
          )),
          if(p['status']=='preview')
            FilledButton.icon(key:const ValueKey('local-save'),onPressed:busy?null:save,icon:const Icon(Icons.event_available),label:const Text('Añadir propuesta al calendario')),
          ExpansionTile(title:const Text('Fundamento científico y límites'),children:[
            Padding(padding:const EdgeInsets.all(8),child:Text(p['notice'].toString())),
            for(final e in p['evidence']??[])ListTile(title:Text(e['title'].toString()),subtitle:SelectableText("${e['summary']}\n${e['url']}")),
          ]),
        ],
      ];
    if(widget.embedded)return Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:children);
    return Scaffold(appBar:AppBar(title:const Text('Entrenador autónomo')),
      body:SafeArea(child:ListView(padding:const EdgeInsets.all(16),children:children)));
  }
}
