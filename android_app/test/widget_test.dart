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
 for(final brightness in Brightness.values){
 testWidgets('Demostración offline, navegación y salida: $brightness', (tester) async {
  tester.binding.platformDispatcher.platformBrightnessTestValue=brightness;
  addTearDown(tester.binding.platformDispatcher.clearPlatformBrightnessTestValue);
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
  expect(find.text('Próxima sesión'),findsOneWidget);
  expect(find.text('Ver calendario'),findsOneWidget);
  expect(Theme.of(tester.element(find.byType(NavigationBar))).brightness,brightness);
  final nav=tester.widget<NavigationBar>(find.byType(NavigationBar));
  expect(nav.destinations.cast<NavigationDestination>().map((d)=>d.label).toList(),
    ['Inicio','Entrenador','Actividad','Calendario','Club']);
  await tester.ensureVisible(find.text('Ver rendimiento'));
  await tester.pumpAndSettle();
  expect(find.text('Ver rendimiento').hitTestable(),findsOneWidget);
  await tester.tap(find.text('Ver rendimiento').hitTestable());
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
  expect(find.text('Importar FIT'),findsNothing);
  expect(find.text('Añadir'),findsNothing);
  expect(tester.widget<FilledButton>(find.byKey(const ValueKey('update-garmin-history'))).onPressed,isNull);
  await tester.tap(find.text('Calendario'));
  await tester.pumpAndSettle();
  expect(find.text('Rodillo (ejemplo)'),findsOneWidget);
  expect(find.text('Calendario de entrenamiento'),findsOneWidget);
  expect(find.text('Entrenamientos del mes'),findsOneWidget);
  expect(find.text('Descargar FIT'),findsOneWidget);
  expect(find.text('Temporada'),findsNothing);
  expect(find.text('Añadir'),findsNothing);
  expect(find.text('Mis competiciones'),findsNothing);
  final saveFit=find.byKey(const ValueKey('save-fit-1'));
  expect(saveFit,findsOneWidget);
  expect(tester.widget<FilledButton>(saveFit).onPressed,isNull);
  await tester.tap(find.byTooltip('Mes siguiente'));
  await tester.pumpAndSettle();
  expect(find.text('Rodillo (ejemplo)'),findsNothing);
  expect(find.text('No hay entrenamientos en este mes.'),findsOneWidget);
  await tester.tap(find.byTooltip('Mes anterior'));
  await tester.pumpAndSettle();
  expect(find.text('Rodillo (ejemplo)'),findsOneWidget);
  await tester.tap(find.byTooltip('Mi cuenta'));
  await tester.pumpAndSettle();
  expect(tester.getTopLeft(find.text('Configurar usuario')).dy,lessThan(tester.getTopLeft(find.text('Mis competiciones')).dy));
  await tester.tap(find.text('Mis competiciones'));
  await tester.pumpAndSettle();
  expect(find.text('Competición de ejemplo'),findsOneWidget);
  expect(tester.widget<FilledButton>(find.byKey(const ValueKey('new-competition'))).onPressed,isNull);
  await tester.tap(find.text('Volver'));
  await tester.pumpAndSettle();
  expect(find.text('Calendario de entrenamiento'),findsOneWidget);
  await tester.tap(find.text('Club'));
  await tester.pumpAndSettle();
  expect(find.text('Salida de club (ejemplo)'),findsOneWidget);
  await tester.tap(find.text('Entrenador'));
  await tester.pumpAndSettle();
  expect(tester.takeException(),isNull);
  expect(find.text('Análisis científico de entrenamiento'),findsOneWidget);
  expect(find.textContaining('Disponible con tu cuenta real'),findsOneWidget);
  expect(find.text('Preparar contexto'),findsNothing);
  await tester.tap(find.byTooltip('Mi cuenta'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Cerrar sesión'));
  await tester.pumpAndSettle();
  expect(find.text('Entrar'),findsOneWidget);
 });
 }
}
