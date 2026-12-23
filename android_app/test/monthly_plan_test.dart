import 'dart:convert';
import 'package:ciclismo_ia/main.dart';
import 'package:ciclismo_ia/fit_integrity.dart';
import 'package:ciclismo_ia/session.dart';
import 'package:ciclismo_ia/calendar.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main(){
  testWidgets('Un día de enero visible en diciembre abre el mes de su entrenamiento',(tester)async{
    int delta=0;
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:SingleChildScrollView(child:MonthlyPlan(
      anchor:DateTime(2026,12),workouts:const [{'id':1,'date':'2027-01-03'}],
      onMove:(n)=>delta=n,busy:false,buildWorkout:(_)=>const Text('Enero'),
    )))));
    final day=find.byKey(const ValueKey('calendar-day-2027-01-03'));
    expect(find.descendant(of:day,matching:find.byIcon(Icons.circle)),findsOneWidget);
    expect(find.text('Enero'),findsNothing);
    await tester.ensureVisible(day);
    await tester.tap(day);
    expect(delta,1);
  });
  testWidgets('Plan: mes, edición, FIT sin pasos confirmado, borrado y menú de competiciones',(tester)async{
    tester.view.physicalSize=const Size(480,1100);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final messenger=TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(SessionStore.channel,(call)async=>call.method=='read'?SavedSession(clubServer,'rider',List.filled(40,'a').join()).encode():null);
    const external=MethodChannel('arroyobeers/external');
    var downloaded=false,deleted=false,patches=0,raceCalls=0;
    messenger.setMockMethodCallHandler(external,(call)async{
      expect(call.method,'saveFit');
      expect(call.arguments['name'],'20261219-abcdef12.fit');
      downloaded=true;
      return true;
    });
    addTearDown(()=>messenger.setMockMethodCallHandler(SessionStore.channel,null));
    addTearDown(()=>messenger.setMockMethodCallHandler(external,null));
    final now=DateTime.now();
    final current=isoDay(DateTime(now.year,now.month,1));
    final following=isoDay(DateTime(now.year,now.month+1,1));
    final rows=<Map<String,dynamic>>[
      {'id':1,'title':'Salida prevista','date':current,'minutes':60,'description':'Rodaje','steps':[],'completed':false},
      {'id':2,'title':'Sesión del mes siguiente','date':following,'minutes':45,'description':'Rodillo','steps':[],'completed':false},
    ];
    http.Response json(Object data)=>http.Response(jsonEncode(data),200,headers:{'content-type':'application/json; charset=utf-8'});
    final client=MockClient((request)async{
      final path=request.url.path;
      if(path=='/api/dashboard/')return json({'username':'rider'});
      if(path=='/api/workouts/')return json(rows);
      if(path=='/api/competitions/'){
        raceCalls++;
        return json([{'id':9,'title':'Carrera de prueba','date':following,'discipline':'mtb','priority':'A'}]);
      }
      if(path=='/api/workouts/1/'&&request.method=='PATCH'){
        patches++;
        rows.first.addAll(Map<String,dynamic>.from(jsonDecode(request.body)));
        return json(rows.first);
      }
      if(path=='/api/workouts/1/fit/'){
        expect(rows.first['steps'],[{'seconds':3600,'target':'open','intensity':'active','low':null,'high':null}]);
        final header=[14,32,0,0,1,0,0,0,46,70,73,84];
        final hCrc=fitCrc(header);
        final body=[...header,hCrc&255,hCrc>>8,0];
        final crc=fitCrc(body);
        return http.Response.bytes([...body,crc&255,crc>>8],200,headers:{'content-disposition':'attachment; filename="20261219-abcdef12.fit"'});
      }
      if(path=='/api/workouts/1/'&&request.method=='DELETE'){
        rows.removeAt(0);deleted=true;return http.Response('',204);
      }
      fail('Ruta no esperada: ${request.method} $path');
    });
    await tester.pumpWidget(MaterialApp(home:ClubHome(client:client)));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Mi cuenta'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Mis competiciones'));
    await tester.pumpAndSettle();
    expect(raceCalls,1);
    expect(find.text('Carrera de prueba'),findsOneWidget);
    await tester.tap(find.text('Volver'));
    await tester.pumpAndSettle();
    expect(find.text('Hola, rider'),findsOneWidget);
    await tester.tap(find.text('Calendario'));
    await tester.pumpAndSettle();
    expect(find.text('Salida prevista'),findsOneWidget);
    expect(find.text('Sesión del mes siguiente'),findsNothing);
    expect(find.byKey(ValueKey('calendar-day-$current')),findsOneWidget);
    await tester.tap(find.byTooltip('Mes siguiente'));
    await tester.pumpAndSettle();
    expect(find.text('Salida prevista'),findsNothing);
    expect(find.text('Sesión del mes siguiente'),findsOneWidget);
    await tester.tap(find.byTooltip('Mes anterior'));
    await tester.pumpAndSettle();
    final edit=find.byKey(const ValueKey('edit-workout-1'));
    await tester.ensureVisible(edit);
    await tester.tap(edit);
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField,'Título'),'Rodaje editado');
    FocusManager.instance.primaryFocus?.unfocus();
    await tester.pumpAndSettle();
    await tester.tap(find.text('Guardar cambios'));
    await tester.pumpAndSettle();
    expect(patches,1);
    expect(find.text('Rodaje editado'),findsOneWidget);
    final fit=find.byKey(const ValueKey('save-fit-1'));
    await tester.ensureVisible(fit);
    await tester.tap(fit);
    await tester.pumpAndSettle();
    expect(find.text('Entrenamiento sin pasos'),findsOneWidget);
    await tester.tap(find.text('Cancelar'));
    await tester.pumpAndSettle();
    expect(patches,1);
    expect(downloaded,isFalse);
    await tester.tap(fit);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Crear paso y descargar'));
    await tester.pumpAndSettle();
    expect(patches,2);
    expect(downloaded,isTrue);
    final remove=find.byKey(const ValueKey('delete-workout-1'));
    await tester.ensureVisible(remove);
    await tester.tap(remove);
    await tester.pumpAndSettle();
    expect(deleted,isFalse);
    await tester.tap(find.widgetWithText(FilledButton,'Borrar'));
    await tester.pumpAndSettle();
    expect(deleted,isTrue);
    expect(find.text('Rodaje editado'),findsNothing);
    expect(find.text('No hay entrenamientos en este mes.'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
}
