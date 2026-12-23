import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:ciclismo_ia/club_theme.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/member_profile.dart';
import 'package:ciclismo_ia/garmin_connection.dart';

double contrast(Color a,Color b){
 final x=a.computeLuminance(),y=b.computeLuminance();
 return x>y?(x+.05)/(y+.05):(y+.05)/(x+.05);
}

void main(){
 test('Temas del club: contraste de texto y controles en ambas variantes', (){
   for(final brightness in Brightness.values){
     final c=clubTheme(brightness:brightness).colorScheme;
     expect(c.brightness,brightness);
     for(final pair in [
       [c.primary,c.surface], [c.onPrimary,c.primary], [c.onSurface,c.surface],
       [c.onPrimaryContainer,c.primaryContainer], [c.secondary,c.surface],
       [c.onSecondary,c.secondary], [c.onSecondaryContainer,c.secondaryContainer],
     ]){
       expect(contrast(pair[0],pair[1]),greaterThanOrEqualTo(4.5));
     }
   }
 });
 testWidgets('Foto seleccionada no se decodifica antes de validar en servidor', (tester) async{
   const channel=MethodChannel('arroyobeers/external');
   final messenger=TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
   messenger.setMockMethodCallHandler(channel,(call)async=>Uint8List.fromList([1,2,3]));
   addTearDown(()=>messenger.setMockMethodCallHandler(channel,null));
   final calls=<Map<String,dynamic>>[];
   await tester.pumpWidget(MaterialApp(home:MemberProfilePage(request:(path,method,body)async{
     if(method=='PATCH')calls.add(body!);
     return {'username':'rider','nickname':'','avatar':null};
   })));
   await tester.pumpAndSettle();
   await tester.tap(find.text('Elegir foto'));
   await tester.pumpAndSettle();
   expect(find.text('Foto seleccionada. Guarda para validar y mostrar la imagen.'),findsOneWidget);
   expect(find.byType(Image),findsNothing);
   await tester.ensureVisible(find.text('Guardar perfil'));
   await tester.pumpAndSettle();
   await tester.tap(find.text('Guardar perfil'));
   await tester.pumpAndSettle();
   expect(calls,[{'nickname':'','avatar':'AQID'}]);
   expect(tester.takeException(),isNull);
 });
 testWidgets('Perfil vuelve a cargar después de un error de red', (tester) async{
   var attempts=0;
   await tester.pumpWidget(MaterialApp(home:MemberProfilePage(request:(path,method,body)async{
     if(++attempts==1)throw Exception('sin conexión');
     return {'username':'rider','nickname':'','avatar':'!base64 inválido!'};
   })));
   await tester.pumpAndSettle();
   await tester.tap(find.text('Reintentar'));
   await tester.pumpAndSettle();
   expect(find.text('Usuario de acceso: rider'),findsOneWidget);
   expect(find.byType(Image),findsNothing);
   expect(tester.takeException(),isNull);
 });
 testWidgets('Apodo distinto del usuario de acceso', (tester) async{
   final calls=<Map<String,dynamic>>[];
   await tester.pumpWidget(MaterialApp(home:MemberProfilePage(request:(path,method,body)async{
     expect(path,'member-profile/');
     if(method=='PATCH')calls.add(body!);
     return {'username':'rider','nickname':body?['nickname']??'','avatar':null};
   })));
   await tester.pumpAndSettle();
   expect(find.text('Usuario de acceso: rider'),findsOneWidget);
   await tester.enterText(find.byType(TextField),'El Rayo');
   await tester.ensureVisible(find.text('Guardar perfil'));
   await tester.pumpAndSettle();
   await tester.tap(find.text('Guardar perfil'));
   await tester.pumpAndSettle();
   expect(calls,[{'nickname':'El Rayo'}]);
   expect(find.text('Perfil guardado.'),findsOneWidget);
 });
 testWidgets('Garmin válida: campo de clave oculto', (tester) async{
   await tester.pumpWidget(MaterialApp(home:GarminConnectionPage(request:(path,method,body)async{
     if(path=='garmin-preferences/')return {'periodic':false,'series':false};
     expect(path,'garmin-connection/');
     return {'status':'verified','show_key_input':false,'can_recheck':true,'job':{'status':'idle'}};
   })));
   await tester.pumpAndSettle();
   expect(find.text('Conexión válida'),findsOneWidget);
   expect(find.byKey(const ValueKey('garmin-api-key')),findsNothing);
   expect(find.text('Verificar conexión'),findsOneWidget);
 });
 testWidgets('Garmin verificación pendiente oculta entrada incluso si no hay clave guardada', (tester) async{
   var pending=true;
   await tester.pumpWidget(MaterialApp(home:GarminConnectionPage(request:(path,method,body)async{
     if(path=='garmin-preferences/')return {'periodic':false,'series':false};
     return {'status':pending?'not_connected':'verified','show_key_input':pending,'can_recheck':!pending,
       'job':{'status':pending?'queued':'completed'}};
   })));
   await tester.pumpAndSettle();
   expect(find.text('Operación en segundo plano'),findsOneWidget);
   expect(find.byKey(const ValueKey('garmin-api-key')),findsNothing);
   pending=false;
   await tester.pump(const Duration(seconds:5));await tester.pumpAndSettle();
   expect(find.text('Conexión válida'),findsOneWidget);
   expect(find.byKey(const ValueKey('garmin-api-key')),findsNothing);
 });
 testWidgets('Garmin sin conectar exige autorización y oculta clave tras verificar', (tester) async{
   bool connected=false;
   await tester.pumpWidget(MaterialApp(home:GarminConnectionPage(request:(path,method,body)async{
     if(path=='garmin-preferences/')return {'periodic':false,'series':false};
     if(method=='POST'){
       expect(body,{'operation':'connect','api_key':'test-key-0123456789012345','own_account_confirmed':true,'same_account_confirmed':false});
       connected=true;
     }
     return {'status':connected?'verified':'not_connected','show_key_input':!connected,'can_recheck':connected,'job':{'status':'idle'}};
   })));
   await tester.pumpAndSettle();
   final key=find.byKey(const ValueKey('garmin-api-key'));
   expect(key,findsOneWidget);
   expect(tester.widget<TextField>(key).obscureText,isTrue);
   await tester.enterText(key,'test-key-0123456789012345');
   final connect=find.widgetWithText(FilledButton,'Conectar y verificar');
   expect(tester.widget<FilledButton>(connect).onPressed,isNull);
   final check=find.text('La clave pertenece a mi propia cuenta Garmin.');
   await tester.ensureVisible(check);await tester.pumpAndSettle();await tester.tap(check);await tester.pumpAndSettle();
   await tester.ensureVisible(connect);await tester.pumpAndSettle();await tester.tap(connect);await tester.pumpAndSettle();
   expect(connected,isTrue);
   expect(key,findsNothing);
 });
 testWidgets('Permisos voluntarios e independientes: cancelación, concesión y revocación', (tester) async{
   tester.view.physicalSize=const Size(900,1300);
   tester.view.devicePixelRatio=1;
   addTearDown(tester.view.resetPhysicalSize);
   addTearDown(tester.view.resetDevicePixelRatio);
   final values={'periodic':false,'series':false};
   final calls=<Map<String,dynamic>>[];
   await tester.pumpWidget(MaterialApp(home:GarminConnectionPage(request:(path,method,body)async{
     if(path=='garmin-connection/')return {'status':'verified','show_key_input':false,'can_recheck':true,'job':{'status':'idle'}};
     expect(path,'garmin-preferences/');
     if(method=='POST'){
       final args=body!;
       calls.add(Map.of(args));
       values[args['scope'] as String]=args['enabled'] as bool;
     }
     return Map.of(values);
   })));
   await tester.pumpAndSettle();
   final series=find.byKey(const ValueKey('garmin-series'));
   final periodic=find.byKey(const ValueKey('garmin-periodic'));
   await tester.ensureVisible(series);await tester.pumpAndSettle();
   expect(tester.widget<SwitchListTile>(series).value,isFalse);
   expect(tester.widget<SwitchListTile>(periodic).value,isFalse);
   await tester.tap(series);await tester.pumpAndSettle();
   await tester.tap(find.text('Cancelar'));await tester.pumpAndSettle();
   expect(calls,isEmpty);
   await tester.tap(series);await tester.pumpAndSettle();
   await tester.tap(find.text('Autorizar'));await tester.pumpAndSettle();
   expect(calls,[{'scope':'series','enabled':true,'confirm':true}]);
   expect(tester.widget<SwitchListTile>(series).value,isTrue);
   expect(tester.widget<SwitchListTile>(periodic).value,isFalse);
   await tester.tap(periodic);await tester.pumpAndSettle();
   await tester.tap(find.text('Autorizar'));await tester.pumpAndSettle();
   await tester.tap(series);await tester.pumpAndSettle();
   await tester.tap(find.text('Desactivar'));await tester.pumpAndSettle();
   expect(calls.last,{'scope':'series','enabled':false,'confirm':true});
   expect(tester.widget<SwitchListTile>(series).value,isFalse);
   expect(tester.widget<SwitchListTile>(periodic).value,isTrue);
 });
 testWidgets('Fallo de preferencias no oculta conexión ni muestra clave', (tester) async{
   await tester.pumpWidget(MaterialApp(home:GarminConnectionPage(request:(path,method,body)async{
     if(path=='garmin-preferences/')throw Exception('unavailable');
     return {'status':'verified','show_key_input':false,'can_recheck':true,'job':{'status':'idle'}};
   })));
   await tester.pumpAndSettle();
   expect(find.text('Conexión válida'),findsOneWidget);
   expect(find.byKey(const ValueKey('garmin-api-key')),findsNothing);
   expect(find.text('Preferencias no disponibles. Actualiza el estado para reintentar.'),findsOneWidget);
   expect(find.byKey(const ValueKey('garmin-series')),findsNothing);
 });
}
