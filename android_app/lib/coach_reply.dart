import 'dart:convert';

/// Accept a standalone JSON object, or one unambiguous fenced block in prose.
Map<String,dynamic> extractCoachPlan(String input) {
  final text=input.trim();
  if(text.length>50000)throw const FormatException('Respuesta demasiado larga (50.000 caracteres).');
  String candidate=text;
  if(!text.startsWith('{') || !text.endsWith('}')) {
    final fences=RegExp(r'^```[^\n]*\r?\n[\s\S]*?^\s*```[ \t]*\r?$',multiLine:true).allMatches(text).toList();
    if(fences.length!=1)throw const FormatException('Pega un único bloque JSON de sesiones.');
    final block=fences.single.group(0)!;
    final lineEnd=block.indexOf('\n');
    final language=block.substring(3,lineEnd).trim().toLowerCase();
    if(language.isNotEmpty&&language!='json')throw const FormatException('El bloque debe ser JSON.');
    candidate=block.substring(lineEnd+1,block.lastIndexOf('```')).trim();
    if(text.replaceFirst(block,'').contains('```'))throw const FormatException('Hay varios bloques o un bloque incompleto.');
  }
  if(candidate.length>35000)throw const FormatException('JSON demasiado largo.');
  final decoded=jsonDecode(candidate);
  if(decoded is! Map<String,dynamic> || decoded.length!=1 || decoded['sessions'] is! List) {
    throw const FormatException('Se esperaba un objeto JSON con sessions.');
  }
  return decoded;
}
