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
}
