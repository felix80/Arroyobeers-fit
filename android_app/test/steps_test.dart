import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/steps.dart';

void main(){
  testWidgets('Pasos: duración exacta, edición de objetivo libre', (tester) async{
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:StepEditor(workout:{'minutes':1,'steps':[{'seconds':60,'target':'open','low':null,'high':null,'intensity':'active'}]}))));
    expect(find.text('Total: 1 min 0 s / 1 min'),findsOneWidget);
    expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton,'Guardar pasos')).onPressed,isNotNull);
    await tester.tap(find.textContaining('60 s · Activo'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField,'Duración (segundos)'),'30');
    await tester.tap(find.text('Aceptar paso'));
    await tester.pumpAndSettle();
    expect(find.text('Total: 0 min 30 s / 1 min'),findsOneWidget);
    expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton,'Guardar pasos')).onPressed,isNull);
  });
}
