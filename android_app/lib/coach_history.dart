import 'package:flutter/material.dart';

Future<Map<String,dynamic>?> editCoachNote(BuildContext context,String task,{Map<String,dynamic>? note}) async {
  final summary=TextEditingController(text:note?['summary']??'');
  final response=TextEditingController(text:note?['response']??'');
  try {
    return await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,refresh)=>AlertDialog(
      title:Text(note==null?'Nueva nota privada':'Editar nota privada'),
      content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
        const Text('Resume las decisiones o sensaciones que quieras recordar. Solo el resumen podrá incluirse en futuras consultas, si lo seleccionas.'),
        const SizedBox(height:12),
        TextField(controller:summary,maxLength:2000,minLines:3,maxLines:8,onChanged:(_)=>refresh((){}),decoration:const InputDecoration(labelText:'Resumen de seguimiento',border:OutlineInputBorder())),
        TextField(controller:response,maxLength:16000,minLines:2,maxLines:8,decoration:const InputDecoration(labelText:'Respuesta de ChatGPT (opcional)',border:OutlineInputBorder())),
        const Text('La respuesta completa queda guardada en tu cuenta de Arroyobeers-fit y no se añade a los informes.'),
      ])),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancelar')),
        FilledButton(onPressed:summary.text.trim().isEmpty?null:()=>Navigator.pop(ctx,{'task':note?['task']??task,'summary':summary.text.trim(),'response':response.text.trim()}),child:const Text('Guardar'))],
    )));
  } finally {summary.dispose();response.dispose();}
}
