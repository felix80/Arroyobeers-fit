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
    await tester.tap(find.byTooltip('Cerrar sesión'));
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
  testWidgets('Intercambio JSON: error local, resumen, previsualización y limpieza independiente', (tester) async {
    saved=SavedSession(clubServer,'rider',token).encode();
    var previews=0;
    final session={'date':'2026-12-21','title':'Ejemplo','minutes':60,'description':'Prueba ficticia'};
    final client=MockClient((request) async {
      if(request.url.path=='/api/dashboard/')return http.Response('{"username":"rider"}',200);
      if(request.url.path=='/api/coach-context/'){
        return http.Response(jsonEncode({'prompt':jsonEncode({'protocol':'arroyobeers-coach-v1','context':{'question':'consulta'}})}),200);
      }
      expect(request.url.path,'/api/coach-plan/');
      final body=jsonDecode(request.body);
      expect(body,{'plan':{'sessions':[session]},'confirm':false});
      previews++;
      return http.Response(jsonEncode({'sessions':[ {...session,'status':'new','steps':[]} ],'minutes':60,'has_conflicts':false}),200);
    });
    await tester.pumpWidget(MaterialApp(home:ClubHome(client:client)));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Entrenador'));
    await tester.pumpAndSettle();
    final question=find.byKey(const ValueKey('coach-question'));
    final reply=find.byKey(const ValueKey('coach-reply'));
    Future<void> tapText(String title) async {
      final target=find.text(title);
      await Scrollable.ensureVisible(tester.element(target),alignment:0.35);
      await tester.pumpAndSettle();
      expect(target.hitTestable(),findsOneWidget);
      await tester.tap(target);
      await tester.pumpAndSettle();
    }
    Future<void> inputReply(String value) async {
      await tester.ensureVisible(reply);
      await tester.pumpAndSettle();
      await tester.enterText(reply,value);
      FocusManager.instance.primaryFocus?.unfocus();
      await tester.pumpAndSettle();
    }
    await tester.ensureVisible(question);
    await tester.enterText(question,'Consulta de prueba');
    FocusManager.instance.primaryFocus?.unfocus();
    await tapText('Preparar contexto');
    expect(find.text('Informe preparado'),findsOneWidget);
    await inputReply('no es JSON');
    await tapText('Revisar sesiones');
    expect(find.textContaining('único objeto JSON'),findsOneWidget);
    expect(previews,0);
    await inputReply('{"summary":"Análisis sin plan","sessions":[]}');
    await tapText('Revisar sesiones');
    expect(find.text('Respuesta del entrenador'),findsOneWidget);
    expect(find.text('No hay sesiones para importar.'),findsOneWidget);
    expect(previews,0);
    await inputReply(jsonEncode({'summary':'Propuesta','sessions':[session]}));
    await tapText('Revisar sesiones');
    expect(previews,1);
    expect(find.text('Añadir al calendario'),findsOneWidget);
    await tapText('Limpiar consulta');
    expect(tester.widget<TextField>(question).controller!.text,isEmpty);
    expect(find.text('Informe preparado'),findsNothing);
    expect(tester.widget<TextField>(reply).controller!.text,contains('Propuesta'));
    await tapText('Limpiar respuesta');
    expect(tester.widget<TextField>(reply).controller!.text,isEmpty);
    expect(find.text('Añadir al calendario'),findsNothing);
    expect(tester.takeException(),isNull);
  });

}
