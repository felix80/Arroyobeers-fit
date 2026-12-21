import 'dart:async';
import 'package:flutter/material.dart';
import 'member_profile.dart';

class GarminConnectionPage extends StatefulWidget {
  const GarminConnectionPage({super.key,required this.request});
  final PrivateRequest request;
  @override State<GarminConnectionPage> createState()=>_GarminConnectionPageState();
}
class _GarminConnectionPageState extends State<GarminConnectionPage> {
  final keyInput=TextEditingController();
  Map? state;
  String? notice;
  bool busy=false, own=false, same=false;
  Timer? timer;
  bool get pending=>['queued','running'].contains(state?['job']?['status'])||state?['status']=='disconnect_pending';
  bool get showKey=>!pending&&state?['show_key_input']==true&&['not_connected','rejected'].contains(state?['status']);
  bool get validKey{final value=keyInput.text.trim();return value.length>=20&&value.length<=4096&&value.codeUnits.every((c)=>c>=33&&c<=126);}
  @override void initState(){super.initState();refresh();}
  @override void dispose(){timer?.cancel();keyInput.dispose();super.dispose();}
  void poll(){
    timer?.cancel();
    if(pending)timer=Timer(const Duration(seconds:5),refresh);
  }
  Future<void> refresh()async{
    if(busy||!mounted)return;
    setState(()=>busy=true);
    try{
      final data=await widget.request('garmin-connection/','GET',null);
      if(!mounted)return;
      setState((){state=Map.from(data);notice=null;if(!showKey){keyInput.clear();own=false;same=false;}});
      poll();
    }catch(_){
      if(mounted)setState((){state=null;keyInput.clear();notice='Conexión personal no disponible. Revisa Internet o consulta al administrador.';});
    }finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> mutate(String method,Map<String,dynamic> body)async{
    if(busy)return;
    setState((){busy=true;notice=null;keyInput.clear();own=false;same=false;});
    try{
      await widget.request('garmin-connection/',method,body);
    }catch(_){
      if(mounted)setState(()=>notice='No se pudo solicitar la operación. Reintenta más tarde.');
      return;
    }finally{if(mounted)setState(()=>busy=false);}
    if(mounted)await refresh();
  }
  Future<void> disconnect()async{
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Desconectar Garmin'),
      content:const Text('Se retirará la clave de esta cuenta y se detendrá su sincronización. Las actividades ya importadas se conservan.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Desconectar'))]));
    if(ok==true&&mounted)await mutate('DELETE',{'confirm':true});
  }
  @override Widget build(BuildContext context){
    const labels={'verified':'Conexión válida','not_connected':'Sin conectar','rejected':'Clave rechazada',
      'verification_due':'Pendiente de verificar','retry':'Garmin no disponible temporalmente','disconnect_pending':'Desconexión pendiente'};
    final job=state?['job']?['status'];
    return Scaffold(appBar:AppBar(title:const Text('Conexión Garmin')),
      body:ListView(padding:const EdgeInsets.all(16),children:[
        if(busy)const LinearProgressIndicator(),
        if(notice!=null)Text(notice!),
        if(state!=null)...[
          Card(child:ListTile(leading:Icon(state?['status']=='verified'?Icons.check_circle_outline:Icons.sync),
            title:Text(labels[state?['status']]??'Estado no disponible'),
            subtitle:Text(pending?'Operación en segundo plano':job=='rejected'?'Garmin rechazó la clave.':['partial','retry','unavailable','cancelled'].contains(job)?'La operación no terminó correctamente. Reintenta o consulta al administrador.':'La clave no se muestra en pantalla.'))),
          if(showKey)...[
            TextField(key:const ValueKey('garmin-api-key'),controller:keyInput,enabled:!busy,obscureText:true,autocorrect:false,enableSuggestions:false,maxLength:4096,
              decoration:const InputDecoration(labelText:'Clave personal API Garmin',counterText:''),onChanged:(_)=>setState((){})),
            CheckboxListTile(value:own,onChanged:busy?null:(v)=>setState(()=>own=v==true),title:const Text('La clave pertenece a mi propia cuenta Garmin.')),
            CheckboxListTile(value:same,onChanged:busy?null:(v)=>setState(()=>same=v==true),title:const Text('Si ya tengo actividades importadas, confirmo que la clave corresponde a esa misma cuenta Garmin.')),
            FilledButton(onPressed:busy||!own||!validKey?null:()=>mutate('POST',{
              'operation':'connect','api_key':keyInput.text.trim(),'own_account_confirmed':true,'same_account_confirmed':same,
            }),child:const Text('Conectar y verificar')),
          ],
          if(!pending&&state?['can_recheck']==true)OutlinedButton(onPressed:busy?null:()=>mutate('POST',{'operation':'recheck'}),child:const Text('Verificar conexión')),
          if(!pending&&state?['status']!='not_connected')TextButton(onPressed:busy?null:disconnect,child:const Text('Desconectar Garmin')),
          const Text('La comprobación se realiza en el servidor. No compartas tu clave por chat. La autorización de recuperación Garmin se gestiona por separado en Entrenador.'),
        ],
        OutlinedButton(onPressed:busy?null:refresh,child:const Text('Actualizar estado')),
      ]));
  }
}
