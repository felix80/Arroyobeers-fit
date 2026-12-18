import 'package:flutter/material.dart';

const intensities={'warmup':'Calentamiento','active':'Activo','interval':'Intervalo','recovery':'Recuperación','rest':'Descanso','cooldown':'Vuelta a la calma'};
const targets={'open':'Libre / RPE','power':'Potencia (W)','heart_rate':'Pulso (ppm)'};
String describeStep(Map s)=>"${s['seconds']} s · ${intensities[s['intensity']]} · ${targets[s['target']]}${s['target']=='open'?'':' ${s['low']}–${s['high']}'}";

class StepEditor extends StatefulWidget {
  final Map workout;
  const StepEditor({super.key,required this.workout});
  @override State<StepEditor> createState()=>_StepEditorState();
}
class _StepEditorState extends State<StepEditor>{
  late List<Map<String,dynamic>> steps;
  int get total=>steps.fold(0,(sum,s)=>sum+(s['seconds'] as int));
  int get requiredSeconds=>(widget.workout['minutes'] as int)*60;
  @override void initState(){super.initState();steps=[for(final s in widget.workout['steps']??[])Map<String,dynamic>.from(s)];}
  Future<void> edit([int? index])async{
    final result=await showDialog<Map<String,dynamic>>(context:context,builder:(_)=>StepForm(initial:index==null?null:steps[index]));
    if(result!=null&&mounted)setState((){if(index==null){steps.add(result);}else{steps[index]=result;}});
  }
  @override Widget build(BuildContext context)=>AlertDialog(
    title:const Text('Pasos del entrenamiento'),
    content:SizedBox(width:360,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text('Total: ${total~/60} min ${total%60} s / ${requiredSeconds~/60} min'),
      const Text('Indica objetivos personales confirmados. Si no los conoces, usa Libre / RPE y describe el esfuerzo en la sesión. No es una recomendación automática.'),
      if(steps.isEmpty)const Text('Sin pasos: no se podrá exportar a FIT.'),
      for(var i=0;i<steps.length;i++)Card(child:Column(children:[
        ListTile(title:Text('${i+1}. ${describeStep(steps[i])}'),onTap:()=>edit(i)),
        Row(mainAxisAlignment:MainAxisAlignment.end,children:[
          IconButton(tooltip:'Subir paso',onPressed:i==0?null:()=>setState((){final row=steps.removeAt(i);steps.insert(i-1,row);}),icon:const Icon(Icons.arrow_upward)),
          IconButton(tooltip:'Bajar paso',onPressed:i==steps.length-1?null:()=>setState((){final row=steps.removeAt(i);steps.insert(i+1,row);}),icon:const Icon(Icons.arrow_downward)),
          IconButton(tooltip:'Eliminar paso',onPressed:()=>setState(()=>steps.removeAt(i)),icon:const Icon(Icons.delete_outline)),
        ]),
      ])),
      OutlinedButton.icon(onPressed:steps.length>=50?null:()=>edit(),icon:const Icon(Icons.add),label:const Text('Añadir paso')),
      if(steps.isNotEmpty&&total!=requiredSeconds)const Text('La suma de todos los pasos debe coincidir con la duración prevista.'),
    ]))),
    actions:[TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancelar')),FilledButton(onPressed:steps.isEmpty||total==requiredSeconds?()=>Navigator.pop(context,steps):null,child:const Text('Guardar pasos'))],
  );
}
class StepForm extends StatefulWidget {
  final Map<String,dynamic>? initial;
  const StepForm({super.key,this.initial});
  @override State<StepForm> createState()=>_StepFormState();
}
class _StepFormState extends State<StepForm>{
  late final TextEditingController seconds,low,high;
  late String target,intensity;
  String? error;
  @override void initState(){
    super.initState();
    final s=widget.initial??{};
    seconds=TextEditingController(text:'${s['seconds']??''}');
    low=TextEditingController(text:'${s['low']??''}');
    high=TextEditingController(text:'${s['high']??''}');
    target=s['target']??'open';intensity=s['intensity']??'active';
  }
  @override void dispose(){seconds.dispose();low.dispose();high.dispose();super.dispose();}
  void save(){
    final duration=int.tryParse(seconds.text),min=int.tryParse(low.text),max=int.tryParse(high.text);
    final lower=target=='power'?1:30,upper=target=='power'?2000:240;
    if(duration==null||duration<1||duration>86400||(target!='open'&&(min==null||max==null||min<lower||max>upper||min>max))){
      setState(()=>error='Comprueba duración y límites del objetivo.');return;
    }
    Navigator.pop(context,{'seconds':duration,'target':target,'intensity':intensity,'low':target=='open'?null:min,'high':target=='open'?null:max});
  }
  Widget number(TextEditingController c,String label)=>TextField(controller:c,keyboardType:TextInputType.number,decoration:InputDecoration(labelText:label));
  @override Widget build(BuildContext context)=>AlertDialog(title:const Text('Configurar paso'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
    number(seconds,'Duración (segundos)'),
    DropdownButtonFormField<String>(initialValue:intensity,decoration:const InputDecoration(labelText:'Tipo de paso'),items:[for(final v in intensities.entries)DropdownMenuItem(value:v.key,child:Text(v.value))],onChanged:(v)=>setState(()=>intensity=v!)),
    DropdownButtonFormField<String>(initialValue:target,decoration:const InputDecoration(labelText:'Objetivo'),items:[for(final v in targets.entries)DropdownMenuItem(value:v.key,child:Text(v.value))],onChanged:(v)=>setState(()=>target=v!)),
    if(target!='open')...[number(low,'Mínimo'),number(high,'Máximo')],
    if(error!=null)Text(error!),
  ])),actions:[TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancelar')),FilledButton(onPressed:save,child:const Text('Aceptar paso'))]);
}
