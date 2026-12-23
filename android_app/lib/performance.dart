import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'advanced_performance.dart';
import 'training_focus.dart';

String display(dynamic value) => value == null ? '—' : value.toString();

class PerformancePanel extends StatelessWidget {
  const PerformancePanel({super.key, required this.data, required this.days,
    required this.onPeriod, required this.onFtp, required this.onHr, required this.onBack});
  final Map<String,dynamic> data;
  final int days;
  final ValueChanged<int>? onPeriod;
  final VoidCallback? onFtp;
  final VoidCallback? onHr;
  final VoidCallback onBack;

  Widget section(String title, List<Widget> children) => Card(
    child: Padding(padding: const EdgeInsets.all(16), child: Column(
      crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(title, style: const TextStyle(fontSize: 18,fontWeight: FontWeight.w600)),
        const SizedBox(height:12), ...children,
      ])));
  Widget metric(String name,dynamic value) => Expanded(child: Column(
    crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(name),Text(display(value),style:const TextStyle(fontSize:22,fontWeight:FontWeight.w600)),
    ]));
  Widget summary(String label,Map values)=>Padding(padding:const EdgeInsets.only(bottom:16),child:Column(
    crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text(label,style:const TextStyle(fontWeight:FontWeight.bold)),
      Text('${values['activities']??0} sesiones · ${((values['minutes']??0)/60).toStringAsFixed(1)} h · ${values['distance_km']??0} km'),
      Text('TSS: ${display(values['tss_known'])} · Cobertura ${values['tss_coverage']??0}/${values['activities']??0}'),
    ]));
  @override Widget build(BuildContext context) {
    final trend=List<Map>.from(data['trend']??[]);
    final last=trend.isEmpty?<String,dynamic>{}:trend.last;
    final load=data['load']??{};
    final zones=List<Map>.from(data['zones']??[]);
    final history=List<Map>.from(data['ftp_history']??[]);
    final records=List<Map>.from(data['activities']??[]);
    final advanced=Map.from(data['advanced']??{});
    final curve=List<Map>.from(advanced['curve']??data['power_curve']??[]);
    final calendar=List<Map>.from(data['calendar']??[]);
    final classified=(data['classified_samples']??0) as num;
    final colors=Theme.of(context).colorScheme;
    final dark=colors.brightness==Brightness.dark;
    final blue=dark?const Color(0xff8bcdf3):const Color(0xff185e91);
    final orange=dark?const Color(0xffffb66e):const Color(0xff9c4c0b);
    final green=dark?const Color(0xff9ed7bd):const Color(0xff17604e);
    final red=dark?const Color(0xffffaaa5):const Color(0xff9c3834);
    final hr=data['heart_rate']??{};
    final comparison=data['plan_comparison']??{};
    final hrClassified=(hr['classified_seconds']??0) as num;
    const zoneNames=['Recuperación','Resistencia','Tempo','Umbral','VO₂ máx.','Anaeróbica','Neuromuscular'];
    final zoneColors=dark
      ?[const Color(0xffb5c1c7),blue,green,const Color(0xffffce7b),orange,red,const Color(0xffd5b9ff)]
      :[const Color(0xff56666e),blue,green,const Color(0xff806000),orange,red,const Color(0xff71429a)];
    return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      TextButton.icon(onPressed:onBack,icon:const Icon(Icons.arrow_back),label:const Text('Inicio')),
      Text('Rendimiento',style:Theme.of(context).textTheme.headlineMedium),
      const SizedBox(height:12),
      SegmentedButton<int>(segments:const [ButtonSegment(value:30,label:Text('30 días')),ButtonSegment(value:90,label:Text('90 días')),ButtonSegment(value:365,label:Text('365 días'))],
        selected:{days},onSelectionChanged:onPeriod==null?null:(s)=>onPeriod!(s.first)),
      const SizedBox(height:12),
      section('Volumen de entrenamiento',[
        summary('Últimos 7 días',data['week']??{}),
        summary('Últimos 30 días',data['month']??{}),
        if(days>30)summary('Últimos $days días',data['summary']??{}),
      ]),
      AdvancedPerformance(key:ValueKey('advanced-$days'),data:advanced),
      section('Carga de entrenamiento',[
        Row(children:[metric('CTL',last['ctl']),metric('ATL',last['atl']),metric('TSB',last['tsb'])]),
        const SizedBox(height:12),
        Text('TSS conocidos: ${load['sessions_known']??0}/${load['sessions_total']??0} sesiones del historial.'),
        const Text('Estimación parcial desde cero, solo con actividades registradas. TSB al inicio del día.'),
        if(trend.any((x)=>x['ctl']!=null))...[
          const SizedBox(height:12),
          SizedBox(height:144,width:double.infinity,child:CustomPaint(painter:SeriesPainter(trend,['ctl','atl','tsb'],[blue,orange,green],colors.outline))),
          Row(children:[Expanded(child:Text('CTL',style:TextStyle(color:blue))),Expanded(child:Text('ATL',style:TextStyle(color:orange))),Expanded(child:Text('TSB',style:TextStyle(color:green)))]),
          Row(mainAxisAlignment:MainAxisAlignment.spaceBetween,children:[Text(display(trend.first['date'])),Text(display(trend.last['date']))]),
        ]else const Text('Sin historial suficiente para mostrar la carga.'),
      ]),
      if(data['observed_records'] is Map)ObservedRecords(data:data['observed_records']),
      section('Curva de potencia máxima',[
        const Text('Mejor potencia media continua observada para cada duración; eje de duración logarítmico. Las marcas no equivalen a un test máximo.'),
        if(curve.every((x)=>x['watts']==null&&x['previous_watts']==null))const Text('Sin tramos de potencia válidos todavía.'),
        if(curve.any((x)=>x['watts']!=null||x['previous_watts']!=null))SizedBox(height:140,width:double.infinity,child:CustomPaint(painter:SeriesPainter(curve,['watts','previous_watts'],[green,orange],colors.outline,xKey:'seconds',logX:true))),
        const Text('Verde: periodo actual · naranja: anterior (si disponible)'),
        const Row(children:[Expanded(child:Text('Duración')),Expanded(child:Text('Actual (W)',textAlign:TextAlign.end)),Expanded(child:Text('Anterior (W)',textAlign:TextAlign.end))]),
        for(final point in curve) Row(children:[
          Expanded(child:Text((point['seconds'] as int)<60?'${point['seconds']} s':'${(point['seconds'] as int)~/60} min')),
          Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.end,children:[Text(display(point['watts'])),if(point['date']!=null)Text(shortDate(point['date']),style:Theme.of(context).textTheme.bodySmall)])),
          Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.end,children:[Text(display(point['previous_watts'])),if(point['previous_date']!=null)Text(shortDate(point['previous_date']),style:Theme.of(context).textTheme.bodySmall)])),
        ]),
      ]),
      section('Zonas de potencia',[
        Text('$classified de ${data['power_samples']??0} muestras clasificadas con FTP histórico.'),
        const Text('Segundos muestreados, no tiempo total de sesión.'),
        for(final zone in zones) ...[
          const SizedBox(height:8),
          Text('Z${zone['zone']} · ${zoneNames[(zone['zone'] as int)-1]} · ${zone['sample_seconds']==null?'—':'${((zone['sample_seconds'] as num)/60).toStringAsFixed(1)} min'}'),
          LinearProgressIndicator(value:classified>0?(zone['sample_seconds']??0)/classified:0.0,
              color:zoneColors[(zone['zone'] as int)-1],backgroundColor:colors.surfaceContainerHighest),
        ],
      ]),
      section('Carga por frecuencia cardíaca',[
        Text('TRIMP muestreado: ${display(hr['trimp_sampled'])}',style:const TextStyle(fontSize:20,fontWeight:FontWeight.w600)),
        Text('Cobertura de segundos clasificados: ${display(hr['coverage_percent'])}% · ${hr['sessions_classified']??0}/${hr['sessions']??0} sesiones'),
        Text('Muestras de pulso: ${hr['sample_seconds']??0}'),
        const Text('Carga parcial en tres zonas; no es TSS y no se extrapola a los datos ausentes.'),
        for(final zone in hr['zones']??[])...[
          const SizedBox(height:8),
          Text('Z${zone['zone']} · ${zone['sample_seconds']==null?'—':'${((zone['sample_seconds'] as num)/60).toStringAsFixed(1)} min'}'),
          LinearProgressIndicator(value:hrClassified>0?(zone['sample_seconds']??0)/hrClassified:0.0,color:zoneColors[(zone['zone'] as int)-1]),
        ],
        const SizedBox(height:12),
        for(final record in hr['history']??[])Text('${record['date']} · ${record['vt1_bpm']} / ${record['vt2_bpm']} ppm'),
        OutlinedButton.icon(onPressed:onHr,icon:const Icon(Icons.favorite_border),label:const Text('Registrar umbrales cardíacos')),
      ]),
      section('Historial de FTP',[
        const Text('Registra el FTP real y su fecha de vigencia. No se aplica el FTP actual a fechas anteriores sin confirmación.'),
        if(history.isNotEmpty)SizedBox(height:130,width:double.infinity,child:CustomPaint(painter:SeriesPainter(history,['watts'],[green],colors.outline,xKey:'date',step:true))),
        for(final item in history.reversed) ListTile(dense:true,contentPadding:EdgeInsets.zero,title:Text('${item['watts']} W'),trailing:Text(display(item['date']))),
        OutlinedButton.icon(onPressed:onFtp,icon:const Icon(Icons.add),label:const Text('Registrar FTP histórico')),
      ]),
      section('Potencia y frecuencia cardíaca',[
        if(records.isEmpty)const Text('Sin actividades en este intervalo.'),
        if(records.any((x)=>x['avg_power']!=null||x['avg_hr']!=null))...[
          const Text('Potencia media (W) por sesión'),
          SizedBox(height:112,width:double.infinity,child:CustomPaint(painter:SeriesPainter(records,['avg_power'],[blue],colors.outline,xKey:'date',connect:false))),
          const Text('Frecuencia cardíaca media (ppm) por sesión'),
          SizedBox(height:112,width:double.infinity,child:CustomPaint(painter:SeriesPainter(records,['avg_hr'],[red],colors.outline,xKey:'date',connect:false))),
        ],
        for(final a in records.reversed.take(20)) ListTile(dense:true,contentPadding:EdgeInsets.zero,title:Text(display(a['title'])),
          subtitle:Text('${a['date']} · ${display(a['avg_power'])} W · ${display(a['avg_hr'])} ppm\nNP ${display(a['normalized_power'])} W · IF ${display(a['if'])} · TSS ${display(a['tss'])}')),
      ]),
      if(records.length>20)const Text('Se muestran las 20 sesiones más recientes. Consulta Actividad para ver el historial completo.'),
      section('Planificado y registrado',[
        Text('Plan: ${comparison['planned_sessions']??0} sesiones · ${comparison['planned_minutes']??0} min'),
        Text('Realizado en calendario: ${comparison['confirmed_completed']??0} sesiones marcadas'),
        Text('Actividades registradas: ${comparison['recorded_sessions']??0} · ${comparison['recorded_minutes']??0} min'),
        const Text('Volúmenes del periodo; no establece coincidencias automáticas entre sesiones y actividades.'),
      ]),
      section('Próximos 90 días',[
        if(calendar.isEmpty)const Text('Sin sesiones ni eventos apuntados.'),
        for(final e in calendar) ListTile(dense:true,contentPadding:EdgeInsets.zero,leading:Icon(e['kind']=='workout'?Icons.directions_bike:Icons.flag),
          title:Text(display(e['title'])),subtitle:Text(display(e['date']))),
      ]),
    ]);
  }
}

class SeriesPainter extends CustomPainter {
  SeriesPainter(this.points,this.keys,this.colors,this.axis,{this.xKey,this.logX=false,this.step=false,this.connect=true});
  final String? xKey;
  final bool logX,step,connect;
  final List<Map> points;
  final List<String> keys;
  final List<Color> colors;
  final Color axis;
  @override void paint(Canvas canvas,Size size) {
    final values=[for(final p in points) for(final key in keys) if(p[key] is num) (p[key] as num).toDouble()];
    if(values.isEmpty)return;
    final low=values.fold<double>(0,math.min),high=values.fold<double>(1,math.max);
    final top=8.0,bottom=size.height-20,left=36.0,right=size.width-8;
    if(right<=left||bottom<=top)return;
    double y(double value)=>bottom-(value-low)/(high-low)*(bottom-top);
    for(final value in [low,high]){
      final label=TextPainter(text:TextSpan(text:value.toStringAsFixed(0),style:TextStyle(fontSize:10,color:axis)),textDirection:TextDirection.ltr)..layout();
      label.paint(canvas,Offset(0,y(value)-6));
      canvas.drawLine(Offset(left,y(value)),Offset(right,y(value)),Paint()..color=axis.withAlpha(70));
    }
    double xValue(int i){
      final x=xKey==null?i:points[i][xKey];
      final n=x is num?x.toDouble():(DateTime.tryParse(x.toString())?.millisecondsSinceEpoch.toDouble()??i.toDouble());
      return logX?math.log(math.max(1,n)):n;
    }
    final xs=[for(var i=0;i<points.length;i++)xValue(i)];
    final minX=xs.reduce(math.min),maxX=xs.reduce(math.max);
    double xPosition(int i)=>left+(right-left)*(maxX==minX?0.5:(xs[i]-minX)/(maxX-minX));
    if(xKey!=null){
      for(final i in {0,points.length~/2,points.length-1}){
        final raw=points[i][xKey];
        final label=raw is num?(raw<60?'${raw.toInt()}s':'${(raw/60).round()}m'):shortDate(raw);
        final tick=TextPainter(text:TextSpan(text:label,style:TextStyle(fontSize:10,color:axis)),textDirection:TextDirection.ltr)..layout();
        final leftLabel=(xPosition(i)-tick.width/2).clamp(0.0,math.max(0.0,size.width-tick.width)).toDouble();
        tick.paint(canvas,Offset(leftLabel,bottom+4));
      }
    }
    for(var k=0;k<keys.length;k++){
      Offset? previous;
      for(var i=0;i<points.length;i++){
        final v=points[i][keys[k]];
        if(v is! num){previous=null;continue;}
        final point=Offset(xPosition(i),y(v.toDouble()));
        if(previous!=null&&connect){
          final pen=Paint()..color=colors[k]..strokeWidth=2;
          if(step){final corner=Offset(point.dx,previous.dy);canvas.drawLine(previous,corner,pen);canvas.drawLine(corner,point,pen);}else{canvas.drawLine(previous,point,pen);}
        }
        canvas.drawCircle(point,2,Paint()..color=colors[k]);
        previous=point;
      }
    }
  }
  @override bool shouldRepaint(covariant SeriesPainter oldDelegate)=>true;
}
