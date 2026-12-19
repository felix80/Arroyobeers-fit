import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/coach_reply.dart';

void main(){
  test('JSON directo y respuesta completa',(){
    expect(extractCoachPlan('{"sessions":[]}'),{'sessions':[]});
    expect(extractCoachPlan('Propuesta:\n```json\n{"sessions":[]}\n```\nRevisa la propuesta.'),{'sessions':[]});
    expect(extractCoachPlan('```\r\n{"sessions":[]}\r\n```'),{'sessions':[]});
  });
  test('Bloques inválidos o ambiguos',(){
    for(final value in ['[]','{"other":[]}','{"sessions":{} }','```json\n{"sessions":[]}\n```\n```json\n{"sessions":[]}\n```','```json\n{"sessions":[]}','```python\n{"sessions":[]}\n```']){
      expect(()=>extractCoachPlan(value),throwsFormatException,reason:value);
    }
  });
}
