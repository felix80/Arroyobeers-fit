import 'package:ciclismo_ia/wellbeing.dart';
import 'package:ciclismo_ia/training_overview.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main(){
  testWidgets('Diario: sin respuestas iniciales, selección voluntaria', (tester) async {
    Map<String,dynamic>? result;
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:Builder(builder:(context)=>FilledButton(
      onPressed:()async{result=await wellbeingDialog(context,{'today':'2026-03-01','records':[]});},child:const Text('Abrir'))))));
    await tester.tap(find.text('Abrir'));
    await tester.pumpAndSettle();
    expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton,'Guardar sensaciones')).onPressed,isNull);
    await tester.tap(find.byKey(const ValueKey('wellbeing-sleep')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('4').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Guardar sensaciones'));
    await tester.pumpAndSettle();
    expect(result,{'date':'2026-03-01','sleep':4,'legs':null,'stress':null,'motivation':null});
  });
  testWidgets('Carga reciente separa TSS y TRIMP sin inventar datos',(tester)async{
    final day={'start':'2026-03-01','activities':1,'minutes':90,'tss_known':75,'tss_coverage':1,'trimp_sampled':null,'hr_coverage_percent':0};
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:SingleChildScrollView(child:TrainingOverview(data:{'days':[day],'current':day,'previous':{'activities':0}})))));
    expect(find.text('Carga reciente'),findsOneWidget);
    await tester.tap(find.text('TSS').first);
    await tester.pumpAndSettle();
    expect(find.text('75.0'),findsOneWidget);
    await tester.tap(find.text('TRIMP').first);
    await tester.pumpAndSettle();
    expect(find.text('Sin datos válidos para esta métrica.'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
}
