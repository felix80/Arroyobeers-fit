import 'challenges.dart';
import 'competition_preparation.dart';
import 'member_profile.dart';
import 'garmin_connection.dart';
import 'garmin_review.dart';
import 'fit_integrity.dart';
import 'activity_history.dart';
import 'club_theme.dart';
import 'local_coach.dart';
import 'user_guide.dart';
import 'training_focus.dart';
import 'session.dart';
import 'training_overview.dart';
import 'wellbeing.dart';
import 'account.dart';
import 'dart:convert';
import 'dart:async';
import 'performance.dart';
import 'demo_performance.dart';
import 'athlete.dart';
import 'calendar.dart';
import 'workout_editor.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;

void main() => runApp(const CyclingApp());
class CyclingApp extends StatelessWidget {
  const CyclingApp({super.key});
  @override Widget build(BuildContext context) => MaterialApp(
    title: 'Arroyobeers-fit', debugShowCheckedModeBanner: false,
    theme: clubTheme(),
    darkTheme: clubTheme(brightness: Brightness.dark),
    themeMode: ThemeMode.system,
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
  Future<bool> saveWorkoutFit(int id) async {
    if(Uri.parse(base).scheme!='https')throw Exception('Se requiere HTTPS para descargar entrenamientos personales.');
    final request=http.Request('GET',Uri.parse('$base/api/workouts/$id/fit/'))..followRedirects=false;
    final sentToken=token,sentBase=base;
    request.headers['Authorization']='Token $sentToken';
    final response=await http.Response.fromStream(await send(request,const Duration(seconds:30))).timeout(const Duration(seconds:30));
    if(token!=sentToken||base!=sentBase)throw const SessionExpired();
    await checkSession(response.statusCode,sentToken);
    if(response.statusCode!=200)throw Exception('No se pudo generar el FIT: HTTP ${response.statusCode}.');
    final name=RegExp(r'filename="([0-9]{8}-[a-f0-9]{8}[.]fit)"').firstMatch(response.headers['content-disposition']??'')?.group(1);
    if(token!=sentToken||base!=sentBase||sentToken.isEmpty)throw const SessionExpired();
    if(name==null||!validWorkoutFit(response.bodyBytes))throw Exception('Respuesta FIT inválida o corrupta.');
    return await const MethodChannel('arroyobeers/external').invokeMethod<bool>('saveFit',{'name':name,'bytes':response.bodyBytes})??false;
  }
  Future<dynamic> call(String path, {String method='GET', Map<String,dynamic>? body}) async {
    final req=http.Request(method,Uri.parse('$base/api/$path'));
    req.headers['Content-Type']='application/json';
    final sentToken=token,sentBase=base;
    if(sentToken.isNotEmpty) req.headers['Authorization']='Token $sentToken';
    if(body!=null) req.body=jsonEncode(body);
    final res=await http.Response.fromStream(await send(req,const Duration(seconds:15))).timeout(const Duration(seconds:15));
    // A delayed response must not populate (or revoke) a different session.
    if(token!=sentToken||base!=sentBase)throw const SessionExpired();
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
  bool busy=false;
  bool demo=false;
  String? error;
  Map<String,dynamic>? coachSetup;
  Map<String,dynamic>? garminStatus;
  Timer? garminPoll;
  int? activityOffset;
  bool get garminPending=>['queued','running'].contains(garminStatus?['status']);
  int profileRevision=0;
  int tab=0;
  Map<String,dynamic> dashboard={};
  List<dynamic> entries=[];
  bool showingPerformance=false;
  bool showingCompetitions=false;
  DateTime planMonth=DateTime.now();
  List<dynamic> competitions=[];
  int performanceDays=30;
  Map<String,dynamic> performanceData={};
  static const navigationOrder=[0,3,1,2,4];
  final paths=['','activities/','workouts/','','events/'];
  @override void initState(){
    super.initState();
    api.onUnauthorized=forgetExpired;
    restoreSession();
  }
  void scheduleGarminPoll(){
    garminPoll?.cancel();
    if(!garminPending||tab!=1||demo)return;
    garminPoll=Timer.periodic(const Duration(seconds:5),(_){
      if(!mounted||demo||tab!=1||api.token.isEmpty||!garminPending){garminPoll?.cancel();return;}
      if(!busy){
        run(()async{
          garminStatus=Map<String,dynamic>.from(await api.call('garmin-history/'));
          if(!garminPending){garminPoll?.cancel();await loadActivities();}
        });
      }
    });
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
  @override void dispose(){garminPoll?.cancel();for(final c in [server,username,password]){c.dispose();}super.dispose();}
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
    setState((){demo=true;tab=0;error=null;loadDemo();});
  }
  Future<void> load()async{
    if(demo){loadDemo();return;}
    if(tab==0){dashboard=Map<String,dynamic>.from(await api.call('dashboard/'));}
    else if(tab==3){coachSetup=Map<String,dynamic>.from(await api.call('local-coach/'));}
    else if(tab==1){await loadActivities();garminStatus=Map<String,dynamic>.from(await api.call('garmin-history/'));scheduleGarminPoll();}
    else if(paths[tab].isNotEmpty){entries=List<dynamic>.from(await api.call(paths[tab]));}
  }
  void resetAccount(){
    garminPoll?.cancel();demo=false;coachSetup=null;garminStatus=null;activityOffset=null;showingPerformance=false;showingCompetitions=false;planMonth=DateTime.now();competitions=[];performanceData={};
    api.token='';dashboard={};entries=[];password.clear();tab=0;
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
  Widget field(TextEditingController c,String label,{bool secret=false})=>TextField(controller:c,obscureText:secret,autocorrect:!secret,decoration:InputDecoration(labelText:label));
  Widget metricTile(String label,String value,String caption,IconData icon)=>Card(child:Padding(
    padding:const EdgeInsets.all(14),child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
      Icon(icon,color:Theme.of(context).colorScheme.primary,size:20),const SizedBox(height:8),
      Text(label,style:Theme.of(context).textTheme.labelLarge),
      Text(value,style:Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight:FontWeight.w700)),
      Text(caption,style:Theme.of(context).textTheme.bodySmall),
    ])));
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
    final focus=dashboard['training_focus'];
    final goal=focus is Map?focus['next_goal']:null;
    return Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Container(
        width:double.infinity,padding:const EdgeInsets.all(20),
        decoration:BoxDecoration(
          gradient:const LinearGradient(colors:[ClubColours.deep,ClubColours.forest],begin:Alignment.topLeft,end:Alignment.bottomRight),
          borderRadius:BorderRadius.circular(22)),
        child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Row(children:[
            Expanded(child:Text('Hola, ${(dashboard['nickname']??'').toString().isNotEmpty?dashboard['nickname']:dashboard['username']??''}',style:Theme.of(context).textTheme.titleLarge?.copyWith(color:Colors.white,fontWeight:FontWeight.w700))),
            const ClubMark(size:42),
          ]),
          const SizedBox(height:18),
          Container(width:32,height:3,decoration:BoxDecoration(color:ClubColours.amber,borderRadius:BorderRadius.circular(3))),
          const SizedBox(height:8),
          const Text('Próxima sesión',style:TextStyle(color:Colors.white70)),
          const SizedBox(height:4),
          Text(next?['title']?.toString()??'Sin sesiones previstas',style:Theme.of(context).textTheme.headlineSmall?.copyWith(color:Colors.white,fontWeight:FontWeight.w700)),
          const SizedBox(height:6),
          Text(next==null?'Consulta tu planificación':"${next['date']} · ${next['minutes']} min",style:const TextStyle(color:Colors.white70)),
          const SizedBox(height:12),
          FilledButton.icon(style:FilledButton.styleFrom(backgroundColor:ClubColours.amber,foregroundColor:ClubColours.deep),
            onPressed:busy?null:()=>run(()async{tab=2;planMonth=DateTime.tryParse(next?['date']?.toString()??'')??DateTime.now();showingCompetitions=false;entries=[];await load();}),
            icon:const Icon(Icons.calendar_today_outlined),label:const Text('Ver calendario')),
        ])),
      const SizedBox(height:16),
      const ClubSectionTitle('Últimos 7 días'),
      Card(child:Padding(padding:const EdgeInsets.all(16),child:Row(children:[
        Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(w['minutes'] is num?'${hours(w['minutes'])} h':'—',style:Theme.of(context).textTheme.headlineMedium?.copyWith(fontWeight:FontWeight.w700)),
          const Text('Tiempo registrado'),
        ])),
        Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(w['activities']==null?'—':"${w['activities']} sesiones",style:Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight:FontWeight.w700)),
          Text(w['distance_km']==null?'—':"${w['distance_km']} km"),
        ])),
      ]))),
      LayoutBuilder(builder:(context,c){
        final width=c.maxWidth<300||MediaQuery.textScalerOf(context).scale(14)>19?c.maxWidth:(c.maxWidth-8)/2;
        return Wrap(spacing:8,runSpacing:4,children:[
          SizedBox(width:width,child:metricTile('FTP',p['ftp']==null?'—':'${p['ftp']} W','Perfil (no histórico)',Icons.bolt)),
          SizedBox(width:width,child:metricTile('Carga TSS','${w['tss_known']??'—'}',w['activities']==null?'Sin datos':'${w['tss_coverage']??0}/${w['activities']} sesiones',Icons.insights)),
        ]);
      }),
      const SizedBox(height:8),
      SizedBox(width:double.infinity,child:OutlinedButton.icon(onPressed:busy?null:()=>openPerformance(30),icon:const Icon(Icons.insights),label:const Text('Ver rendimiento'))),
      if(wellbeing is Map)...[const SizedBox(height:12),WellbeingCard(data:wellbeing,onEdit:busy||demo?null:editWellbeing,onDelete:busy||demo?null:deleteWellbeing)],
      if(focus is Map)Card(child:ExpansionTile(
        key:const PageStorageKey('home-goals'),leading:const Icon(Icons.flag_outlined),title:const Text('Objetivos y planificación'),
        subtitle:Text(goal is Map?goal['title']?.toString()??'Próxima competición':'Consulta tus competiciones'),
        childrenPadding:const EdgeInsets.symmetric(horizontal:8),
        children:[TrainingFocus(data:focus,onCoach:busy?null:openLocalCoach,onGoals:busy?null:openCompetitions)])),
      if(dashboard['overview'] is Map)Card(child:ExpansionTile(
        key:const PageStorageKey('home-load'),leading:const Icon(Icons.show_chart),title:const Text('Detalle de la carga reciente'),
        childrenPadding:const EdgeInsets.symmetric(horizontal:8),children:[TrainingOverview(data:dashboard['overview'])])),
      if(!demo&&dashboard['integrations'] is Map)Padding(padding:const EdgeInsets.symmetric(vertical:12),child:Text(
        dashboard['integrations']?['garmin']=='personal_imported'?'Garmin: actividades importadas.':'Garmin: sin actividades importadas.',
        style:Theme.of(context).textTheme.bodySmall)),
    ]);
  }
  Future<void> editWellbeing()async{
    final data=await wellbeingDialog(context,Map.from(dashboard['wellbeing']??{}));
    if(data!=null&&mounted)await run(()async{
      dashboard['wellbeing']=await api.call('wellbeing/',method:'POST',body:data);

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

    });
  }
  Future<void> openLocalCoach()=>run(()async{
    tab=3;showingPerformance=false;showingCompetitions=false;
    await load();
  });
  Future<void> openSavedPlan(DateTime weekStart)=>run(()async{
    tab=2;planMonth=weekStart;showingCompetitions=false;entries=[];await load();
  });
  Future<void> editProfile()async{
    if(demo||busy)return;
    Map<String,dynamic>? fresh;
    await run(()async{fresh=Map<String,dynamic>.from(await api.call('profile/'));});
    if(fresh==null||!mounted||api.token.isEmpty)return;
    final body=await athleteDialog(context,fresh!,'profile');
    if(body!=null&&mounted)await run(()async{
      final saved=await api.call('profile/',method:'PATCH',body:body);
      dashboard['profile']=saved;profileRevision++;
      if(tab==0||tab==3)await load();
      if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Perfil guardado')));
    });
  }
  Future<void> changePassword()async{
    if(demo||busy)return;
    final body=await passwordDialog(context);
    if(body==null||!mounted)return;
    await run(()async{
      if(Uri.parse(api.base).scheme!='https')throw Exception('El cambio de contraseña requiere HTTPS.');
      await api.call('change-password/',method:'POST',body:body);
      pendingSession=null;
      resetAccount();
      try{await sessionStore.clear();}
      catch(_){error='Contraseña cambiada. No se pudo borrar el token local (ya revocado).';}
      if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Contraseña cambiada. Entra con la nueva contraseña.')));
    });
  }
  Future<void> openPersonalPage({required bool garmin})async{
    if(demo||busy||api.token.isEmpty||Uri.parse(api.base).scheme!='https')return;
    final ownerToken=api.token, ownerBase=api.base;
    Future<dynamic> privateRequest(String path,String method,Map<String,dynamic>? body)async{
      if(api.token!=ownerToken||api.base!=ownerBase)throw StateError('Sesión cambiada');
      return api.call(path,method:method,body:body);
    }
    await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>garmin
      ?GarminConnectionPage(request:privateRequest):MemberProfilePage(request:privateRequest)));
    if(mounted&&api.token==ownerToken&&!garmin&&tab==0)await run(load);
  }
  Future<void> openChallenges()async{
    if(demo||busy||api.token.isEmpty||Uri.parse(api.base).scheme!='https')return;
    final ownerToken=api.token, ownerBase=api.base;
    Future<dynamic> request(String path,String method,Map<String,dynamic>? body)async{
      if(api.token!=ownerToken||api.base!=ownerBase)throw StateError('Sesión cambiada');
      return api.call(path,method:method,body:body);
    }
    await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>ClubChallengesPage(request:request)));
  }
  void accountAction(String action){
    if(action=='profile'){editProfile();}
    else if(action=='member'){openPersonalPage(garmin:false);}
    else if(action=='garmin'){openPersonalPage(garmin:true);}
    else if(action=='competitions'){openCompetitions();}
    else if(action=='password'){changePassword();}
    else if(action=='logout'){logout();}
  }
  Future<void> openCompetitions()=>run(()async{
    competitions=demo?[{'id':1,'title':'Competición de ejemplo','date':DateTime.now().toIso8601String().substring(0,10),'discipline':'mtb','distance_km':70,'elevation_m':1500,'priority':'A','notes':'Datos ficticios.'}]:List<dynamic>.from(await api.call('competitions/'));
    showingCompetitions=true;
  });
  Future<void> editCompetition([Map? row])async{
    final body=await athleteDialog(context,row??{},'competition');
    if(body!=null&&mounted)await run(()async{
      await api.call(row==null?'competitions/':'competitions/${row['id']}/',method:row==null?'POST':'PATCH',body:body);
      competitions=List<dynamic>.from(await api.call('competitions/'));
    });
  }
  Future<void> openCompetitionPreparation(Map row)async{
    if(demo||busy||api.token.isEmpty||Uri.parse(api.base).scheme!='https')return;
    final ownerToken=api.token,ownerBase=api.base,id=row['id'];
    Future<dynamic> request(String method,Map<String,dynamic>? body)async{
      if(api.token!=ownerToken||api.base!=ownerBase)throw StateError('Sesión cambiada');
      return api.call('competitions/$id/preparation/',method:method,body:body);
    }
    await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>
      CompetitionPreparationPage(title:row['title'].toString(),request:request)));
  }
  Future<void> deleteCompetition(Map row)async{
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Eliminar competición'),content:Text('¿Eliminar ${row['title']} de tus objetivos?'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Eliminar'))]));
    if(ok==true&&mounted)await run(()async{await api.call('competitions/${row['id']}/',method:'DELETE');competitions=List<dynamic>.from(await api.call('competitions/'));});
  }
  Widget competitionPage()=>Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    TextButton.icon(onPressed:busy?null:()=>run(()async{showingCompetitions=false;if(tab==0)await load();}),icon:const Icon(Icons.arrow_back),label:const Text('Volver')),
    Text('Mis competiciones',style:Theme.of(context).textTheme.headlineMedium),
    const Text('Objetivos privados, distintos de las salidas del club.'),
    FilledButton.icon(key:const ValueKey('new-competition'),onPressed:busy||demo?null:()=>editCompetition(),icon:const Icon(Icons.add),label:const Text('Añadir competición')),
    if(competitions.isEmpty)const Text('Todavía no tienes competiciones.'),
    for(final e in competitions)Card(child:ListTile(
      leading:const Icon(Icons.flag_outlined),title:Text(e['title']),onTap:busy||demo?null:()=>openCompetitionPreparation(e),
      subtitle:Text("${e['date']} · ${disciplines[e['discipline']]??e['discipline']} · Prioridad ${e['priority']}\n${e['distance_km']??'—'} km · ${e['elevation_m']??'—'} m+\n${e['notes']??''}"),
      trailing:PopupMenuButton<String>(enabled:!busy&&!demo,onSelected:(v){if(v=='prepare'){openCompetitionPreparation(e);}else if(v=='edit'){editCompetition(e);}else{deleteCompetition(e);}},itemBuilder:(_)=>const [PopupMenuItem(value:'prepare',child:Text('Preparar competición')),PopupMenuItem(value:'edit',child:Text('Editar')),PopupMenuItem(value:'delete',child:Text('Eliminar'))]))),
  ]);
  Future<void> loadActivities({bool more=false})async{
    if(more&&activityOffset==null)return;
    final page=await api.call('activities/?offset=${more?activityOffset:0}');
    final rows=List<dynamic>.from(page['activities']);
    entries=more?[...entries,...rows]:rows;
    activityOffset=page['next_offset'] as int?;
  }
  Future<void> updateGarmin()=>run(()async{
    garminStatus=Map<String,dynamic>.from(await api.call('garmin-history/',method:'POST',body:{}));
    scheduleGarminPoll();
    if(!garminPending)await loadActivities();
  });
  Widget garminProgress(){
    final s=garminStatus;
    if(s==null||s['status']=='idle')return const SizedBox.shrink();
    final counts=s['counts'] as Map? ?? {};
    final state=s['status'];
    return Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text(state=='queued'?'Sincronización solicitada':state=='running'?'Actualizando historial de ciclismo…':state=='completed'?(s['operation']=='recent'?'Actividades recientes actualizadas':'Historial actualizado'):state=='partial'?'Sincronización parcial':state=='rejected'?'Clave rechazada. Revisa Conexión Garmin.':state=='cancelled'?'Sincronización cancelada':state=='retry'?'Sincronización pendiente de reintento':'Garmin no disponible',style:Theme.of(context).textTheme.titleMedium),
      if(garminPending)const LinearProgressIndicator(),
      if(counts.isNotEmpty)Text("Nuevas: ${counts['imported']??0} · Existentes: ${counts['existing']??0} · Vinculadas: ${counts['linked']??0} · Omitidas: ${counts['skipped']??0}"),
      if(state=='queued')Text(s['retry_at']!=null?'Garmin no disponible temporalmente. Próximo reintento: ${DateTime.tryParse(s['retry_at'].toString())?.toLocal().toString().split('.').first??'pendiente'}':'Se iniciará en el servidor. Puedes salir de esta pantalla.'),
      if(s['counts_scope']=='new_cumulative_existing_latest')const Text('Nuevas y vinculadas acumuladas; existentes y omitidas de la última pasada.'),
      if(s['message']!=null)Text(s['message'].toString()),
    ])));
  }
  Future<void> openSensorReview(Map activity)async{
    if(busy||demo||api.token.isEmpty||Uri.parse(api.base).scheme!='https')return;
    final ownerToken=api.token,ownerBase=api.base,id=activity['id'];
    await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>SensorReviewPage(request:(method,body)async{
      if(api.token!=ownerToken||api.base!=ownerBase)throw StateError('Sesión cambiada');
      return api.call('activities/$id/sensor-review/',method:method,body:body);
    })));
  }
  Future<void> linkWorkout(Map workout)async{
    final ownerToken=api.token,ownerBase=api.base,id=workout['id'];
    Map? choices;
    await run(()async{choices=await api.call('workouts/$id/link-candidates/') as Map;});
    if(!mounted||choices==null||ownerToken!=api.token||ownerBase!=api.base)return;
    final options=choices!['activities'] as List;
    int? selected=workout['linked_activity'] as int?;
    final result=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,refresh)=>AlertDialog(
      title:const Text('Vincular actividad realizada'),
      content:SizedBox(width:360,height:300,child:ListView(children:[
        const Text('Selecciona la actividad real de esa fecha. La duración similar no demuestra cumplimiento.'),
        if(options.isEmpty)const Text('No hay actividades disponibles de ese día.'),
        if(choices!['truncated']==true)const Text('Se muestran hasta 50 actividades.'),
        for(final a in options)ListTile(title:Text(a['title'].toString()),subtitle:Text("${a['minutes']} min · ${a['difference_minutes']} min de diferencia"),
          leading:Icon(selected==a['id']?Icons.radio_button_checked:Icons.radio_button_unchecked),onTap:()=>refresh(()=>selected=a['id'] as int)),
        if(workout['linked_activity']!=null) TextButton(onPressed:()=>refresh(()=>selected=null),child:const Text('Desvincular')),
      ])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancelar')),
        FilledButton(onPressed:selected==null&&workout['linked_activity']==null?null:()=>Navigator.pop(ctx,{'activity_id':selected}),child:const Text('Confirmar enlace'))]
    )));
    if(mounted&&result!=null&&api.token==ownerToken&&api.base==ownerBase)await run(()async{
      await api.call('workouts/$id/link-activity/',method:'POST',body:result);await load();
    });
  }
  Future<void> editWorkout(Map workout)async{
    if(busy||demo)return;
    final body=await showDialog<Map<String,dynamic>>(context:context,builder:(_)=>WorkoutEditor(workout:workout));
    if(body!=null&&mounted)await run(()async{
      await api.call('workouts/${workout['id']}/',method:'PATCH',body:body);
      await load();
    });
  }
  Future<void> deleteWorkout(Map workout)async{
    if(busy||demo)return;
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Borrar entrenamiento'),
      content:Text('¿Borrar ${workout['title']} del plan? La actividad Garmin vinculada, si existe, no se borrará.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Borrar'))]));
    if(ok==true&&mounted)await run(()async{
      await api.call('workouts/${workout['id']}/',method:'DELETE');await load();
    });
  }
  Future<void> exportWorkout(Map workout)async{
    if(busy||demo)return;
    final needsSteps=(workout['steps']??[]).isEmpty;
    if(needsSteps){
      final accept=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
        title:const Text('Entrenamiento sin pasos'),
        content:Text('Para generar el FIT puedes crear un paso libre de ${workout['minutes']} minutos, sin objetivos de potencia ni pulso. Se guardará en el entrenamiento. Si prefieres pasos específicos, pulsa Cancelar y edítalo.'),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
          FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Crear paso y descargar'))]));
      if(accept!=true||!mounted)return;
    }
    await run(()async{
      if(needsSteps){
        await api.call('workouts/${workout['id']}/',method:'PATCH',body:{'steps':[
          {'seconds':(workout['minutes'] as int)*60,'target':'open','intensity':'active','low':null,'high':null}
        ]});
        await load();
      }
      final saved=await api.saveWorkoutFit(workout['id'] as int);
      if(saved&&mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('FIT guardado. Transfiérelo al Garmin compatible.')));
    });
  }
  Widget workoutCard(Map e)=>Card(key:ValueKey('planned-${e['id']}'),child:Padding(
    padding:const EdgeInsets.fromLTRB(12,10,12,8),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
      Text(e['title'],style:Theme.of(context).textTheme.titleMedium),
      Text('${e['date']} · ${e['minutes']} min'),
      if((e['description']??'').isNotEmpty)Text(e['description']),
      if(e['linked_activity']!=null)Text("Actividad vinculada · ${e['linked_minutes']} min"),
      Wrap(spacing:4,runSpacing:4,children:[
        TextButton.icon(key:ValueKey('edit-workout-${e['id']}'),onPressed:busy||demo?null:()=>editWorkout(e),icon:const Icon(Icons.edit_outlined),label:const Text('Editar')),
        TextButton.icon(key:ValueKey('delete-workout-${e['id']}'),onPressed:busy||demo?null:()=>deleteWorkout(e),icon:const Icon(Icons.delete_outline),label:const Text('Borrar')),
        if(e['date'].toString().compareTo(isoDay(DateTime.now()))<=0)TextButton.icon(onPressed:busy||demo?null:()=>linkWorkout(e),icon:const Icon(Icons.link),label:Text(e['linked_activity']==null?'Vincular actividad':'Revisar enlace')),
        FilledButton.icon(key:ValueKey('save-fit-${e['id']}'),onPressed:busy||demo?null:()=>exportWorkout(e),icon:const Icon(Icons.download),label:const Text('Descargar FIT')),
      ])
    ])));
  Widget planPage()=>MonthlyPlan(anchor:planMonth,workouts:entries,busy:busy,buildWorkout:workoutCard,
    onMove:(delta)=>setState(()=>planMonth=DateTime(planMonth.year,planMonth.month+delta,1)));
  Widget feed()=>Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    Wrap(spacing:12,runSpacing:8,alignment:WrapAlignment.spaceBetween,crossAxisAlignment:WrapCrossAlignment.center,children:[ClubSectionTitle(tab==4?'Salidas del club':'Historial de actividades'),if(tab==1) FilledButton.icon(key:const ValueKey('update-garmin-history'),onPressed:busy||demo||garminPending?null:updateGarmin,icon:const Icon(Icons.sync),label:const Text('Actualizar'))]),
    if(tab==4)Card(child:ListTile(leading:const Icon(Icons.emoji_events_outlined),title:const Text('Desafíos del club'),subtitle:const Text('Crea retos y consulta tus resultados'),trailing:const Icon(Icons.chevron_right),onTap:busy||demo?null:openChallenges)),
    if(tab==1&&!demo)garminProgress(),
    if(entries.isEmpty)const Padding(padding:EdgeInsets.all(20),child:Text('Todavía no hay registros.')),
    if(tab==1) ActivityHistory(entries:entries,onSensors:busy||demo?null:openSensorReview)
    else for(final e in entries) Card(child:Padding(padding:const EdgeInsets.all(16),child:Column(
      crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text(e['title']?.toString()??'',style:Theme.of(context).textTheme.titleMedium),
        const SizedBox(height:6),
        Text("${e['date']} · ${e['distance_km']} km · ${e['attendance']} inscritos"),
        if((e['notes']??'').toString().isNotEmpty)Text(e['notes'].toString()),
        Align(alignment:Alignment.centerRight,child:TextButton(
          onPressed:busy||demo?null:()=>run(()async{await api.call('events/${e['id']}/attendance/',method:'POST',body:{'joined':!e['joined']});await load();}),
          child:Text(e['joined']?'Salir':'Apuntarme'))),
      ]))),
    if(tab==1&&!demo&&activityOffset!=null)OutlinedButton(onPressed:busy||garminPending?null:()=>run(()=>loadActivities(more:true)),child:const Text('Ver más actividades')),
  ]);
  Widget coachPage()=>LocalCoachPage(
    key:ValueKey(profileRevision),demo:demo,embedded:true,setup:coachSetup,
    onEditProfile:busy||demo?null:editProfile,onSaved:openSavedPlan,
    request:(body) async=>Map<String,dynamic>.from(await api.call('local-coach/',method:'POST',body:body)),
  );
  @override Widget build(BuildContext context){
    final logged=!restoring&&(demo||api.token.isNotEmpty);
    return Scaffold(appBar:AppBar(title:const Row(children:[ClubMark(size:34),SizedBox(width:10),Flexible(child:Text('ARROYOBEERS',overflow:TextOverflow.ellipsis,style:TextStyle(fontSize:18,fontWeight:FontWeight.w800,letterSpacing:.6)))]),actions:[IconButton(icon:const Icon(Icons.help_outline),tooltip:'Manual de usuario',onPressed:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const UserGuide()))),if(logged)PopupMenuButton<String>(icon:const Icon(Icons.account_circle_outlined),tooltip:'Mi cuenta',enabled:!busy,onSelected:accountAction,itemBuilder:(_)=>[
      PopupMenuItem(enabled:!demo,value:'member',child:const ListTile(leading:Icon(Icons.account_circle_outlined),title:Text('Mi perfil'))),
      PopupMenuItem(enabled:!demo,value:'garmin',child:const ListTile(leading:Icon(Icons.watch_outlined),title:Text('Conexión Garmin'))),
      PopupMenuItem(enabled:!demo,value:'profile',child:const ListTile(leading:Icon(Icons.person_outline),title:Text('Configurar usuario'))),
      const PopupMenuItem(value:'competitions',child:ListTile(leading:Icon(Icons.flag_outlined),title:Text('Mis competiciones'))),
      PopupMenuItem(enabled:!demo,value:'password',child:const ListTile(leading:Icon(Icons.lock_outline),title:Text('Cambiar contraseña'))),
      const PopupMenuDivider(),
      const PopupMenuItem(value:'logout',child:ListTile(leading:Icon(Icons.logout),title:Text('Cerrar sesión'))),
    ])]),
      body:SafeArea(child:Center(child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:740),child:ListView(key:ValueKey<String>(logged?'$tab-$showingPerformance-$showingCompetitions':'login'),padding:const EdgeInsets.all(16),children:[
        if(busy)const LinearProgressIndicator(),
        if(demo) const Card(child:Padding(padding:EdgeInsets.all(12),child:Text('MODO DEMO · Datos ficticios · Sin conexión · Solo lectura'))),
        if(error!=null) Card(color:Theme.of(context).colorScheme.errorContainer,child:Padding(padding:const EdgeInsets.all(12),child:Text(error!))),
        if(restoring)const Padding(padding:EdgeInsets.all(24),child:Center(child:CircularProgressIndicator()))
        else if(!logged)Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
          Container(padding:const EdgeInsets.all(24),decoration:BoxDecoration(color:ClubColours.forest,borderRadius:BorderRadius.circular(22)),child:Column(children:[
            const ClubMark(size:78),const SizedBox(height:12),
            Text('ARROYOBEERS FIT',style:Theme.of(context).textTheme.titleLarge?.copyWith(color:Colors.white,fontWeight:FontWeight.w800,letterSpacing:1)),
            const SizedBox(height:6),const Text('Tu club, tus datos',style:TextStyle(color:Colors.white70)),
          ])),const SizedBox(height:18),if(pendingSession!=null)...[
          Text('Sesión guardada: ${pendingSession!.username}'),
          FilledButton(onPressed:busy?null:()=>run(resumeSession),child:const Text('Reintentar conexión')),
          OutlinedButton(onPressed:busy?null:forgetSaved,child:const Text('Olvidar sesión guardada')),
        ]else...[
          field(server,'Servidor'),const SizedBox(height:12),field(username,'Usuario'),const SizedBox(height:12),field(password,'Contraseña',secret:true),
          CheckboxListTile(contentPadding:EdgeInsets.zero,value:remember,onChanged:busy?null:(v)=>setState(()=>remember=v??false),title:const Text('Mantener sesión iniciada'),subtitle:const Text('Solo en tu dispositivo personal.')),
          FilledButton(onPressed:busy?null:login,child:const Text('Entrar')),const SizedBox(height:8),OutlinedButton(onPressed:busy?null:enterDemo,child:const Text('Probar demostración sin conexión'))
        ]])
        else if(showingCompetitions)competitionPage() else if(tab==0)home() else if(tab==3)coachPage() else if(tab==2)planPage() else feed()
      ])))),
      bottomNavigationBar:logged?NavigationBar(selectedIndex:navigationOrder.indexOf(tab),onDestinationSelected:busy?null:(i)=>run(()async{garminPoll?.cancel();tab=navigationOrder[i];showingPerformance=false;showingCompetitions=false;entries=[];await load();}),destinations:const [
        NavigationDestination(icon:Icon(Icons.home_outlined),selectedIcon:Icon(Icons.home),label:'Inicio'),NavigationDestination(icon:Icon(Icons.monitor_heart_outlined),selectedIcon:Icon(Icons.monitor_heart),label:'Entrenador'),NavigationDestination(icon:Icon(Icons.directions_bike),label:'Actividad'),NavigationDestination(icon:Icon(Icons.calendar_month_outlined),selectedIcon:Icon(Icons.calendar_month),label:'Calendario'),NavigationDestination(icon:Icon(Icons.groups_outlined),selectedIcon:Icon(Icons.groups),label:'Club')]):null);
  }
}
