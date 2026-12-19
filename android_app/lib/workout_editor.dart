import 'package:flutter/material.dart';
import 'calendar.dart';
import 'steps.dart';

class WorkoutEditor extends StatefulWidget {
  const WorkoutEditor({super.key,required this.workout});
  final Map workout;
  @override State<WorkoutEditor> createState()=>_WorkoutEditorState();
}
class _WorkoutEditorState extends State<WorkoutEditor>{
  late final TextEditingController title,minutes,description,date;
  late List<Map<String,dynamic>> steps;
  String? error;
  bool get linked=>widget.workout['linked_activity']!=null;
  @override void initState(){
    super.initState();
    final w=widget.workout;
    title=TextEditingController(text:w['title'].toString());
    minutes=TextEditingController(text:w['minutes'].toString());
    description=TextEditingController(text:w['description']?.toString()??'');
    date=TextEditingController(text:w['date'].toString());
    steps=[for(final step in w['steps']??[])Map<String,dynamic>.from(step)];
  }
  @override void dispose(){
    for(final c in [title,minutes,description,date]){c.dispose();}
    super.dispose();
  }
  int? get duration{
    final n=int.tryParse(minutes.text.trim());
    return n!=null&&n>=1&&n<=1440?n:null;
  }
  Future<void> changeSteps()async{
    final n=duration;
    if(n==null){setState(()=>error='Introduce una duración entre 1 y 1440 minutos.');return;}
    final result=await showDialog<List<Map<String,dynamic>>>(context:context,
      builder:(_)=>StepEditor(workout:{'minutes':n,'steps':steps}));
    if(result!=null&&mounted)setState((){steps=result;error=null;});
  }
  void save(){
    final parsed=DateTime.tryParse(date.text.trim());
    final n=duration;
    if(title.text.trim().isEmpty||title.text.trim().length>150||description.text.length>4000||
      parsed==null||isoDay(parsed)!=date.text.trim()||n==null){
      setState(()=>error='Comprueba título, fecha AAAA-MM-DD y duración (1–1440 min).');return;
    }
    if(steps.isNotEmpty&&steps.fold<int>(0,(sum,s)=>sum+(s['seconds'] as int))!=n*60){
      setState(()=>error='Ajusta los pasos para que coincidan con la duración.');return;
    }
    Navigator.pop(context,{'title':title.text.trim(),'date':date.text.trim(),'minutes':n,'description':description.text,'steps':steps});
  }
  @override Widget build(BuildContext context)=>AlertDialog(
    title:const Text('Editar entrenamiento'),
    content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
      TextField(controller:title,decoration:const InputDecoration(labelText:'Título')),
      TextField(controller:date,readOnly:linked,decoration:const InputDecoration(labelText:'Fecha AAAA-MM-DD')),
      if(linked)const Text('La fecha no se puede cambiar mientras exista una actividad vinculada.'),
      TextField(controller:minutes,keyboardType:TextInputType.number,decoration:const InputDecoration(labelText:'Minutos')),
      TextField(controller:description,maxLines:3,decoration:const InputDecoration(labelText:'Descripción')),
      const SizedBox(height:8),
      Text('${steps.length} pasos definidos'),
      for(final step in steps)Text(describeStep(step)),
      OutlinedButton(onPressed:changeSteps,child:const Text('Editar pasos')),
      if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
    ])),
    actions:[TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancelar')),
      FilledButton(onPressed:save,child:const Text('Guardar cambios'))],
  );
}
