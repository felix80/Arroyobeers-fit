import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/challenges.dart';

void main(){
 testWidgets('Formulario incluye ambos retos por tiempo y duración', (tester)async{
   tester.view.physicalSize=const Size(720,1100);
   tester.view.devicePixelRatio=1;
   addTearDown(tester.view.resetDevicePixelRatio);
   addTearDown(tester.view.resetPhysicalSize);
   await tester.pumpWidget(const MaterialApp(home:Scaffold(body:ChallengeForm())));
   await tester.tap(find.text('Distancia acumulada'));
   await tester.pumpAndSettle();
   expect(find.text('Pedaladas por tiempo'),findsOneWidget);
   await tester.tap(find.text('Potencia por tiempo').last);
   await tester.pumpAndSettle();
   expect(find.text('Duración del intervalo (segundos)'),findsOneWidget);
   expect(find.text('Objetivo (W)'),findsOneWidget);
 });
 testWidgets('Aceptación voluntaria, previsualización y compartir solo tras confirmar', (tester)async{
   tester.view.physicalSize=const Size(720,1100);
   tester.view.devicePixelRatio=1;
   addTearDown(tester.view.resetDevicePixelRatio);
   addTearDown(tester.view.resetPhysicalSize);
   bool joined=false,linked=false,previewed=false;
   final actions=<String>[];
   Map<String,dynamic> detail()=>{'id':7,'title':'Reto vatios','description':'','metric':'power_time',
     'duration_s':60,'unit':'W','target':200,'status':'active','start':'2026-12-21','end':'2026-12-27',
     'creator':false,'joined':joined,'participant_count':joined?2:1,
     'results':joined?[{'alias':'Otro','count':1,'value':210,'rank':1,'me':false},
       {'alias':'Yo','count':linked?1:0,'value':linked?180:null,'rank':linked?2:null,'me':true}]:null,
     'own_shared':linked?[{'id':99,'title':'Mi rodillo','date':'2026-12-21','value':180}]:[]};
   await tester.pumpWidget(MaterialApp(home:ChallengeDetailPage(id:7,request:(path,method,body)async{
     if(path.contains('eligible'))return {'activities':linked?[]:[{'id':99,'title':'Mi rodillo','date':'2026-12-21','value':null}],'next_offset':null};
     if(method=='POST'){
       expect(body!['confirm'],isTrue);
       final action=body['action'] as String;
       actions.add(action);
       if(action=='join')joined=true;
       if(action=='preview'){previewed=true;return {'value':180,'unit':'W'};}
       if(action=='link'){expect(previewed,isTrue);linked=true;}
     }
     return detail();
   })));
   await tester.pumpAndSettle();
   expect(find.text('Otro'),findsNothing);
   await tester.tap(find.text('Aceptar desafío'));await tester.pumpAndSettle();
   expect(actions,isEmpty);
   await tester.tap(find.widgetWithText(FilledButton,'Aceptar'));await tester.pumpAndSettle();
   expect(find.text('Otro'),findsOneWidget);
   await tester.ensureVisible(find.text('Vincular'));await tester.pumpAndSettle();
   await tester.tap(find.text('Vincular'));await tester.pumpAndSettle();
   expect(actions,['join','preview']);
   expect(find.textContaining('180 W'),findsOneWidget);
   await tester.tap(find.widgetWithText(FilledButton,'Compartir'));await tester.pumpAndSettle();
   expect(actions,['join','preview','link']);
   expect(linked,isTrue);
   expect(tester.takeException(),isNull);
 });
}
