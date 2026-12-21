import 'package:flutter/material.dart';

String isoDay(DateTime d)=>'${d.year.toString().padLeft(4,'0')}-${d.month.toString().padLeft(2,'0')}-${d.day.toString().padLeft(2,'0')}';
DateTime dayOffset(DateTime d,int n)=>DateTime(d.year,d.month,d.day+n);
DateTime monday(DateTime d)=>dayOffset(d,1-d.weekday);
const months=['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];

/// The calendar and the list use the same set of sessions for the visible month.
class MonthlyPlan extends StatelessWidget {
  const MonthlyPlan({super.key,required this.anchor,required this.workouts,
    required this.onMove,required this.buildWorkout,required this.busy});
  final DateTime anchor;
  final List<dynamic> workouts;
  final void Function(int) onMove;
  final Widget Function(Map) buildWorkout;
  final bool busy;

  @override Widget build(BuildContext context){
    final theme=Theme.of(context);
    final first=DateTime(anchor.year,anchor.month,1);
    final next=DateTime(anchor.year,anchor.month+1,1);
    final start=monday(first);
    final days=DateTime(anchor.year,anchor.month+1,0).day;
    final weeks=(first.weekday-1+days+6)~/7;
    final monthRows=workouts.cast<Map>().where((w){
      final d=DateTime.tryParse(w['date'].toString());
      return d!=null&&!d.isBefore(first)&&d.isBefore(next);
    }).toList()..sort((a,b){
      final byDate=a['date'].toString().compareTo(b['date'].toString());
      return byDate!=0?byDate:(a['id'] as int).compareTo(b['id'] as int);
    });
    final counts=<String,int>{};
    for(final w in workouts.cast<Map>()){
      final day=w['date'].toString();
      counts[day]=(counts[day]??0)+1;
    }
    Widget cell(DateTime d){
      final inMonth=d.month==anchor.month&&d.year==anchor.year;
      final date=isoDay(d);
      final count=counts[date]??0;
      final today=date==isoDay(DateTime.now());
      return GestureDetector(onTap:busy||inMonth||count==0?null:()=>onMove(d.isBefore(first)?-1:1),
        child:Semantics(label:'$date, $count entrenamientos',child:Container(
        key:ValueKey('calendar-day-$date'),
        margin:const EdgeInsets.all(1),constraints:const BoxConstraints(minHeight:44),padding:const EdgeInsets.symmetric(vertical:6),
        decoration:BoxDecoration(
          borderRadius:BorderRadius.circular(8),
          color:inMonth&&count>0?theme.colorScheme.primaryContainer:theme.colorScheme.surface,
          border:Border.all(color:today&&inMonth?theme.colorScheme.primary:theme.colorScheme.outlineVariant),
        ),
        child:Column(mainAxisAlignment:MainAxisAlignment.center,children:[
          Text('${d.day}',style:TextStyle(color:inMonth?null:theme.colorScheme.outline,fontWeight:today&&inMonth?FontWeight.bold:null)),
          if(count>0)Icon(Icons.circle,size:7,color:theme.colorScheme.primary),
        ]),
      )));
    }
    return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text('Calendario de entrenamiento',style:theme.textTheme.titleLarge),
      Card(child:Padding(padding:const EdgeInsets.all(8),child:Column(children:[
      Row(children:[
        IconButton(tooltip:'Mes anterior',onPressed:busy?null:()=>onMove(-1),icon:const Icon(Icons.chevron_left)),
        Expanded(child:Text('${months[anchor.month-1]} ${anchor.year}',key:const ValueKey('plan-month'),textAlign:TextAlign.center,style:theme.textTheme.titleMedium)),
        IconButton(tooltip:'Mes siguiente',onPressed:busy?null:()=>onMove(1),icon:const Icon(Icons.chevron_right)),
      ]),
      Row(children:[for(final n in ['L','M','X','J','V','S','D'])Expanded(child:Text(n,textAlign:TextAlign.center))]),
      for(var week=0;week<weeks;week++)Row(children:[for(var d=0;d<7;d++)Expanded(child:cell(dayOffset(start,week*7+d)))]),
      ]))),
      const SizedBox(height:16),
      Text('Entrenamientos del mes',style:theme.textTheme.titleLarge),
      if(monthRows.isEmpty&&!busy)const Padding(padding:EdgeInsets.symmetric(vertical:16),child:Text('No hay entrenamientos en este mes.')),
      for(final workout in monthRows)buildWorkout(workout),
    ]);
  }
}
