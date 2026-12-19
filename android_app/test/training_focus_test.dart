import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/training_focus.dart';
import 'package:ciclismo_ia/demo_performance.dart';

void main(){
  testWidgets('Objetivo y acceso a la consulta de la semana exacta', (tester) async{
    String? task, query;
    final data=demoFocus(DateTime(2026,12,19));
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:SingleChildScrollView(child:
      TrainingFocus(data:data,onCoach:(t,q){task=t;query=q;},onGoals:(){})))));
    expect(find.text('Objetivo ficticio'),findsOneWidget);
    expect(find.text('28 días'),findsOneWidget);
    final button=find.text('Preparar próxima semana');
    await tester.ensureVisible(button);
    await tester.tap(button);
    expect(task,'adapt');
    expect(query,contains('2026-12-21 al 2026-12-27'));
    expect(query,contains('sesiones existentes'));
    expect(tester.takeException(),isNull);
  });
  testWidgets('Potencia ausente no se muestra como cero', (tester) async{
    final data={'windows':[for(final n in [30,90,365]){'days':n,'sessions':1,'sessions_with_best':0,
      'curve':[{'seconds':5,'watts':null,'date':null}]}]};
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:ObservedRecords(data:data))));
    expect(find.text('Mejores esfuerzos registrados'),findsOneWidget);
    expect(find.text('—'),findsNWidgets(3));
    expect(find.text('0 W'),findsNothing);
    expect(tester.takeException(),isNull);
  });
}
