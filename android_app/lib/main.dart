import 'local_coach.dart';
import 'user_guide.dart';
import 'training_focus.dart';
import 'session.dart';
import 'training_overview.dart';
import 'wellbeing.dart';
import 'coach_history.dart';
import 'coach_reply.dart';
import 'dart:convert';
import 'performance.dart';
import 'demo_performance.dart';
import 'athlete.dart';
import 'calendar.dart';
import 'steps.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:file_picker/file_picker.dart';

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
  Future<void> Function()? onUnauthorized;
  final http.Client? client;
  Api({this.client});
  Future<http.StreamedResponse> send(http.BaseRequest request, Duration timeout) {
    request.followRedirects=false;
    return (client == null ? request.send() : client!.send(request)).timeout(timeout);
  }
  Future<void> checkSession(int status, String sentToken) async {
    if(status==401 && sentToken.isNotEmpty && token==sentToken){
      token='';
      await onUnauthorized?.call();
      throw const SessionExpired();
    }
  }
  Future<Map<String,dynamic>> importFit(String filePath,String? ftp) async {
    if(Uri.parse(base).scheme!='https')throw Exception('Importa datos reales únicamente con un servidor HTTPS.');
    final request=http.MultipartRequest('POST',Uri.parse('$base/api/activities/import-fit/'));
    final sentToken=token;
    request.headers['Authorization']='Token $sentToken';
    if(ftp!=null&&ftp.isNotEmpty)request.fields['ftp_at_activity']=ftp;
    request.files.add(await http.MultipartFile.fromPath('file',filePath,filename:'activity.fit'));
    final response=await http.Response.fromStream(await send(request,const Duration(seconds:60))).timeout(const Duration(seconds:60));
    await checkSession(response.statusCode,sentToken);
    final result=jsonDecode(utf8.decode(response.bodyBytes));
    if(response.statusCode<200||response.statusCode>=300)throw Exception(result['detail']??'No se pudo importar el FIT.');
    return Map<String,dynamic>.from(result);
  }
  Future<bool> saveWorkoutFit(int id) async {
    if(Uri.parse(base).scheme!='https')throw Exception('Se requiere HTTPS para descargar entrenamientos personales.');
    final request=http.Request('GET',Uri.parse('$base/api/workouts/$id/fit/'))..followRedirects=false;
    final sentToken=token;
    request.headers['Authorization']='Token $sentToken';
    final response=await http.Response.fromStream(await send(request,const Duration(seconds:30))).timeout(const Duration(seconds:30));
    await checkSession(response.statusCode,sentToken);
    if(response.statusCode!=200)throw Exception('No se pudo generar el FIT: HTTP ${response.statusCode}.');
    final name=RegExp(r'filename="([0-9]{8}-[a-f0-9]{8}[.]fit)"').firstMatch(response.headers['content-disposition']??'')?.group(1);
    if(name==null||response.bodyBytes.length<14||response.bodyBytes.length>1048576||ascii.decode(response.bodyBytes.sublist(8,12),allowInvalid:true)!='.FIT')throw Exception('Respuesta FIT inválida.');
    return await const MethodChannel('arroyobeers/external').invokeMethod<bool>('saveFit',{'name':name,'bytes':response.bodyBytes})??false;
  }
  Future<dynamic> call(String path, {String method='GET', Map<String,dynamic>? body}) async {
    final req=http.Request(method,Uri.parse('$base/api/$path'));
    req.headers['Content-Type']='application/json';
    final sentToken=token;
    if(sentToken.isNotEmpty) req.headers['Authorization']='Token $sentToken';
    if(body!=null) req.body=jsonEncode(body);
    final res=await http.Response.fromStream(await send(req,const Duration(seconds:15))).timeout(const Duration(seconds:15));
    await checkSession(res.statusCode,sentToken);
    if(res.statusCode<200 || res.statusCode>=300) throw Exception('HTTP ${res.statusCode}: ${utf8.decode(res.bodyBytes)}');
    return res.bodyBytes.isEmpty ? null : jsonDecode(utf8.decode(res.bodyBytes));
  }
}
class ClubHome extends StatefulWidget {
  const ClubHome({super.key,this.client});
  final http.Client? client;
  @override State<ClubHome> createState()=>_ClubHomeState();
}
class _ClubHomeState extends State<ClubHome> {
  late final api=Api(client:widget.client);
  final sessionStore=SessionStore();
  final server=TextEditingController(text:clubServer);
  bool remember=true, restoring=true;
  SavedSession? pendingSession;
  final username=TextEditingController(), password=TextEditingController();
  final question=TextEditingController(),feedback=TextEditingController(),planJson=TextEditingController();
  String coachTask='review';
  bool includeWellbeing=false;
  Map<String,dynamic>? planPreview;
  Map<String,dynamic>? pendingPlan;
  bool busy=false;
  bool demo=false;
  String? error, planError, replySummary, queryError;
  bool reviewingPlan=false;
  final replyResultKey=GlobalKey();
  int tab=0;
  Map<String,dynamic> dashboard={};
  List<dynamic> entries=[];
  String coach='';
  bool showingCoachHistory=false;
  List<dynamic> coachNotes=[];
  final selectedNotes=<int>{};
  bool showingPerformance=false;
  bool showingCompetitions=false;
  bool showingCalendar=false,showingSeason=false;
  List<dynamic> competitions=[];
  int performanceDays=30;
  Map<String,dynamic> performanceData={};
  final names=['Inicio','Actividad','Plan','Entrenador','Club'];
  final paths=['','activities/','workouts/','','events/'];
  @override void initState(){
    super.initState();
    api.onUnauthorized=forgetExpired;
    restoreSession();
  }
  Future<void> forgetExpired() async {
    pendingSession=null;
    if(mounted)resetAccount();
    try {await sessionStore.clear();}
    catch(_){if(mounted)setState(()=>error='No se pudo borrar la sesión protegida. Borra los datos de la app desde Android.');}
    if(mounted)setState(()=>error=error??const SessionExpired().toString());
  }
  Future<void> restoreSession() async {
    try {
      final saved=await sessionStore.read();
      if(!mounted)return;
      if(saved!=null){
        pendingSession=saved;
        server.text=saved.base;
        username.text=saved.username;
        await resumeSession();
      }
    } on MissingPluginException {
      // Non-Android / widget tests: no persistent credentials.
    } catch(_) {
      if(mounted)setState(()=>error='No se pudo leer la sesión protegida. Entra de nuevo.');
    } finally {
      if(mounted)setState(()=>restoring=false);
    }
  }
  Future<void> resumeSession() async {
    final saved=pendingSession;
    if(saved==null)return;
    api.base=saved.base;api.token=saved.token;
    try {
      await load();
      pendingSession=null;
    } on SessionExpired {
      // The API has already erased the revoked session.
    } catch(_) {
      api.token='';
      if(mounted)setState(()=>error='No se pudo conectar. Reintenta o entra con otra cuenta.');
    }
  }
  @override void dispose(){for(final c in [server,username,password,question,feedback,planJson]){c.dispose();}super.dispose();}
  Future<void> run(Future<void> Function() task) async {
    if(busy)return;
    setState((){busy=true;error=null;});
    try{await task();}catch(e){if(mounted)setState(()=>error=e.toString());}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> login() =>run(()async{
    final origin=serverOrigin(server.text,allowHttp:kDebugMode);
    if(origin==null)throw Exception('Introduce una URL HTTPS válida, sin rutas ni parámetros.');
    if(origin.startsWith('http:')&&username.text.trim()!='demo')throw Exception('Las cuentas personales requieren HTTPS.');
    // Clear the old account before changing server or username.
    try {await sessionStore.clear();} on MissingPluginException { /* non-Android */ }
    pendingSession=null;
    api.base=origin;
    final response=await api.call('login/',method:'POST',body:{'username':username.text.trim(),'password':password.text});
    api.token=response['token'];password.clear();
    try {await load();}catch(e){api.token='';rethrow;}
    if(remember && origin.startsWith('https:') && username.text.trim()!='demo'){
      try {await sessionStore.write(SavedSession(origin,username.text.trim(),api.token));}
      catch(_){error='Sesión iniciada, pero Android no pudo guardarla de forma segura.';}
    }
  });
  void loadDemo(){
    final today=DateTime.now().toIso8601String().substring(0,10);
    if(tab==0){
      final overview=demoOverview(DateTime.parse(today));
      dashboard={'username':'Ciclista demo','profile':{'ftp':230,'weekly_hours':8,'goals':'Ejemplo ficticio','availability':'Ejemplo ficticio'},'week':overview['current'],'overview':overview,
        'training_focus':demoFocus(DateTime.parse(today)),
        'wellbeing':{'today':today,'records':[{'date':today,'sleep':4,'legs':3,'stress':null,'motivation':4}]},
        'next_workout':{'title':'Rodillo (ejemplo)','date':today,'minutes':60}};
    }else if(tab==1){
      entries=[{'id':1,'title':'Salida de demostración','date':today,'minutes':120,'distance_km':52,'metrics':{'tss':80}},{'id':2,'title':'Rodillo de demostración','date':today,'minutes':60,'distance_km':20,'metrics':{'tss':43}}];
    }else if(tab==2){
      entries=[{'id':1,'title':'Rodillo (ejemplo)','date':today,'minutes':60,'description':'Sesión ficticia, no es una recomendación.','completed':false}];
    }else if(tab==4){
      entries=[{'id':1,'title':'Salida de club (ejemplo)','date':today,'distance_km':65,'attendance':8,'joined':false,'notes':'Evento ficticio.'}];
    }
  }
  void enterDemo(){
    setState((){demo=true;tab=0;error=null;question.clear();feedback.clear();clearReply();coachTask='review';includeWellbeing=false;coach='';queryError=null;loadDemo();});
  }
  Future<void> load()async{
    if(demo){loadDemo();return;}
    if(tab==0){dashboard=Map<String,dynamic>.from(await api.call('dashboard/'));}
    else if(paths[tab].isNotEmpty){entries=List<dynamic>.from(await api.call(paths[tab]));}
  }
  void resetAccount(){
    demo=false;showingCoachHistory=false;coachNotes=[];selectedNotes.clear();showingPerformance=false;showingCompetitions=false;showingCalendar=false;showingSeason=false;competitions=[];performanceData={};
    api.token='';dashboard={};entries=[];coach='';question.clear();feedback.clear();clearReply();password.clear();coachTask='review';includeWellbeing=false;queryError=null;tab=0;
  }
  Future<void> logout()=>run(()async{
    if(demo){resetAccount();return;}
    pendingSession=null;
    bool cleared=true;
    try {await sessionStore.clear();} catch(_){cleared=false;}
    bool revoked=true;
    try {await api.call('logout/',method:'POST');} on SessionExpired {
      // Already invalid.
    } catch(_){revoked=false;}
    resetAccount();
    if(!cleared)error='No se pudo borrar la sesión guardada. Borra los datos de la app desde Android.';
    else if(!revoked)error='Sesión cerrada en este móvil. No se pudo revocar en el servidor por falta de conexión.';
  });
  Future<void> forgetSaved()=>run(()async{
    await sessionStore.clear();
    pendingSession=null;resetAccount();
  });
  Widget field(TextEditingController c,String label,{bool secret=false})=>TextField(controller:c,obscureText:secret,decoration:InputDecoration(labelText:label,border:const OutlineInputBorder()));
  Widget card(String title,String value,String caption)=>Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[Text(title,style:Theme.of(context).textTheme.labelLarge),const SizedBox(height:8),Text(value,style:Theme.of(context).textTheme.headlineSmall),Text(caption)])));
  Future<void> openPerformance(int days)=>run(()async{
    performanceData=demo?demoPerformance(days):Map<String,dynamic>.from(await api.call('performance/?days=$days'));
    performanceDays=days;showingPerformance=true;
  });
  Future<void> registerFtp()async{
    final date=TextEditingController(text:DateTime.now().toIso8601String().substring(0,10));
    final watts=TextEditingController();
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('FTP histórico'),
      content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[field(date,'Vigente desde AAAA-MM-DD'),const SizedBox(height:12),field(watts,'FTP en W'),const Text('Se aplicará desde esa fecha hasta el próximo FTP registrado. El FTP específico de una actividad tiene prioridad.')])),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Guardar'))]));
    final body={'date':date.text,'watts':int.tryParse(watts.text)};
    date.dispose();watts.dispose();
    if(confirmed==true) await run(()async{
      await api.call('ftp-history/',method:'POST',body:body);
      performanceData=Map<String,dynamic>.from(await api.call('performance/?days=$performanceDays'));
    });
  }
  Future<void> registerHr()async{
    final date=TextEditingController(text:DateTime.now().toIso8601String().substring(0,10));
    final vt1=TextEditingController(),vt2=TextEditingController();
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Umbrales cardíacos'),
      content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
        const Text('Registra pulsaciones conocidas en tus dos umbrales de ciclismo. No uses estimaciones por edad. Si solo conoces un umbral, deja esta configuración pendiente.'),
        const SizedBox(height:12),field(date,'Vigentes desde AAAA-MM-DD'),const SizedBox(height:8),field(vt1,'Primer umbral (ppm)'),const SizedBox(height:8),field(vt2,'Segundo umbral (ppm)')])),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Guardar'))]));
    final body={'date':date.text,'vt1_bpm':int.tryParse(vt1.text),'vt2_bpm':int.tryParse(vt2.text)};
    date.dispose();vt1.dispose();vt2.dispose();
    if(confirmed==true)await run(()async{
      await api.call('hr-thresholds/',method:'POST',body:body);
      performanceData=Map<String,dynamic>.from(await api.call('performance/?days=$performanceDays'));
    });
  }
  Widget home(){
    if(showingPerformance)return PerformancePanel(data:performanceData,days:performanceDays,onPeriod:busy?null:openPerformance,onFtp:busy||demo?null:registerFtp,onHr:busy||demo?null:registerHr,onBack:()=>setState(()=>showingPerformance=false));
    final p=dashboard['profile']??{},w=dashboard['week']??{},next=dashboard['next_workout'];
    final wellbeing=dashboard['wellbeing'];
    return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Container(
        width:double.infinity,padding:const EdgeInsets.all(20),
        decoration:BoxDecoration(color:const Color(0xff104b40),borderRadius:BorderRadius.circular(20)),
        child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text('Hola, ${dashboard['username']??''}',style:Theme.of(context).textTheme.headlineSmall?.copyWith(color:Colors.white)),
          const SizedBox(height:12),
          const Text('Últimos 7 días',style:TextStyle(color:Colors.white70)),
          const SizedBox(height:6),
          Text('${hours(w['minutes'])} h',style:const TextStyle(color:Colors.white,fontSize:36,fontWeight:FontWeight.w700)),
          Text("${w['activities']??0} actividades · ${w['distance_km']??0} km",style:const TextStyle(color:Colors.white)),
        ])),
      const SizedBox(height:8),
      LayoutBuilder(builder:(context,constraints)=>Wrap(spacing:8,runSpacing:8,children:[for(final tile in [
        card('FTP',p['ftp']==null?'—':'${p['ftp']} W','Perfil (no histórico)'),
        card('Carga TSS','${w['tss_known']??'—'}','${w['tss_coverage']??0}/${w['activities']??0} sesiones'),
      ]) SizedBox(width:(constraints.maxWidth-8)/2,child:tile)])),
      const SizedBox(height:8),
      FilledButton.icon(onPressed:busy?null:()=>openPerformance(30),icon:const Icon(Icons.insights),label:const Text('Ver rendimiento')),
      if(dashboard['training_focus'] is Map)TrainingFocus(data:dashboard['training_focus'],onCoach:busy?null:focusCoach,onGoals:busy?null:()=>openCompetitions(fromHome:true)),
      if(dashboard['overview'] is Map)TrainingOverview(data:dashboard['overview']),
      if(wellbeing is Map)WellbeingCard(data:wellbeing,onEdit:busy||demo?null:editWellbeing,onDelete:busy||demo?null:deleteWellbeing,onCoach:busy?null:recoveryCoach),
      const SizedBox(height:12),Text('Próxima sesión',style:Theme.of(context).textTheme.titleLarge),
      Card(child:ListTile(leading:const Icon(Icons.directions_bike),title:Text(next?['title']??'Sin sesiones previstas'),subtitle:Text(next==null?'Añade una sesión desde Plan':'${next['date']} · ${next['minutes']} min'))),
      const SizedBox(height:12),OutlinedButton.icon(onPressed:busy||demo?null:editProfile,icon:const Icon(Icons.edit),label:const Text('Editar perfil')),
      const SizedBox(height:12),Text(dashboard['integrations']?['garmin']=='personal_imported'?'Garmin: actividades sincronizadas por el servidor. ChatGPT: consulta voluntaria desde Entrenador.':'Garmin: sin datos conectados. Entrenador: consulta con tu cuenta de ChatGPT.')
    ]);
  }
  Future<void> editWellbeing()async{
    final data=await wellbeingDialog(context,Map.from(dashboard['wellbeing']??{}));
    if(data!=null&&mounted)await run(()async{
      dashboard['wellbeing']=await api.call('wellbeing/',method:'POST',body:data);
      coach='';
    });
  }
  Future<void> deleteWellbeing(String day)async{
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:Text(day=='all'?'Borrar todo el diario':'Borrar registro'),
      content:const Text('Se eliminará de tu cuenta. Esta acción no elimina las copias de seguridad existentes ni los informes que ya hayas compartido.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Eliminar'))]));
    if(ok==true&&mounted)await run(()async{
      dashboard['wellbeing']=await api.call('wellbeing/?date=${Uri.encodeQueryComponent(day)}',method:'DELETE');
      coach='';
    });
  }
  Future<void> openLocalCoach() async {
    final saved=await Navigator.push<bool>(context,MaterialPageRoute(builder:(_)=>LocalCoachPage(
      demo:demo,request:(body) async=>Map<String,dynamic>.from(await api.call('local-coach/',method:'POST',body:body)),
    )));
    if(saved==true&&mounted&&api.token.isNotEmpty)await run(()async{
      tab=2;showingCompetitions=false;showingCalendar=false;showingSeason=false;entries=[];await load();
    });
  }
  void focusCoach(String task,String query){
    if(task=='adapt'){openLocalCoach();return;}
    setState((){
      tab=3;showingCoachHistory=false;showingPerformance=false;coachTask=task;includeWellbeing=false;
      question.text=query;feedback.clear();coach='';queryError=null;clearReply();
    });
  }
  void recoveryCoach(){
    setState((){
      tab=3;showingCoachHistory=false;showingPerformance=false;coachTask='review';includeWellbeing=false;
      question.text='Revisa mi carga reciente y mis sensaciones si las he incluido. ¿Qué información falta para adaptar el entrenamiento y la recuperación?';
      coach='';
    });
  }
  Future<void> editProfile()async{
    final body=await athleteDialog(context,Map.from(dashboard['profile']??{}),'profile');
    if(body!=null&&mounted)await run(()async{await api.call('profile/',method:'PATCH',body:body);coach='';await load();});
  }
  Future<void> openCompetitions({bool fromHome=false})=>run(()async{
    if(fromHome){tab=2;showingPerformance=false;showingCalendar=false;showingSeason=false;entries=[];await load();}
    competitions=demo?[{'id':1,'title':'Competición de ejemplo','date':DateTime.now().toIso8601String().substring(0,10),'discipline':'mtb','distance_km':70,'elevation_m':1500,'priority':'A','notes':'Datos ficticios.'}]:List<dynamic>.from(await api.call('competitions/'));
    showingCompetitions=true;
  });
  Future<void> editCompetition([Map? row])async{
    final body=await athleteDialog(context,row??{},'competition');
    if(body!=null&&mounted)await run(()async{
      await api.call(row==null?'competitions/':'competitions/${row['id']}/',method:row==null?'POST':'PATCH',body:body);
      competitions=List<dynamic>.from(await api.call('competitions/'));coach='';
    });
  }
  Future<void> deleteCompetition(Map row)async{
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Eliminar competición'),content:Text('¿Eliminar ${row['title']} de tus objetivos?'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Eliminar'))]));
    if(ok==true&&mounted)await run(()async{await api.call('competitions/${row['id']}/',method:'DELETE');competitions=List<dynamic>.from(await api.call('competitions/'));coach='';});
  }
  Future<void> editFeedback(Map row)async{
    final body=await athleteDialog(context,row,'feedback');
    if(body!=null&&mounted)await run(()async{await api.call('workouts/${row['id']}/',method:'PATCH',body:body);coach='';await load();});
  }
  Widget competitionPage()=>Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    TextButton.icon(onPressed:busy?null:()=>setState(()=>showingCompetitions=false),icon:const Icon(Icons.arrow_back),label:const Text('Volver a Plan')),
    Text('Mis competiciones',style:Theme.of(context).textTheme.headlineMedium),
    const Text('Objetivos privados, distintos de las salidas del club.'),
    FilledButton.icon(key:const ValueKey('new-competition'),onPressed:busy||demo?null:()=>editCompetition(),icon:const Icon(Icons.add),label:const Text('Añadir competición')),
    if(competitions.isEmpty)const Text('Todavía no tienes competiciones.'),
    for(final e in competitions)Card(child:ListTile(
      leading:const Icon(Icons.flag_outlined),title:Text(e['title']),
      subtitle:Text("${e['date']} · ${disciplines[e['discipline']]??e['discipline']} · Prioridad ${e['priority']}\n${e['distance_km']??'—'} km · ${e['elevation_m']??'—'} m+\n${e['notes']??''}"),
      trailing:PopupMenuButton<String>(enabled:!busy&&!demo,onSelected:(v){if(v=='edit'){editCompetition(e);}else{deleteCompetition(e);}},itemBuilder:(_)=>const [PopupMenuItem(value:'edit',child:Text('Editar')),PopupMenuItem(value:'delete',child:Text('Eliminar'))]))),
  ]);
  Future<void> addEntry() async{
    final title=TextEditingController(), mins=TextEditingController(text:'60'), date=TextEditingController(text:DateTime.now().toIso8601String().substring(0,10)), note=TextEditingController(), dist=TextEditingController(text:'0'), np=TextEditingController(), ftp=TextEditingController();
    final activity=tab==1;
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:Text(activity?'Nueva actividad':'Nueva sesión'),content:SingleChildScrollView(child:Column(children:[for(final f in [field(title,'Título'),field(date,'Fecha AAAA-MM-DD'),field(mins,'Minutos'),if(activity)...[field(dist,'Distancia km'),field(np,'Potencia normalizada W (opcional)'),field(ftp,'FTP al realizarla W (opcional)')]else field(note,'Descripción')]) Padding(padding:const EdgeInsets.only(bottom:10),child:f)])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Guardar'))]));
    final body=<String,dynamic>{'title':title.text,'date':date.text,'minutes':int.tryParse(mins.text),if(activity)...{'distance_km':double.tryParse(dist.text),'normalized_power':int.tryParse(np.text),'ftp_at_activity':int.tryParse(ftp.text)}else 'description':note.text};
    for(final c in [title,mins,date,note,dist,np,ftp]){c.dispose();}
    if(ok==true)await run(()async{await api.call(paths[tab],method:'POST',body:body);await load();});
  }
  Future<void> importFit()=>run(()async{
    if(demo)return;
    if(Uri.parse(api.base).scheme!='https')throw Exception('Configura el servidor HTTPS antes de importar archivos personales.');
    final selected=await FilePicker.platform.pickFiles(type:FileType.any,allowMultiple:false,withData:false);
    if(selected==null||!mounted)return;
    final file=selected.files.single;
    if(!file.name.toLowerCase().endsWith('.fit')||file.size>10*1024*1024||file.path==null)throw Exception('Selecciona un archivo FIT de hasta 10 MB.');
    String ftp='';
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Importar actividad FIT'),
      content:Column(mainAxisSize:MainAxisSize.min,children:[
        Text(file.name),
        const SizedBox(height:8),
        const Text('Indica el FTP que tenías ese día si lo conoces. No se conserva el archivo ni su recorrido en el servidor.'),
        const SizedBox(height:12),
        TextField(keyboardType:TextInputType.number,onChanged:(value)=>ftp=value,decoration:const InputDecoration(labelText:'FTP histórico (W, opcional)',border:OutlineInputBorder()))
      ]),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Importar'))]
    ));
    if(confirmed!=true||!mounted)return;
    final result=await api.importFit(file.path!,ftp.trim());
    await load();
    if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(result['created']==true?'Actividad importada':'La actividad ya estaba importada')));
  });
  String activitySubtitle(Map e){
    final details=<String>['${e['date']} · ${e['minutes']} min · ${e['distance_km']} km'];
    final metrics=<String>[
      if(e['avg_power']!=null) 'Potencia media: ${e['avg_power']} W',
      if(e['normalized_power']!=null) 'NP: ${e['normalized_power']} W',
      if(e['avg_hr']!=null) 'FC: ${e['avg_hr']} ppm',
      if(e['avg_cadence']!=null) 'Cadencia: ${e['avg_cadence']} rpm',
      if(e['elevation_m']!=null) 'Desnivel: ${e['elevation_m']} m',
      if(e['effective_ftp']!=null) 'FTP histórico: ${e['effective_ftp']} W',
      if(e['metrics']?['if']!=null) 'IF: ${e['metrics']['if']}',
      'TSS: ${e['metrics']?['tss']??'No disponible'}',
    ];
    details.addAll(metrics);
    if(e['source']=='fit')details.add('Archivo FIT');
    if(e['source']=='garmin')details.add('Garmin Connect · Importación automática');
    return details.join('\n');
  }
  String stepText(Map step){
    final target=step['target'];
    final unit=target=='power'?'W':'ppm';
    final range=target=='open'?'Libre':'${step['low']}–${step['high']} $unit';
    final seconds=step['seconds'] as int;
    return '${seconds~/60}:${(seconds%60).toString().padLeft(2,'0')} · ${step['intensity']} · $range';
  }
  Future<void> editSteps(Map workout)async{
    final steps=await showDialog<List<Map<String,dynamic>>>(context:context,builder:(_)=>StepEditor(workout:workout));
    if(steps!=null&&mounted)await run(()async{
      await api.call('workouts/${workout['id']}/',method:'PATCH',body:{'steps':steps});
      coach='';await load();
    });
  }
  Future<Map<String,dynamic>> fetchCalendar(String start,String end)async{
    if(!demo)return Map<String,dynamic>.from(await api.call('calendar/?start=$start&end=$end'));
    final today=isoDay(DateTime.now());
    final visible=today.compareTo(start)>=0&&today.compareTo(end)<=0;
    return {
      'today':today,'rest_days':[3],
      'workouts':ifCalendar(visible,{'id':1,'date':today,'title':'Rodillo (ejemplo)','minutes':60,'completed':false,'linked_activity':null,'linked_minutes':null,'actual_minutes':null}),
      'activities':ifCalendar(visible,{'id':2,'date':today,'title':'Actividad de ejemplo','minutes':55,'distance_km':22}),
      'competitions':[],'blocks':[],
      'summary':{'planned_sessions':visible?1:0,'planned_minutes':visible?60:0,'due_sessions':visible?1:0,'confirmed_completed':0,'completion_pct':visible?0:null,'linked_sessions':0,'matched_minutes':null,'recorded_minutes':visible?55:0,'unlinked_recorded_minutes':visible?55:0}
    };
  }
  List<Map> ifCalendar(bool visible,Map row)=>visible?[row]:[];
  Future<void> linkCalendar(int workout,int? activity)async{
    await api.call('workouts/$workout/link-activity/',method:'POST',body:{'activity_id':activity});coach='';
  }
  Future<void> exportWorkout(Map workout)=>run(()async{
    final saved=await api.saveWorkoutFit(workout['id'] as int);
    if(saved&&mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('FIT guardado. Transfiérelo al Garmin compatible.')));
  });
  Widget workoutCard(Map e)=>Card(child:Padding(padding:const EdgeInsets.only(bottom:8),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    ListTile(title:Text(e['title']),subtitle:Text('${e['date']} · ${e['minutes']} min\n${e['description']}'),
      trailing:Checkbox(value:e['completed'],onChanged:busy||demo?null:(v)=>run(()async{await api.call('workouts/${e['id']}/',method:'PATCH',body:{'completed':v});await load();}))),
    Padding(padding:const EdgeInsets.symmetric(horizontal:16),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      for(final step in e['steps']??[]) Text(stepText(step)),
      if(e['actual_minutes']!=null||e['rpe']!=null)Text('Declarado: ${e['actual_minutes']??'—'} min · RPE ${e['rpe']??'—'}/10'),
      if((e['feedback']??'').isNotEmpty)Text(e['feedback']),
      Wrap(spacing:8,runSpacing:8,children:[
        OutlinedButton(onPressed:busy||demo?null:()=>editSteps(e),child:const Text('Editar pasos')),
        OutlinedButton(onPressed:busy||demo?null:()=>editFeedback(e),child:const Text('Sensaciones')),
        FilledButton.icon(key:ValueKey('save-fit-${e['id']}'),onPressed:busy||demo||(e['steps']??[]).isEmpty?null:()=>exportWorkout(e),icon:const Icon(Icons.download),label:const Text('Guardar FIT')),
      ])
    ])),
  ])));
  Widget feed()=>Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    Wrap(spacing:12,runSpacing:8,alignment:WrapAlignment.spaceBetween,crossAxisAlignment:WrapCrossAlignment.center,children:[Text(names[tab],style:Theme.of(context).textTheme.headlineMedium),if(tab!=4) FilledButton.icon(onPressed:busy||demo?null:addEntry,icon:const Icon(Icons.add),label:const Text('Añadir')),if(tab==1) OutlinedButton.icon(onPressed:busy||demo?null:importFit,icon:const Icon(Icons.upload_file),label:const Text('Importar FIT'))]),
    if(tab==2)Wrap(spacing:8,runSpacing:4,children:[OutlinedButton.icon(onPressed:busy?null:()=>setState(()=>showingCalendar=true),icon:const Icon(Icons.calendar_month),label:const Text('Calendario')),OutlinedButton.icon(onPressed:busy?null:()=>setState(()=>showingSeason=true),icon:const Icon(Icons.timeline),label:const Text('Temporada')),OutlinedButton.icon(onPressed:busy?null:openCompetitions,icon:const Icon(Icons.flag),label:const Text('Mis competiciones'))]),
    if(entries.isEmpty)const Padding(padding:EdgeInsets.all(20),child:Text('Todavía no hay registros.')),
    for(final e in entries) if(tab==2)workoutCard(e) else Card(child:ListTile(title:Text(e['title']),subtitle:Text(tab==1?activitySubtitle(e):tab==2?'${e['date']} · ${e['minutes']} min\n${e['description']}':'${e['date']} · ${e['distance_km']} km · ${e['attendance']} inscritos\n${e['notes']}'),trailing:tab==2?Checkbox(value:e['completed'],onChanged:busy||demo?null:(v)=>run(()async{await api.call('workouts/${e['id']}/',method:'PATCH',body:{'completed':v});await load();})):tab==4?TextButton(onPressed:busy||demo?null:()=>run(()async{await api.call('events/${e['id']}/attendance/',method:'POST',body:{'joined':!e['joined']});await load();}),child:Text(e['joined']?'Salir':'Apuntarme')):null)),
  ]);
  final coachQuestions=const {
    'review':'Analiza mi evolución de las últimas semanas y propón prioridades.',
    'week':'Propón el entrenamiento de mi próxima semana respetando mi disponibilidad.',
    'season':'Propón los bloques de mi temporada considerando mis objetivos.',
    'adapt':'Revisa mi cumplimiento y sensaciones y propón ajustes para la próxima semana.',
    'event':'Ayúdame a preparar mis próximas competiciones.',
    'question':'',
  };
  Future<void> refreshCoachNotes() async {
    coachNotes=demo?[{'id':1,'created_at':'2026-01-01','task':'review','summary':'Nota ficticia: revisar sensaciones de la semana.','response':'Respuesta ficticia, no es una recomendación.'}]:List<dynamic>.from(await api.call('coach-notes/'));
    selectedNotes.retainAll(coachNotes.map((n)=>n['id'] as int).toSet());
  }
  Future<void> openCoachHistory()=>run(()async{
    await refreshCoachNotes();coach='';showingCoachHistory=true;
  });
  Future<void> saveCoachNote([Map<String,dynamic>? note]) async {
    if(demo)return;
    final data=await editCoachNote(context,coachTask,note:note);
    if(data==null||!mounted)return;
    await run(()async{
      await api.call(note==null?'coach-notes/':'coach-notes/${note["id"]}/',method:note==null?'POST':'PATCH',body:data);
      coach='';await refreshCoachNotes();
    });
  }
  Future<void> deleteCoachNote(Map<String,dynamic> note) async {
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Eliminar nota privada'),content:const Text('Se eliminará el resumen y la respuesta guardada.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Eliminar'))]));
    if(ok!=true||!mounted||demo)return;
    await run(()async{
      await api.call('coach-notes/${note["id"]}/',method:'DELETE');coach='';await refreshCoachNotes();
    });
  }
  Widget coachHistoryPage()=>Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    TextButton.icon(onPressed:busy?null:()=>setState(()=>showingCoachHistory=false),icon:const Icon(Icons.arrow_back),label:const Text('Volver a Entrenador')),
    Text('Historial privado',style:Theme.of(context).textTheme.headlineSmall),
    const Text('Selecciona hasta 3 resúmenes para incluir en los informes mientras estén marcados. Las respuestas completas nunca se incluyen.'),
    Text('Seleccionadas: ${selectedNotes.length}/3'),
    FilledButton.icon(key:const ValueKey('new-coach-note'),onPressed:busy||demo?null:()=>saveCoachNote(),icon:const Icon(Icons.add),label:const Text('Nueva nota')),
    if(demo)const Text('Demostración: notas ficticias, sin guardar cambios.'),
    if(coachNotes.isEmpty)const Text('Todavía no tienes notas.'),
    for(final n in coachNotes) Card(child:Column(children:[
      CheckboxListTile(value:selectedNotes.contains(n['id']),onChanged:busy||(!selectedNotes.contains(n['id'])&&selectedNotes.length>=3)?null:(v)=>setState((){if(v==true){selectedNotes.add(n['id'] as int);}else{selectedNotes.remove(n['id']);}coach='';}),title:Text(n['summary']),subtitle:Text('${n['created_at'].toString().split('T').first} · Incluir resumen')),
      if((n['response']??'').toString().isNotEmpty)ExpansionTile(title:const Text('Respuesta guardada'),children:[Padding(padding:const EdgeInsets.all(12),child:SelectableText(n['response']))]),
      if(!demo)Wrap(alignment:WrapAlignment.end,children:[TextButton(onPressed:busy?null:()=>saveCoachNote(Map<String,dynamic>.from(n)),child:const Text('Editar')),TextButton(onPressed:busy?null:()=>deleteCoachNote(Map<String,dynamic>.from(n)),child:const Text('Eliminar'))]),
    ])),
  ]);
  void invalidateReply(){planPreview=null;pendingPlan=null;planError=null;replySummary=null;}
  void clearReply(){planJson.clear();invalidateReply();}
  void clearQuery(){
    question.clear();feedback.clear();coach='';queryError=null;
    includeWellbeing=false;selectedNotes.clear();coachTask='review';
  }
  Future<void> prepareCoach()=>run(()async{
    queryError=null;coach='';
    try{
    final q=question.text.trim().isEmpty?coachQuestions[coachTask]!:question.text.trim();
    if(q.isEmpty)throw Exception('Escribe una consulta para el entrenador.');
    final r=demo?null:await api.call('coach-context/',method:'POST',body:{'task':coachTask,'question':q,'feedback':feedback.text.trim(),'history_ids':selectedNotes.toList(),'include_wellbeing':includeWellbeing});
    if(demo){
      coach=const JsonEncoder.withIndent('  ').convert({'protocol':'arroyobeers-coach-v1','notice':'Contexto de ejemplo sin datos reales. No se han consultado Garmin ni ChatGPT.','question':q,'selected_notes':coachNotes.where((n)=>selectedNotes.contains(n['id'])).map((n)=>n['summary']).toList(),'response_format':{'summary':'Texto en español','sessions':[]}});
    }else{
      final prompt=r['prompt'] as String;
      try{if(jsonDecode(prompt) is! Map)throw const FormatException();}
      on FormatException{throw const FormatException('Actualiza el servidor a v0.17.0 para generar consultas JSON.');}
      coach=prompt;
    }
    }catch(e){queryError=e is FormatException?e.message:e.toString();}
  });
  Future<void> copyCoach()async{
    await Clipboard.setData(ClipboardData(text:coach));
    if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Informe copiado. Pégalo en tu conversación de ChatGPT.')));
  }
  Future<void> openChatGPT()=>run(()async{
    await const MethodChannel('arroyobeers/external').invokeMethod('openChatGPT');
  });
  Future<void> pasteCoachReply()=>run(()async{
    invalidateReply();
    try{
      final data=await Clipboard.getData(Clipboard.kTextPlain);
      final text=data?.text??'';
      if(text.length>50000)throw const FormatException('Respuesta demasiado larga.');
      if(text.trim().isEmpty)throw const FormatException('El portapapeles no contiene texto.');
      planJson.text=text;
    }catch(e){planError=e is FormatException?e.message:'No se pudo leer el portapapeles.';}
  });
  Future<void> previewCoachPlan()async{
    if(busy)return;
    FocusManager.instance.primaryFocus?.unfocus();
    await run(()async{
    invalidateReply();reviewingPlan=true;
    try{
      final decoded=extractCoachReply(planJson.text);
      replySummary=decoded.summary;
      if(decoded.sessions.isEmpty)return;
      final result=await api.call('coach-plan/',method:'POST',body:{'plan':decoded.plan,'confirm':false});
      pendingPlan=decoded.plan;
      planPreview=Map<String,dynamic>.from(result);
    }catch(e){
      planError=e is FormatException?e.message:e.toString();
    }finally{reviewingPlan=false;}
    });
    if(mounted)WidgetsBinding.instance.addPostFrameCallback((_){
      final target=replyResultKey.currentContext;
      if(target!=null)Scrollable.ensureVisible(target,alignment:0.1,duration:const Duration(milliseconds:200));
    });
  }
  Future<void> acceptCoachPlan()async{
    if(pendingPlan==null||planPreview?['has_conflicts']!=false)return;
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Añadir sesiones al calendario'),
      content:const Text('Confirma que has revisado las fechas, duración, intensidad y recuperación. Esta propuesta procede de una IA y puede contener errores. No se sustituirán sesiones existentes.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Confirmar'))]));
    if(ok!=true||!mounted)return;
    await run(()async{
      dynamic r;
      try{r=await api.call('coach-plan/',method:'POST',body:{'plan':pendingPlan,'confirm':true});}
      catch(e){planError=e.toString();planPreview=null;pendingPlan=null;return;}
      clearReply();
      tab=2;entries=[];await load();
      if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text('Añadidas: ${r['created']}. Ya existentes: ${r['existing']}.')));
    });
  }
  Widget coachPage()=>Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    Text('Entrenador',style:Theme.of(context).textTheme.headlineMedium),
    const SizedBox(height:8),
    Card(child:Padding(padding:const EdgeInsets.all(14),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      const Text('Genera una semana de entrenamiento en tu servidor, sin ChatGPT.'),
      const SizedBox(height:8),
      FilledButton.icon(onPressed:busy?null:openLocalCoach,icon:const Icon(Icons.auto_awesome),label:const Text('Entrenador autónomo')),
    ]))),
    const SizedBox(height:16),
    Text('Consulta externa (opcional)',style:Theme.of(context).textTheme.titleLarge),
    const Text('Prepara la consulta JSON, cópiala a ChatGPT y pega aquí la respuesta JSON. No se envía nada automáticamente.'),
    const SizedBox(height:16),
    OutlinedButton.icon(onPressed:busy?null:openCoachHistory,icon:const Icon(Icons.history),label:Text('Historial y notas (${selectedNotes.length})')),
    const SizedBox(height:12),
    DropdownButtonFormField<String>(key:ValueKey(coachTask),initialValue:coachTask,isExpanded:true,decoration:const InputDecoration(labelText:'Objetivo de la consulta',border:OutlineInputBorder()),
      items:const [DropdownMenuItem(value:'review',child:Text('Analizar mi rendimiento',maxLines:1,overflow:TextOverflow.ellipsis)),DropdownMenuItem(value:'week',child:Text('Planificar la semana',maxLines:1,overflow:TextOverflow.ellipsis)),DropdownMenuItem(value:'season',child:Text('Planificar temporada',maxLines:1,overflow:TextOverflow.ellipsis)),DropdownMenuItem(value:'adapt',child:Text('Adaptar próxima semana',maxLines:1,overflow:TextOverflow.ellipsis)),DropdownMenuItem(value:'event',child:Text('Preparar competiciones',maxLines:1,overflow:TextOverflow.ellipsis)),DropdownMenuItem(value:'question',child:Text('Consulta libre',maxLines:1,overflow:TextOverflow.ellipsis))],
      onChanged:busy?null:(v)=>setState((){coachTask=v!;question.clear();coach='';queryError=null;})),
    const SizedBox(height:12),
    TextField(key:const ValueKey("coach-question"),controller:question,readOnly:busy,minLines:2,maxLines:4,maxLength:2000,onChanged:(_)=>setState((){coach='';queryError=null;}),
      decoration:InputDecoration(labelText:'Consulta',hintText:coachQuestions[coachTask],border:const OutlineInputBorder())),
    const SizedBox(height:8),
    TextField(controller:feedback,readOnly:busy,minLines:2,maxLines:4,maxLength:1000,onChanged:(_)=>setState((){coach='';queryError=null;}),
      decoration:const InputDecoration(labelText:'Sensaciones y datos del ciclista (opcional)',hintText:'Disponibilidad, RPE, sensores y FC máxima o umbral si los conoces…',border:OutlineInputBorder())),
    if(!demo)CheckboxListTile(value:includeWellbeing,onChanged:busy?null:(v)=>setState((){includeWellbeing=v??false;coach='';}),
      contentPadding:EdgeInsets.zero,title:const Text('Incluir diario de sensaciones (14 días)'),subtitle:const Text('Opcional. Revisa el informe antes de compartirlo con ChatGPT.')),
    Wrap(spacing:8,runSpacing:8,children:[
      FilledButton.icon(onPressed:busy?null:prepareCoach,icon:const Icon(Icons.insights),label:const Text('Preparar contexto')),
      OutlinedButton.icon(onPressed:busy?null:()=>setState(clearQuery),icon:const Icon(Icons.cleaning_services_outlined),label:const Text('Limpiar consulta')),
    ]),
    if(queryError!=null)Text(queryError!,style:TextStyle(color:Theme.of(context).colorScheme.error)),

    if(coach.isNotEmpty)...[
      const SizedBox(height:16),
      Card(child:Padding(padding:const EdgeInsets.all(14),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('Informe preparado',style:Theme.of(context).textTheme.titleLarge),
        Text(demo?'Contexto de ejemplo sin datos reales.':'Incluye datos deportivos y las anotaciones de tu perfil. Revísalo antes de copiar y compartir.'),
        ExpansionTile(title:const Text('Revisar informe completo'),children:[SelectableText(coach)]),
        Wrap(spacing:8,runSpacing:8,children:[
          FilledButton.icon(onPressed:busy?null:copyCoach,icon:const Icon(Icons.copy),label:const Text('Copiar informe')),
          FilledButton.tonalIcon(onPressed:busy?null:()=>run(()async{await copyCoach();await const MethodChannel('arroyobeers/external').invokeMethod('openChatGPT');}),icon:const Icon(Icons.launch),label:const Text('Copiar y abrir ChatGPT')),
          OutlinedButton.icon(onPressed:busy?null:openChatGPT,icon:const Icon(Icons.open_in_new),label:const Text('Abrir ChatGPT')),
        ]),
        const SizedBox(height:8),
        const Text('Pega el informe en tu chat personal y envíalo cuando estés conforme. La respuesta se recibe allí.'),
      ]))),
    ],
    const SizedBox(height:16),
    Text('Importar una semana propuesta',style:Theme.of(context).textTheme.titleLarge),
    const Text('Pega la respuesta JSON de ChatGPT. El resumen se muestra aquí; revisa las sesiones antes de añadirlas a Plan.'),
    if(demo)const Text('En modo demostración no se modifica el calendario.'),
    if(!demo)...[
      const SizedBox(height:12),
      TextField(key:const ValueKey("coach-reply"),controller:planJson,readOnly:busy,minLines:3,maxLines:8,maxLength:50000,onChanged:(_)=>setState(invalidateReply),
        decoration:const InputDecoration(labelText:'Respuesta o JSON de sesiones',border:OutlineInputBorder())),
      Wrap(spacing:8,runSpacing:8,children:[
        OutlinedButton.icon(onPressed:busy?null:pasteCoachReply,icon:const Icon(Icons.paste),label:const Text('Pegar respuesta')),
        OutlinedButton.icon(onPressed:busy?null:()=>setState(clearReply),icon:const Icon(Icons.cleaning_services_outlined),label:const Text('Limpiar respuesta')),
        FilledButton.icon(onPressed:busy?null:previewCoachPlan,icon:const Icon(Icons.fact_check_outlined),label:const Text('Revisar sesiones')),
      ]),
      if(reviewingPlan)const LinearProgressIndicator(),
      if(planError!=null||planPreview!=null||replySummary!=null)Column(key:replyResultKey,crossAxisAlignment:CrossAxisAlignment.start,children:[
      if(planError!=null)Card(color:Theme.of(context).colorScheme.errorContainer,child:Padding(padding:const EdgeInsets.all(12),child:Text(planError!))),
      if(replySummary!=null)Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('Respuesta del entrenador',style:Theme.of(context).textTheme.titleMedium),
        SelectableText(replySummary!),
        if(planPreview==null&&planError==null&&!reviewingPlan)const Text('No hay sesiones para importar.'),
      ]))),
      if(planPreview!=null)...[
        if(planPreview!['has_conflicts']==true)const Text('Hay conflictos. Corrige el JSON antes de añadir sesiones.'),
        Text('Duración total: ${planPreview!['minutes']} min'),
        for(final row in planPreview!['sessions']) Card(child:ListTile(
          title:Text(row['title']),
          subtitle:Text('${row['date']} · ${row['minutes']} min\n${row['description']}\n${(row['steps']??[]).map((s)=>stepText(s)).join('\n')}\n${row['status']=='conflict'?(row['issue']??'Conflicto: sesión existente'):row['status']=='existing'?'Ya incluida':'Nueva sesión'}'))),
        FilledButton(onPressed:busy||planPreview!['has_conflicts']==true?null:acceptCoachPlan,child:const Text('Añadir al calendario')),
      ],
      ]),
    ],
  ]);
  @override Widget build(BuildContext context){
    final logged=!restoring&&(demo||api.token.isNotEmpty);
    return Scaffold(appBar:AppBar(title:const Text('Arroyobeers-fit'),actions:[IconButton(icon:const Icon(Icons.help_outline),tooltip:'Manual de usuario',onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const UserGuide()))),if(logged)IconButton(icon:const Icon(Icons.logout),onPressed:busy?null:logout,tooltip:'Cerrar sesión')]),
      body:SafeArea(child:ListView(key:ValueKey<String>(logged?'$tab-$showingPerformance-$showingCompetitions-$showingCalendar-$showingSeason':'login'),padding:const EdgeInsets.all(16),children:[
        if(busy)const LinearProgressIndicator(),
        if(demo) const Card(child:Padding(padding:EdgeInsets.all(12),child:Text('MODO DEMO · Datos ficticios · Sin conexión · Solo lectura'))),
        if(error!=null) Card(color:Theme.of(context).colorScheme.errorContainer,child:Padding(padding:const EdgeInsets.all(12),child:Text(error!))),
        if(restoring)const Padding(padding:EdgeInsets.all(24),child:Center(child:CircularProgressIndicator()))
        else if(!logged)...[const Icon(Icons.directions_bike,size:64),const SizedBox(height:16),Text('Tu club, tus datos',style:Theme.of(context).textTheme.headlineMedium),const SizedBox(height:16),if(pendingSession!=null)...[
          Text('Sesión guardada: ${pendingSession!.username}'),
          FilledButton(onPressed:busy?null:()=>run(resumeSession),child:const Text('Reintentar conexión')),
          OutlinedButton(onPressed:busy?null:forgetSaved,child:const Text('Olvidar sesión guardada')),
        ]else...[
          field(server,'Servidor'),const SizedBox(height:12),field(username,'Usuario'),const SizedBox(height:12),field(password,'Contraseña',secret:true),
          CheckboxListTile(contentPadding:EdgeInsets.zero,value:remember,onChanged:busy?null:(v)=>setState(()=>remember=v??false),title:const Text('Mantener sesión iniciada'),subtitle:const Text('Solo en tu dispositivo personal.')),
          FilledButton(onPressed:busy?null:login,child:const Text('Entrar')),const SizedBox(height:8),OutlinedButton(onPressed:busy?null:enterDemo,child:const Text('Probar demostración sin conexión'))
        ]]
        else if(tab==0)home() else if(tab==3)(showingCoachHistory?coachHistoryPage():coachPage()) else if(tab==2&&showingCompetitions)competitionPage() else if(tab==2&&showingCalendar)TrainingCalendar(fetch:fetchCalendar,link:linkCalendar,demo:demo,onBack:()=>run(()async{showingCalendar=false;await load();})) else if(tab==2&&showingSeason)SeasonPage(call:api.call,demo:demo,onBack:()=>setState((){showingSeason=false;coach='';})) else feed()
      ])),
      bottomNavigationBar:logged?NavigationBar(selectedIndex:tab,onDestinationSelected:busy?null:(i)=>run(()async{tab=i;showingPerformance=false;showingCompetitions=false;showingCalendar=false;showingSeason=false;entries=[];await load();}),destinations:const [
        NavigationDestination(icon:Icon(Icons.home_outlined),label:'Inicio'),NavigationDestination(icon:Icon(Icons.directions_bike),label:'Actividad'),NavigationDestination(icon:Icon(Icons.calendar_month),label:'Plan'),NavigationDestination(icon:Icon(Icons.chat_bubble_outline),label:'Entrenador'),NavigationDestination(icon:Icon(Icons.groups_outlined),label:'Club')]):null);
  }
}
