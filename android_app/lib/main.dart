import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;

void main() => runApp(const CyclingApp());
class CyclingApp extends StatelessWidget {
  const CyclingApp({super.key});
  @override Widget build(BuildContext context) => MaterialApp(
    title: 'Arroyobeers-fit', debugShowCheckedModeBanner: false,
    theme: ThemeData(useMaterial3: true, colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff136b54)), scaffoldBackgroundColor: const Color(0xfff4f6f5)),
    home: const ClubHome(),
  );
}
class Api {
  String base = '';
  String token = '';
  Future<dynamic> call(String path, {String method='GET', Map<String,dynamic>? body}) async {
    final req=http.Request(method,Uri.parse('$base/api/$path'));
    req.headers['Content-Type']='application/json';
    if(token.isNotEmpty) req.headers['Authorization']='Token $token';
    if(body!=null) req.body=jsonEncode(body);
    final res=await http.Response.fromStream(await req.send().timeout(const Duration(seconds:15))).timeout(const Duration(seconds:15));
    if(res.statusCode<200 || res.statusCode>=300) throw Exception('HTTP ${res.statusCode}: ${utf8.decode(res.bodyBytes)}');
    return res.bodyBytes.isEmpty ? null : jsonDecode(utf8.decode(res.bodyBytes));
  }
}
class ClubHome extends StatefulWidget {
  const ClubHome({super.key});
  @override State<ClubHome> createState()=>_ClubHomeState();
}
class _ClubHomeState extends State<ClubHome> {
  final api=Api();
  final server=TextEditingController(text:kDebugMode ? 'http://10.0.2.2:8000' : 'https://');
  final username=TextEditingController(), password=TextEditingController();
  final question=TextEditingController();
  bool busy=false;
  bool demo=false;
  String? error;
  int tab=0;
  Map<String,dynamic> dashboard={};
  List<dynamic> entries=[];
  String coach='';
  final names=['Inicio','Actividad','Plan','Entrenador','Club'];
  final paths=['','activities/','workouts/','','events/'];
  @override void dispose(){for(final c in [server,username,password,question]){c.dispose();}super.dispose();}
  Future<void> run(Future<void> Function() task) async {
    if(busy)return;
    setState((){busy=true;error=null;});
    try{await task();}catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> login() =>run(()async{
    final uri=Uri.tryParse(server.text.trim());
    if(uri==null||uri.host.isEmpty||!(uri.scheme=='https'||(kDebugMode&&uri.scheme=='http'))||uri.userInfo.isNotEmpty||uri.hasQuery||uri.hasFragment)throw Exception('Introduce una URL HTTPS válida (HTTP solo en desarrollo).');
    api.base=uri.toString().replaceFirst(RegExp(r'/+$'),'');
    final response=await api.call('login/',method:'POST',body:{'username':username.text.trim(),'password':password.text});
    api.token=response['token'];password.clear();
    try {await load();}catch(e){api.token='';rethrow;}
  });
  void loadDemo(){
    final today=DateTime.now().toIso8601String().substring(0,10);
    if(tab==0){
      dashboard={'username':'Ciclista demo','profile':{'ftp':230,'weekly_hours':8,'goals':'Ejemplo ficticio','availability':'Ejemplo ficticio'},'week':{'minutes':180,'distance_km':72,'tss_known':123,'tss_coverage':2,'activities':2},'next_workout':{'title':'Rodillo (ejemplo)','date':today,'minutes':60}};
    }else if(tab==1){
      entries=[{'id':1,'title':'Salida de demostración','date':today,'minutes':120,'distance_km':52,'metrics':{'tss':80}},{'id':2,'title':'Rodillo de demostración','date':today,'minutes':60,'distance_km':20,'metrics':{'tss':43}}];
    }else if(tab==2){
      entries=[{'id':1,'title':'Rodillo (ejemplo)','date':today,'minutes':60,'description':'Sesión ficticia, no es una recomendación.','completed':false}];
    }else if(tab==4){
      entries=[{'id':1,'title':'Salida de club (ejemplo)','date':today,'distance_km':65,'attendance':8,'joined':false,'notes':'Evento ficticio.'}];
    }
  }
  void enterDemo(){
    setState((){demo=true;tab=0;error=null;question.clear();coach='';loadDemo();});
  }
  Future<void> load()async{
    if(demo){loadDemo();return;}
    if(tab==0){dashboard=Map<String,dynamic>.from(await api.call('dashboard/'));}
    else if(paths[tab].isNotEmpty){entries=List<dynamic>.from(await api.call(paths[tab]));}
  }
  Future<void> logout()=>run(()async{
    if(!demo) await api.call('logout/',method:'POST');
    demo=false;
    api.token='';dashboard={};entries=[];coach='';question.clear();tab=0;
  });
  Widget field(TextEditingController c,String label,{bool secret=false})=>TextField(controller:c,obscureText:secret,decoration:InputDecoration(labelText:label,border:const OutlineInputBorder()));
  Widget card(String title,String value,String caption)=>Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[Text(title,style:Theme.of(context).textTheme.labelLarge),const SizedBox(height:8),Text(value,style:Theme.of(context).textTheme.headlineSmall),Text(caption)])));
  Widget home(){
    final p=dashboard['profile']??{},w=dashboard['week']??{},next=dashboard['next_workout'];
    return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text('Hola, ${dashboard['username']??''}',style:Theme.of(context).textTheme.headlineMedium),
      const SizedBox(height:8),const Text('Últimos 7 días'),
      LayoutBuilder(builder:(context,constraints)=>Wrap(spacing:8,runSpacing:8,children:[for(final tile in [
        card('FTP','${p['ftp']??'—'} W','Perfil'),
        card('Tiempo','${w['minutes']??0} min','Entrenamiento'),
        card('Distancia','${w['distance_km']??0} km','Registrada'),
        card('Carga TSS','${w['tss_known']??'—'}','${w['tss_coverage']??0}/${w['activities']??0} sesiones'),
      ]) SizedBox(width:(constraints.maxWidth-8)/2,child:tile)])),
      const SizedBox(height:12),Text('Próxima sesión',style:Theme.of(context).textTheme.titleLarge),
      Card(child:ListTile(leading:const Icon(Icons.directions_bike),title:Text(next?['title']??'Sin sesiones previstas'),subtitle:Text(next==null?'Añade una sesión desde Plan':'${next['date']} · ${next['minutes']} min'))),
      const SizedBox(height:12),OutlinedButton.icon(onPressed:busy||demo?null:editProfile,icon:const Icon(Icons.edit),label:const Text('Editar perfil')),
      const SizedBox(height:12),const Text('Garmin y ChatGPT: integración real pendiente. No introduzcas credenciales externas.')
    ]);
  }
  Future<void> editProfile()async{
    final p=dashboard['profile']??{};
    final ftp=TextEditingController(text:'${p['ftp']??230}'), goals=TextEditingController(text:p['goals']??''), weekly=TextEditingController(text:'${p['weekly_hours']??7}'), availability=TextEditingController(text:p['availability']??'');
    final save=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Perfil deportivo'),content:SingleChildScrollView(child:Column(children:[field(ftp,'FTP (W)'),const SizedBox(height:8),field(weekly,'Horas semanales'),const SizedBox(height:8),field(goals,'Objetivos'),const SizedBox(height:8),field(availability,'Disponibilidad')])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Guardar'))]));
    final body={'ftp':int.tryParse(ftp.text),'weekly_hours':weekly.text,'goals':goals.text,'availability':availability.text};
    for(final c in [ftp,goals,weekly,availability]){c.dispose();}
    if(save==true) await run(()async{await api.call('profile/',method:'PATCH',body:body);await load();});
  }
  Future<void> addEntry() async{
    final title=TextEditingController(), mins=TextEditingController(text:'60'), date=TextEditingController(text:DateTime.now().toIso8601String().substring(0,10)), note=TextEditingController(), dist=TextEditingController(text:'0'), np=TextEditingController(), ftp=TextEditingController();
    final activity=tab==1;
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:Text(activity?'Nueva actividad':'Nueva sesión'),content:SingleChildScrollView(child:Column(children:[for(final f in [field(title,'Título'),field(date,'Fecha AAAA-MM-DD'),field(mins,'Minutos'),if(activity)...[field(dist,'Distancia km'),field(np,'Potencia normalizada W (opcional)'),field(ftp,'FTP al realizarla W (opcional)')]else field(note,'Descripción')]) Padding(padding:const EdgeInsets.only(bottom:10),child:f)])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Guardar'))]));
    final body=<String,dynamic>{'title':title.text,'date':date.text,'minutes':int.tryParse(mins.text),if(activity)...{'distance_km':double.tryParse(dist.text),'normalized_power':int.tryParse(np.text),'ftp_at_activity':int.tryParse(ftp.text)}else 'description':note.text};
    for(final c in [title,mins,date,note,dist,np,ftp]){c.dispose();}
    if(ok==true)await run(()async{await api.call(paths[tab],method:'POST',body:body);await load();});
  }
  Widget feed()=>Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    Wrap(spacing:12,runSpacing:8,alignment:WrapAlignment.spaceBetween,crossAxisAlignment:WrapCrossAlignment.center,children:[Text(names[tab],style:Theme.of(context).textTheme.headlineMedium),if(tab!=4) FilledButton.icon(onPressed:busy||demo?null:addEntry,icon:const Icon(Icons.add),label:const Text('Añadir'))]),
    if(entries.isEmpty)const Padding(padding:EdgeInsets.all(20),child:Text('Todavía no hay registros.')),
    for(final e in entries) Card(child:ListTile(title:Text(e['title']),subtitle:Text(tab==1?'${e['date']} · ${e['minutes']} min · ${e['distance_km']} km\nTSS: ${e['metrics']?['tss']??'No disponible'}':tab==2?'${e['date']} · ${e['minutes']} min\n${e['description']}':'${e['date']} · ${e['distance_km']} km · ${e['attendance']} inscritos\n${e['notes']}'),trailing:tab==2?Checkbox(value:e['completed'],onChanged:busy||demo?null:(v)=>run(()async{await api.call('workouts/${e['id']}/',method:'PATCH',body:{'completed':v});await load();})):tab==4?TextButton(onPressed:busy||demo?null:()=>run(()async{await api.call('events/${e['id']}/attendance/',method:'POST',body:{'joined':!e['joined']});await load();}),child:Text(e['joined']?'Salir':'Apuntarme')):null)),
  ]);
  Widget coachPage()=>Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    Text('Entrenador',style:Theme.of(context).textTheme.headlineMedium),const SizedBox(height:8),
    const Text('Versión experimental: prepara un contexto con tus datos. No llama todavía a ChatGPT ni genera consejos automáticos.'),
    const SizedBox(height:12),field(question,'Pregunta para el entrenador'),const SizedBox(height:12),
    FilledButton(onPressed:busy?null:()=>run(()async{final r=demo?{'mode':'demo','question':question.text,'notice':'Datos ficticios; no se ha consultado ninguna IA.'}:await api.call('coach-context/',method:'POST',body:{'question':question.text});coach=const JsonEncoder.withIndent('  ').convert(r);}),child:const Text('Preparar contexto')),
    if(coach.isNotEmpty)...[const SizedBox(height:16),Text(demo?'Contexto de ejemplo sin datos reales.':'Contiene datos deportivos personales. Revisa antes de compartir.'),OutlinedButton.icon(onPressed:()=>Clipboard.setData(ClipboardData(text:coach)),icon:const Icon(Icons.copy),label:const Text('Copiar contexto')),SelectableText(coach)]
  ]);
  @override Widget build(BuildContext context){
    final logged=demo||api.token.isNotEmpty;
    return Scaffold(appBar:AppBar(title:const Text('Arroyobeers-fit'),actions:[if(logged)IconButton(icon:const Icon(Icons.logout),onPressed:busy?null:logout,tooltip:'Cerrar sesión')]),
      body:SafeArea(child:ListView(padding:const EdgeInsets.all(16),children:[
        if(busy)const LinearProgressIndicator(),
        if(demo) const Card(child:Padding(padding:EdgeInsets.all(12),child:Text('MODO DEMO · Datos ficticios · Sin conexión · Solo lectura'))),
        if(error!=null) Card(color:Theme.of(context).colorScheme.errorContainer,child:Padding(padding:const EdgeInsets.all(12),child:Text(error!))),
        if(!logged)...[const Icon(Icons.directions_bike,size:64),const SizedBox(height:16),Text('Tu club, tus datos',style:Theme.of(context).textTheme.headlineMedium),const SizedBox(height:16),field(server,'Servidor'),const SizedBox(height:12),field(username,'Usuario'),const SizedBox(height:12),field(password,'Contraseña',secret:true),const SizedBox(height:12),FilledButton(onPressed:busy?null:login,child:const Text('Entrar')),const SizedBox(height:8),OutlinedButton(onPressed:busy?null:enterDemo,child:const Text('Probar demostración sin conexión'))]
        else if(tab==0)home() else if(tab==3)coachPage() else feed()
      ])),
      bottomNavigationBar:logged?NavigationBar(selectedIndex:tab,onDestinationSelected:busy?null:(i)=>run(()async{tab=i;entries=[];await load();}),destinations:const [
        NavigationDestination(icon:Icon(Icons.home_outlined),label:'Inicio'),NavigationDestination(icon:Icon(Icons.directions_bike),label:'Actividad'),NavigationDestination(icon:Icon(Icons.calendar_month),label:'Plan'),NavigationDestination(icon:Icon(Icons.chat_bubble_outline),label:'Entrenador'),NavigationDestination(icon:Icon(Icons.groups_outlined),label:'Club')]):null);
  }
}
