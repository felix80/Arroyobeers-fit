import 'package:flutter/material.dart';

Future<Map<String,dynamic>?> passwordDialog(BuildContext context) =>
  showDialog<Map<String,dynamic>>(context:context,builder:(_)=>const PasswordDialog());

class PasswordDialog extends StatefulWidget {
  const PasswordDialog({super.key});
  @override State<PasswordDialog> createState()=>_PasswordDialogState();
}
class _PasswordDialogState extends State<PasswordDialog> {
  final form=GlobalKey<FormState>();
  final current=TextEditingController(), next=TextEditingController(), repeat=TextEditingController();
  @override void dispose(){current.dispose();next.dispose();repeat.dispose();super.dispose();}
  Widget field(TextEditingController c,String label,String? Function(String?) validator)=>Padding(
    padding:const EdgeInsets.only(top:12),child:TextFormField(
      controller:c,obscureText:true,enableSuggestions:false,autocorrect:false,maxLength:256,
      decoration:InputDecoration(labelText:label,border:const OutlineInputBorder()),
      validator:validator,
    ));
  @override Widget build(BuildContext context)=>AlertDialog(
    title:const Text('Cambiar contraseña'),
    content:SingleChildScrollView(child:Form(key:form,child:Column(mainAxisSize:MainAxisSize.min,children:[
      const Text('Al cambiar la contraseña se cerrarán las sesiones de todos tus dispositivos. Después podrás volver a entrar con la nueva contraseña.'),
      field(current,'Contraseña actual',(s)=>(s??'').isEmpty?'Introduce la contraseña actual':null),
      field(next,'Nueva contraseña',(s)=>(s??'').length<8?'Al menos 8 caracteres':s==current.text?'Debe ser diferente':null),
      field(repeat,'Repite la nueva contraseña',(s)=>s!=next.text?'Las contraseñas no coinciden':null),
    ]))),
    actions:[
      TextButton(onPressed:()=>Navigator.pop(context),child:const Text('Cancelar')),
      FilledButton(onPressed:(){if(form.currentState!.validate())Navigator.pop(context,{'current_password':current.text,'new_password':next.text});},child:const Text('Cambiar contraseña')),
    ],
  );
}
