import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/main.dart';
void main(){
 testWidgets('Pantalla de acceso', (tester) async {
  await tester.pumpWidget(const CyclingApp());
  expect(find.text('Tu club, tus datos'),findsOneWidget);
  expect(find.text('Entrar'),findsOneWidget);
 });
}
