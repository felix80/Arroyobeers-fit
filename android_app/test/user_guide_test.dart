import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/main.dart';
import 'package:ciclismo_ia/session.dart';

void main(){
  testWidgets('Manual disponible antes de iniciar sesión y sin red', (tester) async{
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(
      SessionStore.channel,(call)async=>null);
    addTearDown(()=>TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(SessionStore.channel,null));
    await tester.pumpWidget(const CyclingApp());
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Manual de usuario'));
    await tester.pumpAndSettle();
    expect(find.text('Manual de usuario'),findsOneWidget);
    await tester.ensureVisible(find.text('Garmin y mis actividades'));
    await tester.tap(find.text('Garmin y mis actividades'));
    await tester.pumpAndSettle();
    expect(find.textContaining('La conexión personal de cada socio'),findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('Entrar'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
}
