import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/local_coach.dart';
void main(){
  testWidgets('El entrenador científico analiza sin guardar planes',(tester)async{
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      return {'status':'analysis_only','summary':{'windows':{'last_7':{'observed_sessions':1,'observed_minutes':75,'power_samples':10,'hr_samples':20}}},
        'reasons':['Calendario pendiente'],'notice':'Solo lectura'};
    })));
    await tester.tap(find.byKey(const ValueKey('local-generate')));
    await tester.pumpAndSettle();
    expect(calls,[<String,dynamic>{}]);
    expect(find.text('Datos registrados'),findsOneWidget);
    expect(find.text('Últimos 7 días'),findsOneWidget);
    expect(find.byKey(const ValueKey('local-save')),findsNothing);
    expect(tester.takeException(),isNull);
  });
  testWidgets('La revisión muestra bloqueos sin ofrecer guardado',(tester)async{
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      return {'mode':'read_only_native_planning','status':'planning_review',
        'reasons':['Historial pendiente'],'season':[{'week_start':'2026-12-21','week_end':'2026-12-27','focus':'competition_review'}]};
    })));
    await tester.tap(find.byKey(const ValueKey('local-review')));
    await tester.pumpAndSettle();
    expect(calls,[{'action':'review_plan'}]);
    expect(find.text('Revisión de planificación'),findsOneWidget);
    expect(find.text('• Historial pendiente'),findsOneWidget);
    expect(find.byKey(const ValueKey('local-save')),findsNothing);
    await tester.ensureVisible(find.text('Esquema orientativo de temporada'));
    await tester.tap(find.text('Esquema orientativo de temporada'));
    await tester.pumpAndSettle();
    expect(find.text('Competición: revisar'),findsOneWidget);
  });
  testWidgets('Borrador exige revisión individual y no guarda',(tester)async{
    tester.view.physicalSize=const Size(1000,2200);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      if(body['action']=='prepare_draft')return {
        'mode':'draft_checklist','ticket':'test-ticket',
        'days':[{'date':'2026-12-19','sessions':0,'minutes':0},{'date':'2026-12-18','sessions':1,'minutes':45}],
        'availability':{'weekly_minutes':240,'daily_minutes':{'mon':60}},
        'existing_sessions':[],'competitions':[],'wellbeing':{'sleep':4,'legs':4,'stress':4,'motivation':4},
      };
      return {'mode':'supervised_draft_preview','status':'draft_for_human_review','sessions':[
        {'date':'2026-12-21','title':'Resistencia suave','minutes':30,'description':'Borrador sin objetivos numéricos'}],
        'next_week_start':'2026-12-21','next_week_end':'2026-12-27','draft_minutes':30};
    })));
    await tester.tap(find.byKey(const ValueKey('local-draft')));
    await tester.pumpAndSettle();
    final preview=find.byKey(const ValueKey('local-preview'));
    expect(tester.widget<FilledButton>(preview).onPressed,isNull);
    for(final key in ['review-day-2026-12-19','review-day-2026-12-18','calendar_reviewed','efforts_reviewed','load_reviewed','symptoms_none']){
      final item=find.byKey(ValueKey(key));
      await tester.ensureVisible(item);
      await tester.tap(item);
      await tester.pumpAndSettle();
    }
    expect(tester.widget<FilledButton>(preview).onPressed,isNotNull);
    await tester.ensureVisible(preview);
    await tester.tap(preview);
    await tester.pumpAndSettle();
    expect(calls.length,2);
    expect(calls.last['confirmed_dates'],['2026-12-19','2026-12-18']);
    expect(calls.last['ticket'],'test-ticket');
    expect(calls.last['action'],'preview_draft');
    expect(find.text('Borrador semanal para revisión'),findsOneWidget);
    expect(find.byKey(const ValueKey('local-save')),findsNothing);
    expect(tester.takeException(),isNull);
  });
}
