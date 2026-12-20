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
}
