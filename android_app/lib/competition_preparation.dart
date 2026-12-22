import 'dart:convert';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

class CompetitionPreparationPage extends StatefulWidget {
  const CompetitionPreparationPage({super.key,required this.request,required this.title});
  final String title;
  final Future<dynamic> Function(String,Map<String,dynamic>?) request;
  @override State<CompetitionPreparationPage> createState()=>_CompetitionPreparationPageState();
}

class _CompetitionPreparationPageState extends State<CompetitionPreparationPage>{
  Map<String,dynamic>? data;
  bool busy=false;
  String? error;
  String basis='declared';
  bool useTerrain=false;
  final speed=TextEditingController(),stops=TextEditingController(text:'0'),
      food=TextEditingController(),bottles=TextEditingController(),refills=TextEditingController(),
      ascent=TextEditingController(),flat=TextEditingController(),descent=TextEditingController();
  @override void initState(){super.initState();load();}
  @override void dispose(){for(final c in [speed,stops,food,bottles,refills,ascent,flat,descent]){c.dispose();}super.dispose();}
  Future<void> load([Map<String,dynamic>? body])async{
    if(busy)return;
    setState((){busy=true;error=null;});
    try{
      final r=Map<String,dynamic>.from(await widget.request(body==null?'GET':'POST',body));
      if(!mounted)return;
      setState((){
        data=r;
        final scenario=r['scenario'];
        if(body==null&&scenario is Map){
          basis=scenario['basis']?.toString()??'declared';
          speed.text=scenario['speed_kmh'].toString();
          stops.text=scenario['stop_minutes'].toString();
          final l=scenario['logistics'] as Map? ?? {};
          food.text=l['food_items']?.toString()??'';
          bottles.text=l['start_bottles']?.toString()??'';
          refills.text=l['refill_stops']?.toString()??'';
          final terrain=scenario['terrain_speeds'] as Map?;
          useTerrain=terrain!=null;
          ascent.text=terrain?['up']?.toString()??'';flat.text=terrain?['level']?.toString()??'';descent.text=terrain?['down']?.toString()??'';
        }
        if(basis=='gpx'&&r['route']==null){basis='declared';useTerrain=false;}
        if(r['competition']?['distance_km']==null&&r['route']!=null){basis='gpx';}
        if((r['route']?['grade_assessed_m'] as num? ?? 0)<=0)useTerrain=false;
      });
    }catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<bool> confirm(String title,String message)async=>(await showDialog<bool>(
    context:context,builder:(ctx)=>AlertDialog(title:Text(title),content:Text(message),actions:[
      TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
      FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Confirmar'))
    ])))==true;
  Future<void> upload()async{
    if(!await confirm('Analizar GPX','Selecciona un track GPX de hasta 2 MB. Se envía a tu servidor privado; solo conserva distancia, perfil derivado y pendientes, no el archivo ni sus coordenadas. Reemplazar el recorrido puede invalidar un escenario previo.'))return;
    if(!mounted||busy)return;
    try{
      final raw=await const MethodChannel('arroyobeers/external').invokeMethod<Uint8List>('pickGpx');
      if(!mounted||raw==null)return;
      if(raw.isEmpty||raw.length>2000000)throw const FormatException('GPX de hasta 2 MB.');
      await load({'action':'set_route','confirm':true,'gpx_base64':base64Encode(raw)});
    }catch(e){if(mounted)setState(()=>error=e.toString());}
  }
  Future<void> remove(String action,String title,String message)async{
    if(await confirm(title,message)&&mounted){
      await load({'action':action,'confirm':true});
    }
  }
  Future<void> save()async{
    final k=double.tryParse(speed.text.trim().replaceAll(',','.'));
    final t=int.tryParse(stops.text.trim());
    int? optional(TextEditingController c)=>int.tryParse(c.text.trim());
    final f=optional(food),b=optional(bottles),r=optional(refills);
    if(k==null||!k.isFinite||k<1||k>100||t==null||t<0||t>1440||
        (food.text.trim().isNotEmpty&&(f==null||f<0||f>200))||
        (bottles.text.trim().isNotEmpty&&(b==null||b<0||b>20))||
        (refills.text.trim().isNotEmpty&&(r==null||r<0||r>100))){
      setState(()=>error='Comprueba la velocidad, las paradas y los recuentos opcionales.');return;
    }
    Map<String,double>? terrain;
    if(useTerrain&&basis=='gpx'){
      double? pace(TextEditingController c)=>double.tryParse(c.text.trim().replaceAll(',','.'));
      final up=pace(ascent),level=pace(flat),down=pace(descent);
      if([up,level,down].any((v)=>v==null||!v.isFinite||v<1||v>100)){setState(()=>error='Indica las tres velocidades supuestas del terreno.');return;}
      terrain={'up':up!,'level':level!,'down':down!};
    }
    if(!await confirm('Guardar escenario','Los minutos se calculan con las velocidades medias que tú indicas, más las paradas. No es una predicción, ni una pauta de ritmo, alimentación o hidratación. Se conservará como referencia revisable antes de la carrera.'))return;
    if(!mounted)return;
    await load({'action':'save_scenario','confirm':true,'basis':basis,
      'inputs':{'speed_kmh':k,'stop_minutes':t,'food_items':f,'start_bottles':b,'refill_stops':r,'terrain_speeds':terrain}});
  }
  Widget field(TextEditingController c,String label,{bool decimal=false})=>Padding(padding:const EdgeInsets.only(bottom:10),child:TextField(
    controller:c,enabled:!busy,keyboardType:TextInputType.numberWithOptions(decimal:decimal),
    decoration:InputDecoration(labelText:label,border:const OutlineInputBorder())));
  String number(dynamic v,[int digits=1])=>v is num?v.toStringAsFixed(digits):'—';
  @override Widget build(BuildContext context){
    final r=data,route=r?['route'] as Map?,scenario=r?['scenario'] as Map?,competition=r?['competition'] as Map?;
    final result=r?['result'] as Map?;
    final grade=route?['grade_distance_m'] as Map?;
    const labels={'steep_down':'Menos de −8 %','down':'−8 a menos de −3 %','level':'−3 a menos de 3 %','up':'3 a menos de 8 %','steep_up':'8 % o más'};
    return Scaffold(appBar:AppBar(title:const Text('Preparación de competición')),body:SafeArea(child:ListView(
      padding:const EdgeInsets.all(16),children:[
        Text(widget.title,style:Theme.of(context).textTheme.headlineSmall),
        if(competition!=null)Text("${competition['date']} · ${competition['distance_km']??'—'} km declarados"),
        if(busy)const LinearProgressIndicator(),
        if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
        if(r==null&&!busy)OutlinedButton(onPressed:()=>load(),child:const Text('Reintentar')),
        if(r!=null)...[
          const SizedBox(height:12),
          Text('Recorrido',style:Theme.of(context).textTheme.titleLarge),
          FilledButton.icon(key:const ValueKey('gpx-upload'),onPressed:busy?null:upload,icon:const Icon(Icons.upload_file),label:Text(route==null?'Añadir GPX':'Sustituir GPX')),
          if(route==null)const Text('Sin recorrido adjunto. Puedes usar la distancia declarada.')
          else ...[
            Text("${number(route['horizontal_distance_km'],2)} km horizontales · ${route['segments']} segmentos GPX"),
            Text("Desnivel bruto: +${number(route['raw_elevation_gain_m'],0)} m / −${number(route['raw_elevation_loss_m'],0)} m"),
            Text("Desnivel en ventanas revisables: +${number(route['reviewed_window_gain_m'],0)} m · Cobertura de pendientes: ${number(route['grade_coverage_pct'])} %"),
            if(competition?['distance_km'] is num)Text("Diferencia con distancia declarada: ${number((route['horizontal_distance_km'] as num)-(competition!['distance_km'] as num),2)} km"),
            if((route['profile_runs'] as List? ?? []).isNotEmpty)RouteProfileChart(route:route),
            const Text('El desnivel bruto puede contener ruido. Los tramos separados no se unen y no se rellenan los huecos de altitud.'),
            if(grade!=null)for(final e in labels.entries)Row(children:[Expanded(child:Text(e.value)),Text("${number((grade[e.key] as num? ?? 0)/1000,2)} km")]),
            Text("Sin pendiente clasificada: ${number((route['grade_unknown_m'] as num? ?? 0)/1000,2)} km"),
            for(final cue in r['route_cues']??[])Text(cue.toString()),
            ExpansionTile(title:const Text('Tramos de hasta 5 km'),children:[
              for(final s in route['sections']??[])ListTile(
                title:Text("Km ${number(s['start_km'],2)} – ${number(s['end_km'],2)}"),
                subtitle:Text("Altura revisable +${number(s['up_m'],0)} m · pendiente ≥8 %: ${number((s['steep_up_m'] as num)/1000,2)} km · cobertura ${number(100*(s['assessed_m'] as num)/(s['distance_m'] as num),0)} %"))
            ]),
            OutlinedButton(onPressed:busy?null:()=>remove('remove_route','Quitar perfil GPX','Se elimina el perfil derivado activo. No se toca la competición, las actividades ni los entrenamientos.'),child:const Text('Quitar recorrido')),
          ],
          const Divider(),
          Text('Escenario de carrera',style:Theme.of(context).textTheme.titleLarge),
          if(r['stale_scenario_present']==true)const Text('El escenario guardado corresponde a otra configuración. No se usa en la planificación.'),
          if(scenario!=null)...[
            Text("Tiempo de referencia: ${number(scenario['calendar_minutes'],0)} min, con ${scenario['stop_minutes']} min de paradas."),
            Text("Velocidad supuesta: ${scenario['speed_kmh']} km/h · ${number(scenario['distance_km'],2)} km · guardado: ${scenario['saved_date']}"),
            if(scenario['terrain_components'] is Map)...[
              for(final e in (scenario['terrain_components'] as Map).entries)
                Text("${{'up':'Subida','level':'Llano','down':'Bajada','unknown':'Pendiente desconocida'}[e.key]} · ${e.value['distance_km']} km · ${e.value['moving_minutes']} min supuestos"),
            ],
            const Text('No es una predicción de tiempo. El entrenador mostrará estos minutos como referencia que debes confirmar.'),
          ],
          if(r['can_save_scenario']==true&&(competition?['distance_km']!=null||route!=null))...[
            DropdownButtonFormField<String>(initialValue:basis,key:ValueKey('basis-$basis'),decoration:const InputDecoration(labelText:'Distancia de referencia'),
              items:[if(competition?['distance_km']!=null)const DropdownMenuItem(value:'declared',child:Text('Distancia declarada')),
                     if(route!=null)const DropdownMenuItem(value:'gpx',child:Text('Distancia horizontal GPX'))],
              onChanged:busy?null:(v)=>setState((){basis=v??'declared';if(basis!='gpx')useTerrain=false;})),
            const SizedBox(height:10),
            field(speed,useTerrain&&basis=='gpx'?'Velocidad supuesta en tramos desconocidos (km/h)':'Velocidad media supuesta (km/h)',decimal:true),
            if(basis=='gpx'&&(route?['grade_assessed_m'] as num? ?? 0)>0)...[
              CheckboxListTile(value:useTerrain,onChanged:busy?null:(v)=>setState(()=>useTerrain=v==true),title:const Text('Distinguir velocidades supuestas por terreno')),
              if(useTerrain)...[field(ascent,'Velocidad supuesta en subida (km/h)',decimal:true),field(flat,'Velocidad supuesta en llano (km/h)',decimal:true),field(descent,'Velocidad supuesta en bajada (km/h)',decimal:true)],
            ],
            field(stops,'Minutos totales de parada'),
            Text('Logística personal (opcional)',style:Theme.of(context).textTheme.titleMedium),
            const Text('Anota únicamente tus propias previsiones de material y avituallamientos. No se calcula una dosis de alimento o líquido.'),
            const SizedBox(height:10),field(food,'Unidades de alimento que llevarás'),field(bottles,'Bidones al salir'),field(refills,'Paradas de reposición previstas'),
            FilledButton(key:const ValueKey('save-race-scenario'),onPressed:busy?null:save,child:const Text('Guardar escenario revisado')),
          ]else if(scenario==null)const Text('Para guardar un escenario se requiere una fecha futura y una distancia disponible.'),
          if(scenario!=null||r['stale_scenario_present']==true)
            OutlinedButton(onPressed:busy?null:()=>remove('remove_scenario','Eliminar escenario','Elimina la referencia de tiempo y logística guardada, sin tocar el plan.'),child:const Text('Eliminar escenario')),
          const Divider(),
          Text('Evaluación posterior',style:Theme.of(context).textTheme.titleLarge),
          if((r['result_candidates'] as List? ?? []).isEmpty)const Text('No hay actividades candidatas de una fecha de competición ya cerrada.'),
          for(final a in r['result_candidates']??[])ListTile(
            title:Text(a['title'].toString()),subtitle:Text("${a['distance_km']} km · ${a['minutes']} min"),
            trailing:TextButton(onPressed:busy?null:()async{
              if(await confirm('Revisar resultado','Confirma que esta actividad corresponde a la competición. La app no puede demostrar la identidad del recorrido ni si las condiciones fueron equivalentes.')&&mounted){
                await load({'action':'review_result','confirm':true,'activity_id':a['id']});
              }
            },child:const Text('Comparar'))),
          if(result!=null)...[
            Text("Temporizador registrado: ${number(result['recorded_timer_minutes'])} min · Distancia: ${number(result['recorded_distance_km'],2)} km"),
            Text("Referencia en movimiento: ${number(result['scenario_moving_minutes'])} min"),
            Text("Diferencia temporizador / supuesto en movimiento: ${number(result['difference_timer_vs_scenario_minutes'])} min"),
            const Text('El temporizador no equivale al tiempo de carrera oficial. No se verifica identidad del recorrido ni se estima mejora fisiológica.'),
          ],
        ]
      ],
    )));
  }
}

class RouteProfileChart extends StatelessWidget{
  const RouteProfileChart({super.key,required this.route});
  final Map route;
  @override Widget build(BuildContext context)=>Padding(padding:const EdgeInsets.symmetric(vertical:12),child:Column(
    crossAxisAlignment:CrossAxisAlignment.start,children:[
      const Text('Perfil de altitud revisable (m)'),
      Semantics(label:'Perfil de altitud por distancia. Los huecos no se unen.',child:SizedBox(height:150,width:double.infinity,
        child:CustomPaint(painter:_RoutePainter(route,Theme.of(context).colorScheme)))),
      Text("0 km – ${route['horizontal_distance_km']} km",style:Theme.of(context).textTheme.bodySmall),
    ]));
}
class _RoutePainter extends CustomPainter{
  _RoutePainter(this.route,this.colors);
  final Map route;
  final ColorScheme colors;
  @override void paint(Canvas canvas,Size size){
    final runs=route['profile_runs'] as List? ?? [];
    final pts=[for(final run in runs)for(final p in run as List)p as List];
    if(pts.isEmpty)return;
    final maxX=(route['horizontal_distance_km'] as num).toDouble();
    if(maxX<=0)return;
    final ys=pts.map((p)=>(p[1] as num).toDouble());
    final minY=ys.reduce(math.min),maxY=ys.reduce(math.max),range=math.max(maxY-minY,1.0);
    const left=8.0,top=12.0,bottom=12.0;
    final w=size.width-2*left,h=size.height-top-bottom;
    if(w<=0||h<=0)return;
    final axis=Paint()..color=colors.outlineVariant..strokeWidth=1;
    for(final f in [0.0,.5,1.0])canvas.drawLine(Offset(left,top+h*f),Offset(left+w,top+h*f),axis);
    final line=Paint()..color=colors.primary..strokeWidth=2..style=PaintingStyle.stroke;
    for(final run in runs){
      final path=Path();bool first=true;
      for(final p in run){
        final x=left+w*((p[0] as num).toDouble()/maxX).clamp(0.0,1.0).toDouble();
        final y=top+h*(1-((p[1] as num).toDouble()-minY)/range);
        if(first){path.moveTo(x,y);first=false;}else{path.lineTo(x,y);}
      }
      canvas.drawPath(path,line);
    }
    final tp=TextPainter(text:TextSpan(text:'${maxY.round()} m',style:TextStyle(fontSize:11,color:colors.onSurface)),textDirection:TextDirection.ltr)..layout();
    tp.paint(canvas,Offset(left,0));
    final low=TextPainter(text:TextSpan(text:'${minY.round()} m',style:TextStyle(fontSize:11,color:colors.onSurface)),textDirection:TextDirection.ltr)..layout();
    low.paint(canvas,Offset(left,size.height-12));
  }
  @override bool shouldRepaint(covariant _RoutePainter oldDelegate)=>oldDelegate.route!=route||oldDelegate.colors!=colors;
}
