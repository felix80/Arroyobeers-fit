import 'calendar.dart';

// Synthetic fixture: independent of user's actual data, no network.
Map<String,dynamic> demoPerformance(int days){
  final now=DateTime.now();
  final today=DateTime(now.year,now.month,now.day);
  final start=dayOffset(today,1-days);
  Map<String,dynamic> aggregate(DateTime a,DateTime b){
    int sessions=0,minutes=0,elevation=0;
    for(var d=a;!d.isAfter(b);d=dayOffset(d,1)){
      if(d.weekday==2||d.weekday==6){sessions++;minutes+=d.weekday==6?120:60;elevation+=d.weekday==6?500:100;}
    }
    return {'start':isoDay(a),'end':isoDay(b),'activities':sessions,'minutes':minutes,'distance_km':minutes*.4,'elevation_m':elevation,
      'tss_known':null,'tss_coverage':0,'trimp_sampled':null,'hr_coverage_percent':null,
      'planned_sessions':sessions,'planned_minutes':minutes,'confirmed_completed':sessions,
      'linked_sessions':0,'matched_minutes':null,'completion_pct':sessions==0?null:100};
  }
  final current=aggregate(start,today);
  final weeks=<Map>[];
  for(var d=start;!d.isAfter(today);){
    final sunday=dayOffset(d,7-d.weekday),end=sunday.isAfter(today)?today:sunday;
    weeks.add({...aggregate(d,end),'partial':d.weekday!=1||end.weekday!=7});
    d=dayOffset(end,1);
  }
  final previous=days==365?null:aggregate(dayOffset(start,-days),dayOffset(start,-1));
  return {'week':aggregate(dayOffset(today,-6),today),'month':aggregate(dayOffset(today,-29),today),'summary':current,
    'advanced':{'weeks':weeks,'current':current,'previous':previous,'curve':[
      for(final entry in {5:650,15:480,30:390,60:310,300:230,600:205,1200:190,3600:160}.entries)
        {'seconds':entry.key,'watts':entry.value,'previous_watts':previous==null?null:entry.value-10}
    ]},'ftp_history':[{'date':isoDay(dayOffset(today,-30)),'watts':200},{'date':isoDay(today),'watts':210}],
    'plan_comparison':{'planned_sessions':current['planned_sessions'],'planned_minutes':current['planned_minutes'],'confirmed_completed':current['confirmed_completed'],'recorded_sessions':current['activities'],'recorded_minutes':current['minutes']}
  };
}
