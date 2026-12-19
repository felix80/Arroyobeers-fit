import 'package:flutter/material.dart';
import 'advanced_performance.dart';

String hours(dynamic minutes) => minutes is num ? (minutes/60).toStringAsFixed(1) : '—';

class TrainingOverview extends StatefulWidget {
  const TrainingOverview({super.key,required this.data});
  final Map data;
  @override State<TrainingOverview> createState()=>_TrainingOverviewState();
}
class _TrainingOverviewState extends State<TrainingOverview>{
  String metric='minutes';
  int? selected;
  static const labels={'minutes':'Tiempo (h)','tss_known':'TSS','trimp_sampled':'TRIMP'};
  double? value(Map row) {
    final raw=row[metric];
    if(row['activities']==0||raw is! num)return null;
    return metric=='minutes'?raw/60:raw.toDouble();
  }
  String coverage(Map row) => metric=='tss_known'?'${row['tss_coverage']??0}/${row['activities']??0} sesiones con TSS'
      :metric=='trimp_sampled'?'${number(row['hr_coverage_percent'])}% del tiempo clasificado'
      :'${row['activities']??0} sesiones registradas';
  @override Widget build(BuildContext context){
    final days=List<Map>.from(widget.data['days']??[]);
    if(days.isEmpty)return const SizedBox.shrink();
    final index=(selected??days.length-1).clamp(0,days.length-1).toInt();
    final row=days[index];
    final current=Map.from(widget.data['current']??{});
    final previous=Map.from(widget.data['previous']??{});
    final theme=Theme.of(context);
    return Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text('Carga reciente',style:theme.textTheme.titleLarge),
      const SizedBox(height:8),
      SegmentedButton<String>(
        segments:const [ButtonSegment(value:'minutes',label:Text('Tiempo')),ButtonSegment(value:'tss_known',label:Text('TSS')),ButtonSegment(value:'trimp_sampled',label:Text('TRIMP'))],
        selected:{metric},showSelectedIcon:false,onSelectionChanged:(v)=>setState(()=>metric=v.first)),
      const SizedBox(height:16),
      if(days.every((d)=>value(d)==null))
        const Padding(padding:EdgeInsets.symmetric(vertical:24),child:Text('Sin datos válidos para esta métrica.'))
      else
        LayoutBuilder(builder:(context,c)=>GestureDetector(
          onTapDown:(d){
            final usable=c.maxWidth-49;
            if(usable<=0)return;
            setState(()=>selected=((d.localPosition.dx-41)/usable*days.length).floor().clamp(0,days.length-1).toInt());
          },
          child:SizedBox(height:122,width:double.infinity,child:CustomPaint(painter:WeeklyPainter(
            [for(final d in days)value(d)],[for(var i=0;i<days.length;i++)i<7],index,theme.colorScheme.primary,theme.colorScheme.outline,null))))),
      Row(mainAxisAlignment:MainAxisAlignment.spaceBetween,children:[Text(shortDate(days.first['start'])),Text(shortDate(days.last['end']))]),
      if(days.length>1)Slider(value:index.toDouble(),min:0,max:(days.length-1).toDouble(),divisions:days.length-1,label:shortDate(row['start']),onChanged:(v)=>setState(()=>selected=v.round())),
      Text('${shortDate(row['start'])} · ${value(row)==null?'Sin dato':'${number(value(row))} ${labels[metric]}'}',style:theme.textTheme.titleMedium),
      Text(coverage(row),style:theme.textTheme.bodySmall),
      const Divider(height:24),
      Row(crossAxisAlignment:CrossAxisAlignment.start,children:[
        for(final e in [('Últimos 7 días',current),('7 días anteriores',previous)])Expanded(child:Padding(padding:const EdgeInsets.only(right:8),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(e.$1,style:theme.textTheme.labelMedium),
          Text(number(value(e.$2)),style:theme.textTheme.headlineSmall),
          Text(labels[metric]!),
          Text(coverage(e.$2),style:theme.textTheme.bodySmall),
        ]))),
      ]),
      const SizedBox(height:8),
      const Text('Barras claras: periodo anterior. Hoy está en curso. Los días sin registros no demuestran descanso. TSS y TRIMP no son intercambiables.',style:TextStyle(fontSize:12)),
    ])));
  }
}
