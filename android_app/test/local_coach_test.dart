import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/local_coach.dart';

void main(){
  testWidgets('La propuesta local requiere confirmaciones y no se guarda sola',(tester)async{
    final calls=<Map<String,dynamic>>[];
    final plan={'sessions':[{'date':'2026-12-21','title':'Rodaje','minutes':45,'description':'Suave','steps':[]}]};
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:Builder(builder:(context)=>TextButton(
      onPressed:()=>Navigator.push(context,MaterialPageRoute(builder:(_)=>LocalCoachPage(demo:false,request:(body)async{
        calls.add(body);
        if(body['confirm']==true)return {'created':1};
        return {'start':'2026-12-21','end':'2026-12-27','status':'preview','budget_minutes':60,
          'existing_minutes':0,'minutes':45,'reasons':['Historial disponible'],'sessions':plan['sessions'],
          'plan':plan,'evidence':[],'notice':'Piloto'};
      }))),
      child:const Text('Abrir'),
    )))));
    await tester.tap(find.text('Abrir'));
    await tester.pumpAndSettle();
    final generate=find.byKey(const ValueKey('local-generate'));
    expect(tester.widget<FilledButton>(generate).onPressed,isNull);
    await tester.tap(find.byKey(const ValueKey('local-history')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('local-ready')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(generate);
    await tester.pumpAndSettle();
    await tester.tap(generate);
    await tester.pumpAndSettle();
    expect(calls.length,1);
    expect(calls.first['confirm'],false);
    expect(find.text('Propuesta sin guardar'),findsOneWidget);
    final save=find.byKey(const ValueKey('local-save'));
    await tester.scrollUntilVisible(save,100);
    await tester.pumpAndSettle();
    await tester.tap(save);
    await tester.pumpAndSettle();
    expect(calls.length,1);
    await tester.tap(find.text('Confirmar'));
    await tester.pumpAndSettle();
    expect(calls.length,2);
    expect(calls.last['plan'],plan);
    expect(calls.last['confirm'],true);
    expect(tester.takeException(),isNull);
  });
}
