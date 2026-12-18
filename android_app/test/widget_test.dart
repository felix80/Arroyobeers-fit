import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/material.dart';
import 'package:ciclismo_ia/main.dart';
void main(){
 testWidgets('Pantalla de acceso', (tester) async {
  await tester.pumpWidget(const CyclingApp());
  expect(find.text('Tu club, tus datos'),findsOneWidget);
  expect(find.text('Entrar'),findsOneWidget);
 });
 testWidgets('Demostración offline, navegación y salida', (tester) async {
  tester.view.physicalSize=const Size(390,844);
  tester.view.devicePixelRatio=1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(const CyclingApp());
  await tester.ensureVisible(find.text('Probar demostración sin conexión'));
  await tester.tap(find.text('Probar demostración sin conexión'));
  await tester.pumpAndSettle();
  expect(find.textContaining('MODO DEMO'),findsOneWidget);
  expect(find.text('Hola, Ciclista demo'),findsOneWidget);
  await tester.ensureVisible(find.text('Ver rendimiento'));
  await tester.tap(find.text('Ver rendimiento'));
  await tester.pumpAndSettle();
  expect(find.text('Rendimiento'),findsOneWidget);
  expect(find.text('30 días'),findsOneWidget);
  expect(find.text('90 días').hitTestable(),findsOneWidget);
  await tester.tap(find.text('90 días').hitTestable());
  await tester.pumpAndSettle();
  expect(find.text('Últimos 90 días'),findsOneWidget);
  await tester.tap(find.text('Actividad'));
  await tester.pumpAndSettle();
  expect(find.text('Salida de demostración'),findsOneWidget);
  expect(find.text('Importar FIT'),findsOneWidget);
  expect(tester.widget<OutlinedButton>(find.widgetWithText(OutlinedButton,'Importar FIT')).onPressed,isNull);
  await tester.tap(find.text('Plan'));
  await tester.pumpAndSettle();
  expect(find.text('Rodillo (ejemplo)'),findsOneWidget);
  await tester.tap(find.text('Club'));
  await tester.pumpAndSettle();
  expect(find.text('Salida de club (ejemplo)'),findsOneWidget);
  await tester.tap(find.text('Entrenador'));
  await tester.pumpAndSettle();
  expect(find.text('Preparar contexto'),findsOneWidget);
  await tester.tap(find.byTooltip('Cerrar sesión'));
  await tester.pumpAndSettle();
  expect(find.text('Entrar'),findsOneWidget);
 });
}
