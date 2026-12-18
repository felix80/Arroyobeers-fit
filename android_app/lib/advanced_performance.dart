import 'dart:math' as math;
import 'package:flutter/material.dart';

String number(dynamic value,{int decimals=1})=>value is num?value.toStringAsFixed(decimals):'—';
String shortDate(dynamic value){final s=value?.toString()??'';return s.length>=10?'${s.substring(8,10)}/${s.substring(5,7)}':s;}
const weeklyMetrics={
  'minutes':'Tiempo (h)','distance_km':'Distancia (km)','elevation_m':'Desnivel (m)',
  'tss_known':'TSS conocidos','trimp_sampled':'TRIMP muestreado','completion_pct':'Cumplimiento (%)',
};

class AdvancedPerformance extends StatefulWidget {
  final Map data;
  const AdvancedPerformance({super.key,required this.data});
  @override State<AdvancedPerformance> createState()=>_AdvancedPerformanceState();
}
class _AdvancedPerformanceState extends State<AdvancedPerformance>{
  String metric='minutes';
  int? selected;
  List<Map> get weeks=>List<Map>.from(widget.data['weeks']??[]);
  double? value(Map row,String key){
    final v=row[key];
    return v is num?(key=='minutes'?v/60:v.toDouble()):null;
  }
  Widget compareRow(String name,String key,Map current,Map? previous,{int decimals=1}){
    final c=value(current,key),p=previous==null?null:value(previous,key);
    return Padding(padding:const EdgeInsets.symmetric(vertical:6),child:Row(children:[
      Expanded(flex:5,child:Text(name)),
      Expanded(flex:3,child:Text(number(c,decimals:decimals),textAlign:TextAlign.end,style:const TextStyle(fontWeight:FontWeight.w600))),
      Expanded(flex:3,child:Text(number(p,decimals:decimals),textAlign:TextAlign.end)),
    ]));
  }
  @override Widget build(BuildContext context){
    final scheme=Theme.of(context).colorScheme;
    final rows=weeks;
    final current=Map.from(widget.data['current']??{});
    final previous=widget.data['previous'] is Map?Map.from(widget.data['previous']):null;
    final index=rows.isEmpty?0:(selected??rows.length-1).clamp(0,rows.length-1).toInt();
    final selectedRow=rows.isEmpty?<String,dynamic>{}:rows[index];
    if(rows.isEmpty)return const Card(child:Padding(padding:EdgeInsets.all(16),child:Text('Sin datos semanales disponibles.')));
    return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('Evolución semanal',style:Theme.of(context).textTheme.titleLarge),
        const SizedBox(height:8),
        DropdownButtonFormField<String>(key:const ValueKey('weekly-metric'),initialValue:metric,isExpanded:true,decoration:const InputDecoration(labelText:'Métrica',border:OutlineInputBorder()),
          items:[for(final e in weeklyMetrics.entries)DropdownMenuItem(value:e.key,child:Text(e.value))],
          onChanged:(v)=>setState(()=>metric=v!)),
        const SizedBox(height:12),
        if(rows.every((r)=>value(r,metric)==null))
          const Padding(padding:EdgeInsets.symmetric(vertical:20),child:Text('Sin mediciones válidas para esta métrica.'))
        else LayoutBuilder(builder:(context,constraints)=>GestureDetector(
          onTapDown:(d){
            final usable=constraints.maxWidth-49;
            if(usable<=0)return;
            final i=((d.localPosition.dx-41)/usable*rows.length).floor().clamp(0,rows.length-1).toInt();
            setState(()=>selected=i);
          },
          child:SizedBox(height:166,width:double.infinity,child:CustomPaint(painter:WeeklyPainter(
            [for(final r in rows)value(r,metric)],[for(final r in rows)r['partial']==true],index,scheme.primary,scheme.outline,metric=='completion_pct'?100:null))))),
        Row(mainAxisAlignment:MainAxisAlignment.spaceBetween,children:[Text(shortDate(rows.first['start'])),Text(shortDate(rows.last['end']))]),
        if(rows.length>1)Slider(value:index.toDouble(),min:0,max:(rows.length-1).toDouble(),divisions:rows.length-1,label:shortDate(selectedRow['start']),onChanged:(v)=>setState(()=>selected=v.round())),
        Text('${selectedRow['start']} – ${selectedRow['end']}${selectedRow['partial']==true?' · semana parcial':''}',style:const TextStyle(fontWeight:FontWeight.bold)),
        Text('${weeklyMetrics[metric]}: ${number(value(selectedRow,metric))}',style:Theme.of(context).textTheme.headlineSmall),
        Text('${selectedRow['activities']} actividades · ${number(value(selectedRow,'minutes'))} h · ${number(selectedRow['distance_km'])} km'),
        Text('TSS: ${selectedRow['tss_coverage']}/${selectedRow['activities']} sesiones · FC clasificada: ${number(selectedRow['hr_coverage_percent'])}%'),
        Text('Plan: ${selectedRow['confirmed_completed']}/${selectedRow['planned_sessions']} sesiones marcadas · ${selectedRow['linked_sessions']} vinculadas'),
        const Text('Los periodos sin registros no demuestran descanso. Barra clara: semana parcial. —: métrica desconocida.'),
      ]))),
      Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('Comparar periodos',style:Theme.of(context).textTheme.titleLarge),
        const SizedBox(height:8),
        Text('Actual: ${current['start']} – ${current['end']}'),
        Text(previous==null?'No hay ventana anterior dentro del historial de 365 días.':'Anterior: ${previous['start']} – ${previous['end']}'),
        const Divider(),
        const Row(children:[Expanded(flex:5,child:Text('Métrica')),Expanded(flex:3,child:Text('Actual',textAlign:TextAlign.end)),Expanded(flex:3,child:Text('Anterior',textAlign:TextAlign.end))]),
        compareRow('Tiempo (h)','minutes',current,previous),
        compareRow('Distancia (km)','distance_km',current,previous),
        compareRow('Desnivel (m)','elevation_m',current,previous,decimals:0),
        compareRow('Actividades','activities',current,previous,decimals:0),
        compareRow('TSS conocidos','tss_known',current,previous),
        compareRow('TRIMP muestreado','trimp_sampled',current,previous),
        compareRow('Cumplimiento (%)','completion_pct',current,previous),
        const Divider(),
        Text('TSS · cobertura actual ${current['tss_coverage']}/${current['activities']}${previous==null?'':' · anterior ${previous['tss_coverage']}/${previous['activities']}'}'),
        Text('FC · cobertura actual ${number(current['hr_coverage_percent'])}%${previous==null?'':' · anterior ${number(previous['hr_coverage_percent'])}%'}'),
        const Text('Comparación descriptiva de datos disponibles. TSS y TRIMP no son intercambiables.'),
      ]))),
    ]);
  }
}

class WeeklyPainter extends CustomPainter {
  final List<double?> values;
  final List<bool> partial;
  final int selected;
  final Color color,axis;
  final double? ceiling;
  WeeklyPainter(this.values,this.partial,this.selected,this.color,this.axis,this.ceiling);
  @override void paint(Canvas canvas,Size size){
    if(values.isEmpty||size.width<=50||size.height<=30)return;
    const left=41.0,top=10.0;
    final right=size.width-8,bottom=size.height-18;
    final maxValue=values.whereType<double>().fold<double>(1,math.max);
    final high=math.max(maxValue,ceiling??0);
    final width=(right-left)/values.length;
    for(final n in [0.0,high/2,high]){
      final y=bottom-(n/high)*(bottom-top);
      final label=TextPainter(text:TextSpan(text:n.toStringAsFixed(high<10?1:0),style:TextStyle(color:axis,fontSize:10)),textDirection:TextDirection.ltr)..layout();
      label.paint(canvas,Offset(0,y-6));
      canvas.drawLine(Offset(left,y),Offset(right,y),Paint()..color=axis.withAlpha(60));
    }
    for(var i=0;i<values.length;i++){
      final x=left+width*i;
      if(i==selected)canvas.drawRect(Rect.fromLTRB(x,top,x+width,bottom+3),Paint()..color=color.withAlpha(25));
      final v=values[i];
      if(v==null)continue;
      final h=(v/high)*(bottom-top);
      final rect=Rect.fromLTRB(x+width*.12,bottom-math.max(1,h),x+width*.88,bottom);
      canvas.drawRect(rect,Paint()..color=partial[i]?color.withAlpha(100):color);
    }
  }
  @override bool shouldRepaint(covariant WeeklyPainter oldDelegate)=>true;
}
