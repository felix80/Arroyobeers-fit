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
}
