import 'package:flutter/material.dart';
import 'advanced_performance.dart';

const wellbeingLabels={'sleep':'Sueño','legs':'Piernas','stress':'Estrés','motivation':'Motivación'};
const wellbeingAnchors={'sleep':'1 Muy malo · 5 Muy bueno','legs':'1 Muy fatigadas · 5 Muy frescas','stress':'1 Muy alto · 5 Muy bajo','motivation':'1 Muy baja · 5 Muy alta'};

Map? todayCheckIn(Map data){
  for(final row in data['records']??[]){
    if(row['date']==data['today'])return Map.from(row);
  }
  return null;
}

Future<Map<String,dynamic>?> wellbeingDialog(BuildContext context,Map data) async {
  final today=todayCheckIn(data);
  final fields=<String,int?>{for(final key in wellbeingLabels.keys) key:today?[key] as int?};
  return showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,refresh)=>AlertDialog(
    title:const Text('¿Cómo te encuentras hoy?'),
    content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text('Registro privado · ${shortDate(data['today'])}'),
      const SizedBox(height:8),
      const Text('Responde solo a lo que quieras valorar. 5 representa la percepción más favorable.'),
      for(final key in wellbeingLabels.keys)...[
        const SizedBox(height:14),
        DropdownButtonFormField<int>(key:ValueKey('wellbeing-$key'),initialValue:fields[key]??0,isExpanded:true,
          decoration:InputDecoration(labelText:wellbeingLabels[key],border:const OutlineInputBorder()),
          items:[const DropdownMenuItem(value:0,child:Text('Sin responder')),for(var i=1;i<=5;i++)DropdownMenuItem(value:i,child:Text('$i'))],
          onChanged:(v)=>refresh(()=>fields[key]=v==0?null:v)),
        Text(wellbeingAnchors[key]!,style:Theme.of(ctx).textTheme.bodySmall),
      ],
      const SizedBox(height:12),
      const Text('No es una evaluación médica ni mide la recuperación fisiológica.'),
    ])),
    actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancelar')),
      FilledButton(onPressed:fields.values.every((v)=>v==null)?null:()=>Navigator.pop(ctx,{'date':data['today'],...fields}),child:const Text('Guardar sensaciones'))],
  )));
}

class WellbeingCard extends StatelessWidget{
  const WellbeingCard({super.key,required this.data,this.onEdit,this.onDelete,this.onCoach});
  final Map data;
  final VoidCallback? onEdit,onCoach;
  final ValueChanged<String>? onDelete;
  @override Widget build(BuildContext context){
    final today=todayCheckIn(data);
    final rows=List<Map>.from(data['records']??[]);
    final theme=Theme.of(context);
    return Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Row(children:[Icon(Icons.self_improvement,color:theme.colorScheme.primary),const SizedBox(width:8),Expanded(child:Text('Mis sensaciones',style:theme.textTheme.titleLarge))]),
      const SizedBox(height:8),
      if(today==null)const Text('Aún no has registrado tus sensaciones de hoy.')
      else Wrap(spacing:8,runSpacing:4,children:[
        for(final key in wellbeingLabels.keys)Chip(label:Text('${wellbeingLabels[key]}: ${today[key]??'—'}/5')),
      ]),
      const SizedBox(height:8),
      FilledButton.tonalIcon(onPressed:onEdit,icon:const Icon(Icons.edit_note),label:Text(today==null?'Registrar sensaciones':'Editar sensaciones de hoy')),
      ExpansionTile(
        tilePadding:EdgeInsets.zero,title:Text('Historial (últimos 28 días · ${rows.length} registros)'),
        children:[
          const Text('5: percepción más favorable. —: sin responder.'),
          for(final row in rows)ListTile(contentPadding:EdgeInsets.zero,dense:true,
            title:Text(shortDate(row['date'])),
            subtitle:Text(wellbeingLabels.keys.map((k)=>'${wellbeingLabels[k]} ${row[k]??'—'}').join(' · ')),
            trailing:IconButton(tooltip:'Eliminar registro',onPressed:onDelete==null?null:()=>onDelete!(row['date'] as String),icon:const Icon(Icons.delete_outline))),
          TextButton(onPressed:onDelete==null?null:()=>onDelete!('all'),child:const Text('Borrar todo mi diario')),
        ]),
      OutlinedButton.icon(onPressed:onCoach,icon:const Icon(Icons.chat_outlined),label:const Text('Consultar recuperación')),
      const Text('Datos voluntarios y privados; se comparten con el entrenador solo al seleccionarlos en la consulta.',style:TextStyle(fontSize:12)),
    ])));
  }
}
