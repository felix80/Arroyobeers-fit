import 'dart:convert';
import 'package:ciclismo_ia/main.dart';
import 'package:ciclismo_ia/session.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final token = List.filled(40,'a').join();
  String? saved;
  setUp(() {
    saved = null;
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(SessionStore.channel, (call) async {
      switch (call.method) {
        case 'read': return saved;
        case 'write': saved = call.arguments as String; return null;
        case 'clear': saved = null; return null;
      }
      throw PlatformException(code:'unexpected');
    });
  });
  tearDown(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(SessionStore.channel, null);
  });

  test('Origen HTTPS estricto, sin credenciales ni rutas', () {
    expect(serverOrigin('$clubServer/'),clubServer);
    expect(serverOrigin('http://example.org'),isNull);
    expect(serverOrigin('https://user@example.org'),isNull);
    expect(serverOrigin('$clubServer/api/'),isNull);
    expect(serverOrigin('$clubServer/?x=1'),isNull);
  });
  test('La sesión contiene el token y no la contraseña', () {
    final session=SavedSession(clubServer,'rider',token);
    final decoded=SavedSession.decode(session.encode());
    expect(decoded.token,token);
    expect(decoded.username,'rider');
    expect(session.encode(),isNot(contains('password')));
    expect(()=>SavedSession.decode(SavedSession('http://example.org','rider',token).encode()),throwsFormatException);
  });

  testWidgets('Arranque con sesión válida, cierre y siguiente arranque', (tester) async {
    saved=SavedSession(clubServer,'rider',token).encode();
    var revoked=false;
    final client=MockClient((request) async {
      expect(request.url.origin,clubServer);
      expect(request.headers['Authorization'],'Token $token');
      if(request.url.path=='/api/logout/'){
        revoked=true;
        return http.Response('',204);
      }
      expect(request.url.path,'/api/dashboard/');
      return http.Response('{"username":"rider"}',200);
    });
    await tester.pumpWidget(MaterialApp(home:ClubHome(client:client)));
    await tester.pumpAndSettle();
    expect(find.text('Hola, rider'),findsOneWidget);
    await tester.tap(find.byTooltip('Mi cuenta'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cerrar sesión'));
    await tester.pumpAndSettle();
    expect(revoked,isTrue);
    expect(saved,isNull);
    expect(find.text('Entrar'),findsOneWidget);
    await tester.pumpWidget(const SizedBox());
    await tester.pumpWidget(MaterialApp(home:ClubHome(client:client)));
    await tester.pumpAndSettle();
    expect(find.text('Entrar'),findsOneWidget);
  });
  testWidgets('401 borra la sesión, un error de red no la borra', (tester) async {
    saved=SavedSession(clubServer,'rider',token).encode();
    var unauthorized=false;
    final client=MockClient((request) async {
      if(unauthorized)return http.Response('{}',401);
      throw http.ClientException('offline');
    });
    await tester.pumpWidget(MaterialApp(home:ClubHome(client:client)));
    await tester.pumpAndSettle();
    expect(saved,isNotNull);
    expect(find.text('Reintentar conexión'),findsOneWidget);
    unauthorized=true;
    await tester.tap(find.text('Reintentar conexión'));
    await tester.pumpAndSettle();
    expect(saved,isNull);
    expect(find.text('Entrar'),findsOneWidget);
  });
  testWidgets('Cuenta accesible y cambio de contraseña cierra sesión', (tester) async {
    saved=SavedSession(clubServer,'rider',token).encode();
    var changed=false;
    final client=MockClient((request) async {
      if(request.url.path=='/api/dashboard/')return http.Response('{"username":"rider"}',200);
      if(request.url.path=='/api/change-password/'){
        expect(jsonDecode(request.body),{'current_password':'PreviousPassword!','new_password':'DifferentPassword!'});
        changed=true;
        return http.Response('',204);
      }
      fail('Ruta inesperada: ${request.url.path}');
    });
    await tester.pumpWidget(MaterialApp(home:ClubHome(client:client)));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Mi cuenta'));
    await tester.pumpAndSettle();
    expect(find.text('Configurar usuario'),findsOneWidget);
    await tester.tap(find.text('Cambiar contraseña'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextFormField,'Contraseña actual'),'PreviousPassword!');
    await tester.enterText(find.widgetWithText(TextFormField,'Nueva contraseña'),'DifferentPassword!');
    await tester.enterText(find.widgetWithText(TextFormField,'Repite la nueva contraseña'),'DifferentPassword!');
    FocusManager.instance.primaryFocus?.unfocus();
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton,'Cambiar contraseña'));
    await tester.pumpAndSettle();
    expect(changed,isTrue);
    expect(saved,isNull);
    expect(find.text('Entrar'),findsOneWidget);
  });
  testWidgets('Entrenador informa la configuración real sin abrir consulta externa',(tester)async{
    saved=SavedSession(clubServer,'rider',token).encode();
    final client=MockClient((request)async{
      if(request.url.path=='/api/dashboard/')return http.Response('{"username":"rider"}',200);
      expect(request.url.path,'/api/local-coach/');
      expect(request.method,'GET');
      return http.Response(jsonEncode({'ready':false,'weekly_minutes':420,'days':[{'day':'Lunes','minutes':null,'rest':false}],'missing':['Disponibilidad diaria pendiente']}),200);
    });
    await tester.pumpWidget(MaterialApp(home:ClubHome(client:client)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Entrenador'));
    await tester.pumpAndSettle();
    expect(find.text('Disponibilidad diaria pendiente'),findsOneWidget);
    expect(find.text('Lunes: Sin indicar'),findsOneWidget);
    expect(find.text('Configurar usuario'),findsOneWidget);
    expect(find.text('Preparar contexto'),findsNothing);
    expect(tester.widget<FilledButton>(find.byKey(const ValueKey('local-generate'))).onPressed,isNull);
  });
  testWidgets('Actividad: Actualizar solicita todo el historial y refresca tras completarse',(tester)async{
    saved=SavedSession(clubServer,'rider',token).encode();
    var requested=false,completed=false;
    final client=MockClient((request)async{
      if(request.url.path=='/api/dashboard/')return http.Response('{"username":"rider"}',200);
      if(request.url.path=='/api/activities/'){
        expect(request.url.queryParameters['offset'],'0');
        return http.Response(jsonEncode({'activities':completed?[{'title':'Salida antigua','date':'2010-01-01','minutes':60,'distance_km':25}]:[],'next_offset':null}),200);
      }
      expect(request.url.path,'/api/garmin-history/');
      if(request.method=='POST'){
        expect(jsonDecode(request.body),{});
        requested=true;
        return http.Response('{"status":"queued"}',202);
      }
      return http.Response(jsonEncode({'status':completed?'completed':'idle','counts':{'imported':1}}),200);
    });
    await tester.pumpWidget(MaterialApp(home:ClubHome(client:client)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Actividad'));
    await tester.pumpAndSettle();
    expect(find.text('Añadir'),findsNothing);
    expect(find.text('Importar FIT'),findsNothing);
    await tester.tap(find.text('Actualizar'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds:50));
    expect(requested,isTrue);
    expect(find.text('Sincronización solicitada'),findsOneWidget);
    expect(tester.widget<FilledButton>(find.byKey(const ValueKey('update-garmin-history'))).onPressed,isNull);
    completed=true;
    await tester.pump(const Duration(seconds:5));
    await tester.pumpAndSettle();
    expect(find.text('Historial actualizado'),findsOneWidget);
    expect(find.text('Salida antigua'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });

}
