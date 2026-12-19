import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/coach_reply.dart';

void main(){
  test('JSON directo de consulta de análisis y respuesta con sesiones',(){
    final feedback=extractCoachReply('{"summary":"Análisis","sessions":[]}');
    expect(feedback.summary,'Análisis');
    expect(feedback.sessions,isEmpty);
    final reply=extractCoachReply('{"summary":"Plan","sessions":[{"date":"2026-12-21"}]}');
    expect(reply.plan,{'sessions':[{'date':'2026-12-21'}]});
    expect(reply.summary,'Plan');
  });
  test('Compatibilidad con JSON de sesiones y un bloque único',(){
    final json='{"sessions":[{}]}';
    expect(extractCoachReply(json).plan,{'sessions':[{}]});
    expect(extractCoachReply('Propuesta:\n```json\n$json\n```\nRevisa la propuesta.').plan,{'sessions':[{}]});
    expect(extractCoachReply('```\r\n$json\r\n```').plan,{'sessions':[{}]});
  });
  test('Bloques inválidos o ambiguos y no sesiones sin resumen',(){
    for(final value in ['','[]','{"other":[]}','{"sessions":{} }','{"sessions":[]}','{"summary":"","sessions":[]}',
      '{"summary":null,"sessions":[]}','{"summary":"x","sessions":[1]}','{"summary":"x","sessions":[],"extra":1}',
      '```json\n{"sessions":[]}\n```\n```json\n{"sessions":[]}\n```',
      '```json\n{"sessions":[]}','```python\n{"sessions":[]}\n```']){
      expect(()=>extractCoachReply(value),throwsFormatException,reason:value);
    }
  });
}
