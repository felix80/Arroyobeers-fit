import 'package:flutter/material.dart';

const disciplines={'mtb':'MTB','road':'Carretera','gravel':'Gravel','other':'Otra'};
const priorities={'A':'Principal','B':'Secundaria','C':'Preparación'};
const weekdays=['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'];

Future<Map<String,dynamic>?> athleteDialog(BuildContext context,Map data,String kind) =>
  showDialog<Map<String,dynamic>>(context:context,builder:(_)=>AthleteDialog(data:data,kind:kind));

class AthleteDialog extends StatefulWidget {
  final Map data;
  final String kind;
  const AthleteDialog({super.key,required this.data,required this.kind});
  @override State<AthleteDialog> createState()=>_AthleteDialogState();
}
class _AthleteDialogState extends State<AthleteDialog> {
  final form=GlobalKey<FormState>();
  final controllers=<String,TextEditingController>{};
  late final Map<String,dynamic> values;
  late final Set<int> rest;
  @override void initState(){
    super.initState();
    values=Map<String,dynamic>.from(widget.data);
    rest=Set<int>.from(values['rest_days']??[]);
    if(widget.kind=='competition'){
      values['date']??=DateTime.now().toIso8601String().substring(0,10);
      values['discipline']??='mtb';values['priority']??='B';
    }
    if(widget.kind=='season'){
      values['start']??=DateTime.now().toIso8601String().substring(0,10);values['end']??=values['start'];values['focus']??='base';
    }
    if(widget.kind=='profile'){
      values['experience']??='unknown';values['intensity_preference']??='unknown';
      final limits=Map.from(values['daily_limits']??{});
      for(var i=0;i<7;i++){values['day$i']=limits['$i'];}
    }
  }
  @override void dispose(){for(final c in controllers.values){c.dispose();}super.dispose();}
  TextEditingController controller(String key)=>controllers.putIfAbsent(key,()=>TextEditingController(text:values[key]?.toString()??''));
  Widget input(String key,String label,{bool mandatory=false,bool integer=false,bool decimal=false,int? maxLength, bool disabled=false})=>Padding(
    padding:const EdgeInsets.only(bottom:10),child:TextFormField(
      controller:controller(key),enabled:!disabled,
      keyboardType:integer?TextInputType.number:decimal?const TextInputType.numberWithOptions(decimal:true):TextInputType.text,
      maxLength:maxLength,decoration:InputDecoration(labelText:label,border:const OutlineInputBorder()),
      validator:(s){
        if(disabled)return null;
        final t=(s??'').trim();
        if(t.isEmpty)return mandatory?'Campo obligatorio':null;
        if(integer&&int.tryParse(t)==null)return 'Introduce un entero';
        if(key.startsWith('day')&&((int.tryParse(t)??-1)<0||(int.tryParse(t)??361)>360))return 'Entre 0 y 360 minutos';
        if(decimal){final n=double.tryParse(t.replaceAll(',','.'));if(n==null||!n.isFinite)return 'Introduce un número válido';if(key=='weekly_hours'&&(n<0||n>40))return 'Entre 0 y 40 horas';}
        if(['date','start','end'].contains(key)&&(!RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(t)||DateTime.tryParse(t)?.toIso8601String().substring(0,10)!=t))return 'Fecha AAAA-MM-DD válida';
        return null;
      },
      onSaved:(s){
        if(disabled)return;
        final t=(s??'').trim();
        values[key]=integer?(t.isEmpty?null:int.parse(t)):decimal?(t.isEmpty?null:t.replaceAll(',','.')):t;
      },
    ));
  Widget select(String key,String label,Map<String,String> options)=>Padding(padding:const EdgeInsets.only(bottom:10),child:
    DropdownButtonFormField<String>(initialValue:values[key] as String?,isExpanded:true,decoration:InputDecoration(labelText:label,border:const OutlineInputBorder()),
      items:[for(final e in options.entries)DropdownMenuItem(value:e.key,child:Text(e.value))],
      onChanged:(v)=>setState(()=>values[key]=v)));
  Widget sensor(String key,String label)=>Padding(padding:const EdgeInsets.only(bottom:10),child:
    DropdownButtonFormField<String>(initialValue:values[key]==null?'unknown':values[key]==true?'yes':'no',isExpanded:true,decoration:InputDecoration(labelText:label,border:const OutlineInputBorder()),
      items:const [DropdownMenuItem(value:'unknown',child:Text('Sin indicar')),DropdownMenuItem(value:'yes',child:Text('Sí')),DropdownMenuItem(value:'no',child:Text('No'))],
      onChanged:(v)=>setState(()=>values[key]=v=='unknown'?null:v=='yes')));
  void save(){
    if(!form.currentState!.validate())return;
    form.currentState!.save();
    if(widget.kind=='profile'){
      final limits=<String,int>{};
      for(var i=0;i<7;i++){
        final value=values.remove('day$i');
        if(!rest.contains(i)&&value is int)limits['$i']=value;
      }
      values['rest_days']=rest.toList()..sort();values['daily_limits']=limits;
      Navigator.pop(context,{for(final key in ['ftp','weekly_hours','goals','availability','age','weight_kg','experience','has_power','has_hr','has_trainer','intensity_preference','max_hr','resting_hr','rest_days','daily_limits'])key:values[key]});
    }else if(widget.kind=='season'){
      Navigator.pop(context,{for(final key in ['title','start','end','focus','weekly_minutes','notes'])key:values[key]});
    }else if(widget.kind=='competition'){
      Navigator.pop(context,{for(final key in ['title','date','discipline','distance_km','elevation_m','priority','notes'])key:values[key]});
    }else{
      Navigator.pop(context,{for(final key in ['actual_minutes','rpe','feedback'])key:values[key]});
    }
  }
  @override Widget build(BuildContext context)=>AlertDialog(
    title:Text(widget.kind=='profile'?'Perfil deportivo':widget.kind=='competition'?'Competición personal':widget.kind=='season'?'Bloque de temporada':'Sensaciones de la sesión'),
    content:SingleChildScrollView(child:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
      if(widget.kind=='profile')...[
        Text('Disponibilidad de entrenamiento',style:Theme.of(context).textTheme.titleMedium),
        const Text('Para generar un plan, indica las horas semanales y al menos un día con 20 minutos o más. Los días vacíos o de descanso no se programan.'),
        const SizedBox(height:12),input('weekly_hours','Horas semanales',decimal:true,mandatory:true),
        const Text('Días de descanso'),Wrap(spacing:4,children:[for(var i=0;i<7;i++)FilterChip(label:Text(weekdays[i].substring(0,2)),selected:rest.contains(i),onSelected:(v)=>setState((){if(v){rest.add(i);}else{rest.remove(i);}}))]),
        const SizedBox(height:8),const Text('Máximo de minutos por día'),
        for(var i=0;i<7;i++)input('day$i','${weekdays[i]} (min)',integer:true,disabled:rest.contains(i)),
        const Divider(),
        Text('Datos deportivos (opcionales)',style:Theme.of(context).textTheme.titleMedium),
        const Text('Los valores desconocidos pueden quedar vacíos. El FTP histórico y los umbrales se registran desde Rendimiento.'),
        const SizedBox(height:12),input('age','Edad (opcional, adultos)',integer:true),input('weight_kg','Peso kg (opcional)',decimal:true),
        select('experience','Experiencia',{'unknown':'Sin indicar','beginner':'Inicial','intermediate':'Intermedia','advanced':'Avanzada'}),
        input('ftp','FTP del perfil (W, opcional)',integer:true),input('max_hr','FC máxima conocida (ppm)',integer:true),input('resting_hr','FC en reposo conocida (ppm)',integer:true),
        sensor('has_power','Medición de potencia'),sensor('has_hr','Pulsómetro'),sensor('has_trainer','Rodillo'),
        select('intensity_preference','Prefiero entrenar por',{'unknown':'Sin indicar','power':'Potencia','heart_rate':'Pulso','rpe':'Sensaciones (RPE)'}),
        input('goals','Objetivos',maxLength:4000),input('availability','Otras limitaciones (texto)',maxLength:2000),
      ]else if(widget.kind=='season')...[
        input('title','Nombre',mandatory:true,maxLength:150),input('start','Inicio AAAA-MM-DD',mandatory:true),input('end','Fin AAAA-MM-DD',mandatory:true),
        select('focus','Objetivo del bloque',{'base':'Base','build':'Desarrollo','specific':'Específico','taper':'Puesta a punto','recovery':'Recuperación','other':'Otro'}),input('weekly_minutes','Minutos semanales orientativos',integer:true),input('notes','Notas',maxLength:1000),
      ]else if(widget.kind=='competition')...[
        input('title','Nombre',mandatory:true,maxLength:150),input('date','Fecha AAAA-MM-DD',mandatory:true),
        select('discipline','Modalidad',disciplines),input('distance_km','Distancia km',decimal:true),input('elevation_m','Desnivel positivo m',integer:true),
        select('priority','Prioridad',priorities),input('notes','Notas para ti',maxLength:1000),
      ]else...[
        const Text('Datos declarados por ti; no se vinculan automáticamente con una actividad Garmin.'),
        const SizedBox(height:12),input('actual_minutes','Minutos realizados',integer:true),input('rpe','Esfuerzo percibido 0–10',integer:true),input('feedback','Sensaciones y comentarios',maxLength:1000),
      ],
    ]))),
    actions:[TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancelar')),FilledButton(onPressed:save,child:const Text('Guardar'))],
  );
}
