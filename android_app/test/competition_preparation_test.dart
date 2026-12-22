import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/competition_preparation.dart';

void main(){
  testWidgets('Escenario requiere confirmación y mantiene GPX opcional',(tester)async{
    tester.view.physicalSize=const Size(900,1700);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>?>[];
    await tester.pumpWidget(MaterialApp(home:CompetitionPreparationPage(title:'Carrera de prueba',request:(method,body)async{
      calls.add(body);
      return {'competition':{'date':'2027-01-24','distance_km':70},'route':null,'scenario':null,
        'can_save_scenario':true,'result_candidates':[]};
    })));
    await tester.pumpAndSettle();
    expect(find.text('Carrera de prueba'),findsOneWidget);
    expect(find.text('Sin recorrido adjunto. Puedes usar la distancia declarada.'),findsOneWidget);
    final speed=find.byType(TextField).first;
    await tester.ensureVisible(speed);await tester.enterText(speed,'20');
    await tester.ensureVisible(find.byKey(const ValueKey('save-race-scenario')));
    await tester.tap(find.byKey(const ValueKey('save-race-scenario')));
    await tester.pumpAndSettle();
    expect(calls.length,1);
    await tester.tap(find.widgetWithText(FilledButton,'Confirmar'));await tester.pumpAndSettle();
    expect(calls.length,2);
    expect(calls.last?['action'],'save_scenario');
    expect(calls.last?['confirm'],true);
    expect((calls.last?['inputs'] as Map)['food_items'],isNull);
    expect(tester.takeException(),isNull);
  });
}
