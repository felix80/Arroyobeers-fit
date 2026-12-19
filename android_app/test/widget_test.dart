import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/material.dart';
import 'package:ciclismo_ia/main.dart';
import 'package:ciclismo_ia/session.dart';
void main(){
 TestWidgetsFlutterBinding.ensureInitialized();
 // These UI tests represent a fresh installation; Android's native Keystore
 // channel is unavailable in the Flutter widget-test process.
 setUp(() {
  TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
    .setMockMethodCallHandler(SessionStore.channel, (call) async {
      if(call.method=='read'||call.method=='clear')return null;
      throw StateError('Unexpected session storage call: ${call.method}');
    });
 });
 tearDown(() {
  TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
    .setMockMethodCallHandler(SessionStore.channel,null);
 });
 testWidgets('Pantalla de acceso', (tester) async {
  await tester.pumpWidget(const CyclingApp());
  await tester.pumpAndSettle();
  expect(find.text('Tu club, tus datos'),findsOneWidget);
  expect(find.text('Entrar'),findsOneWidget);
 });
 testWidgets('Demostración offline, navegación y salida', (tester) async {
  tester.view.physicalSize=const Size(390,844);
  tester.view.devicePixelRatio=1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(const CyclingApp());
  await tester.pumpAndSettle();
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
  await tester.tap(find.text('365 días').hitTestable());
  await tester.pumpAndSettle();
  expect(find.text('Últimos 365 días'),findsOneWidget);
  expect(find.text('Evolución semanal'),findsOneWidget);
  await tester.tap(find.text('Actividad'));
  await tester.pumpAndSettle();
  expect(find.text('Salida de demostración'),findsOneWidget);
  expect(find.text('Importar FIT'),findsOneWidget);
  expect(tester.widget<OutlinedButton>(find.widgetWithText(OutlinedButton,'Importar FIT')).onPressed,isNull);
  await tester.tap(find.text('Plan'));
  await tester.pumpAndSettle();
  expect(find.text('Rodillo (ejemplo)'),findsOneWidget);
  expect(find.text('Guardar FIT'),findsOneWidget);
  final saveFit=find.byKey(const ValueKey('save-fit-1'));
  expect(saveFit,findsOneWidget);
  expect(tester.widget<FilledButton>(saveFit).onPressed,isNull);
  await tester.ensureVisible(find.text('Calendario'));
  await tester.tap(find.text('Calendario'));
  await tester.pumpAndSettle();
  expect(find.text('Calendario de entrenamiento'),findsOneWidget);
  await tester.tap(find.text('Semana'));
  await tester.pumpAndSettle();
  expect(tester.takeException(),isNull);
  await tester.tap(find.text('Volver a Plan'));
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.text('Temporada'));
  await tester.tap(find.text('Temporada'));
  await tester.pumpAndSettle();
  expect(find.text('Base (ejemplo)'),findsOneWidget);
  expect(tester.widget<FilledButton>(find.byKey(const ValueKey('new-season'))).onPressed,isNull);
  await tester.tap(find.text('Volver a Plan'));
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.text('Mis competiciones'));
  await tester.tap(find.text('Mis competiciones'));
  await tester.pumpAndSettle();
  expect(find.text('Competición de ejemplo'),findsOneWidget);
  expect(tester.widget<FilledButton>(find.byKey(const ValueKey('new-competition'))).onPressed,isNull);
  await tester.tap(find.text('Club'));
  await tester.pumpAndSettle();
  expect(find.text('Salida de club (ejemplo)'),findsOneWidget);
  await tester.tap(find.text('Entrenador'));
  await tester.pumpAndSettle();
  expect(tester.takeException(),isNull);
  expect(find.text('Preparar contexto'),findsOneWidget);
  await tester.ensureVisible(find.text('Preparar contexto'));
  await tester.pumpAndSettle();
  await tester.dragUntilVisible(find.text('Preparar contexto').hitTestable(),find.byType(SingleChildScrollView).first,const Offset(0,-150));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Preparar contexto').hitTestable());
  await tester.pumpAndSettle();
  expect(tester.takeException(),isNull);
  expect(find.text('Informe preparado'),findsOneWidget);
  expect(find.text('Copiar informe'),findsOneWidget);
  expect(find.text('Abrir ChatGPT'),findsOneWidget);
  await tester.tap(find.byTooltip('Cerrar sesión'));
  await tester.pumpAndSettle();
  expect(find.text('Entrar'),findsOneWidget);
 });
 testWidgets('Historial demo: selección explícita sin escritura', (tester) async {
  await tester.pumpWidget(const CyclingApp());
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.text('Probar demostración sin conexión'));
  await tester.tap(find.text('Probar demostración sin conexión'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Entrenador'));
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.text('Historial y notas (0)'));
  await tester.tap(find.text('Historial y notas (0)'));
  await tester.pumpAndSettle();
  expect(find.text('Historial privado'),findsOneWidget);
  expect(find.text('Seleccionadas: 0/3'),findsOneWidget);
  expect(tester.widget<FilledButton>(find.byKey(const ValueKey('new-coach-note'))).onPressed,isNull);
  await tester.ensureVisible(find.byType(CheckboxListTile));
  await tester.tap(find.byType(CheckboxListTile));
  await tester.pumpAndSettle();
  expect(find.text('Seleccionadas: 1/3'),findsOneWidget);
  await tester.ensureVisible(find.text('Volver a Entrenador'));
  await tester.tap(find.text('Volver a Entrenador'));
  await tester.pumpAndSettle();
  expect(find.text('Historial y notas (1)'),findsOneWidget);
  expect(tester.takeException(),isNull);
 });
}
