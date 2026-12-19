import 'dart:convert';

class CoachReply {
  const CoachReply(this.summary,this.sessions);
  final String? summary;
  final List<dynamic> sessions;
  Map<String,dynamic> get plan=>{'sessions':sessions};
}

/// JSON directo; compatibilidad con el bloque único de versiones anteriores.
CoachReply extractCoachReply(String input) {
  final text=input.trim();
  if(text.isEmpty)throw const FormatException('Pega primero la respuesta JSON de ChatGPT.');
  if(text.length>50000)throw const FormatException('Respuesta demasiado larga (50.000 caracteres).');
  String candidate=text;
  if(!text.startsWith('{') || !text.endsWith('}')) {
    final fences=RegExp(r'^```[^\n]*\r?\n[\s\S]*?^\s*```[ \t]*\r?$',multiLine:true).allMatches(text).toList();
    if(fences.length!=1)throw const FormatException('La respuesta debe ser un único objeto JSON con summary y sessions.');
    final block=fences.single.group(0)!;
    final lineEnd=block.indexOf('\n');
    final language=block.substring(3,lineEnd).trim().toLowerCase();
    if(language.isNotEmpty&&language!='json')throw const FormatException('El bloque debe ser JSON.');
    // Closing fence may be followed by spaces or CR.
    final closing=block.trimRight().length-3;
    candidate=block.substring(lineEnd+1,closing).trim();
    const fence='```';
    if(text.replaceFirst(block,'').contains(fence))throw const FormatException('Hay varios bloques o un bloque incompleto.');
  }
  if(candidate.length>50000)throw const FormatException('JSON demasiado largo.');
  dynamic decoded;
  try {decoded=jsonDecode(candidate);}
  on FormatException {throw const FormatException('JSON inválido o incompleto. Copia la respuesta completa de ChatGPT.');}
  if(decoded is! Map<String,dynamic> || decoded['sessions'] is! List ||
      decoded.keys.any((key)=>key!='sessions'&&key!='summary')) {
    throw const FormatException('Se esperaba un objeto JSON con sessions y, opcionalmente, summary.');
  }
  final summary=decoded['summary'];
  if(decoded.containsKey('summary')&&(summary is! String || summary.trim().isEmpty || summary.length>8000)){
    throw const FormatException('summary debe ser un texto no vacío de hasta 8000 caracteres.');
  }
  final sessions=decoded['sessions'] as List;
  if(sessions.length>7 || sessions.any((s)=>s is! Map<String,dynamic>)){
    throw const FormatException('sessions debe contener entre 0 y 7 objetos de sesión.');
  }
  if(sessions.isEmpty&&summary==null){
    throw const FormatException('No hay sesiones ni resumen para revisar.');
  }
  final plan={'sessions':sessions};
  if(jsonEncode(plan).length>35000)throw const FormatException('El plan de sesiones supera 35.000 caracteres.');
  return CoachReply(summary as String?,sessions);
}
