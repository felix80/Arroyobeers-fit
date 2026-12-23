import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

typedef PrivateRequest = Future<dynamic> Function(String path, String method, Map<String,dynamic>? body);

class MemberProfilePage extends StatefulWidget {
  const MemberProfilePage({super.key, required this.request});
  final PrivateRequest request;
  @override State<MemberProfilePage> createState()=>_MemberProfilePageState();
}

class _MemberProfilePageState extends State<MemberProfilePage> {
  final nickname=TextEditingController();
  Map? profile;
  Uint8List? photo;
  bool busy=true;
  bool photoChanged=false;
  String? notice;
  @override void initState(){super.initState();load();}
  @override void dispose(){nickname.dispose();super.dispose();}
  void apply(Map data){
    profile=data; nickname.text=data['nickname']?.toString()??'';
    final encoded=data['avatar'];
    photo=null;
    if(encoded is String && encoded.length<=175000){
      try{photo=base64Decode(encoded);}on FormatException{photo=null;}
    }
    photoChanged=false;
  }
  Future<void> load()async{
    setState((){busy=true;notice=null;});
    try{
      final data=await widget.request('member-profile/','GET',null);
      if(mounted)setState(()=>apply(Map.from(data)));
    }catch(_){if(mounted)setState(()=>notice='Perfil no disponible. Comprueba la conexión o la versión del servidor.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> choose()async{
    setState((){busy=true;notice=null;});
    try{
      final bytes=await const MethodChannel('arroyobeers/external').invokeMethod<Uint8List>('pickAvatar');
      if(bytes!=null&&mounted&&bytes.isNotEmpty&&bytes.length<=4*1024*1024){
        // Do not decode untrusted local bytes; the server normalizes on save.
        setState((){photo=bytes;photoChanged=true;});
      }
    }catch(_){if(mounted)setState(()=>notice='No se pudo seleccionar la foto. Usa JPEG, PNG o WebP de hasta 4 MB.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> save()async{
    setState((){busy=true;notice=null;});
    try{
      final data=await widget.request('member-profile/','PATCH',{
        'nickname':nickname.text.trim(),
        if(photoChanged)'avatar':photo==null?null:base64Encode(photo!),
      });
      if(mounted)setState((){apply(Map.from(data));notice='Perfil guardado.';});
    }catch(_){if(mounted)setState(()=>notice='No se pudo guardar. Comprueba el apodo y usa una foto válida de hasta 4 MB y 20 megapíxeles.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  @override Widget build(BuildContext context)=>Scaffold(
    appBar:AppBar(title:const Text('Mi perfil')),
    body:ListView(padding:const EdgeInsets.all(16),children:[
      if(busy)const LinearProgressIndicator(),
      if(notice!=null)Text(notice!),
      if(!busy&&profile==null)
        OutlinedButton(onPressed:load,child:const Text('Reintentar')),
      if(profile!=null)...[
        Center(child:ClipOval(child:SizedBox(width:96,height:96,child:photo==null||photoChanged
          ?ColoredBox(color:Theme.of(context).colorScheme.primaryContainer,child:Icon(Icons.person,size:56,color:Theme.of(context).colorScheme.onPrimaryContainer))
          :Image.memory(photo!,fit:BoxFit.cover,errorBuilder:(context,error,stack)=>const Icon(Icons.person,size:56))))),
        if(photoChanged&&photo!=null)const Center(child:Text('Foto seleccionada. Guarda para validar y mostrar la imagen.')),
        Wrap(alignment:WrapAlignment.center,spacing:8,children:[
          OutlinedButton.icon(onPressed:busy?null:choose,icon:const Icon(Icons.photo_library_outlined),label:const Text('Elegir foto')),
          if(photo!=null)TextButton(onPressed:busy?null:()=>setState((){photo=null;photoChanged=true;}),child:const Text('Quitar foto')),
        ]),
        Text('Usuario de acceso: ${profile!['username']}'),
        const SizedBox(height:12),
        TextField(controller:nickname,enabled:!busy,maxLength:32,decoration:const InputDecoration(labelText:'Apodo')),
        const Text('El apodo no modifica tu usuario. La foto es opcional; se reduce y elimina su metadata al guardarla.'),
        const SizedBox(height:12),
        FilledButton(onPressed:busy?null:save,child:const Text('Guardar perfil')),
      ],
    ]),
  );
}
