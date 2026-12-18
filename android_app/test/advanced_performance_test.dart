import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/advanced_performance.dart';
import 'package:ciclismo_ia/demo_performance.dart';

void main(){
  testWidgets('Selección de métrica semanal y semana', (tester) async{
    tester.view.physicalSize=const Size(390,844);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:SingleChildScrollView(child:
      AdvancedPerformance(data:Map.from(demoPerformance(30)['advanced']))))));
    final dropdown=find.byKey(const ValueKey('weekly-metric'));
    expect(dropdown.hitTestable(),findsOneWidget);
    await tester.tap(dropdown);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Distancia (km)').hitTestable().last);
    await tester.pumpAndSettle();
    expect(find.textContaining('Distancia (km):'),findsOneWidget);
    final slider=find.byType(Slider);
    expect(slider,findsOneWidget);
    await tester.drag(slider,const Offset(-75,0));
    await tester.pumpAndSettle();
    expect(tester.takeException(),isNull);
  });
}
