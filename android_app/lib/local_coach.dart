import 'package:flutter/material.dart';

List<Widget> _performanceEvidence(Map load) {
  final review=load['performance_review'];
  final refs=review['references'];
  final ftp=refs is Map?refs['ftp']:null;
  final hr=refs is Map?refs['hr_thresholds']:null;
  final windows=load['windows'];
  final recent=windows is Map?windows['90']:null;
  final groups=recent is Map?recent['power_curves_by_metadata_candidate']:null;
  String state(dynamic ref) => ref is Map && ref['status']=='declared_recent'
    ? 'Declarada y reciente' : ref is Map && ref['status']=='declared_stale'
    ? 'Declarada, requiere actualizar fecha o referencia' : 'Sin referencia fechada';
  return [
    const Divider(),
    ListTile(title:const Text('Referencias de rendimiento'),subtitle:Text(
      'FTP: ${state(ftp)}${ftp is Map && ftp["watts"]!=null?" · ${ftp['watts']} W · ${ftp['date']}":""}'
      '\nUmbrales de pulso: ${state(hr)}${hr is Map && hr["vt1_bpm"]!=null?" · ${hr['vt1_bpm']}/${hr['vt2_bpm']} ppm · ${hr['date']}":""}')),
    const Text('Las referencias declaradas no prueban una calibración por dispositivo. CP y W′ necesitan pruebas comparables revisadas. No se estiman a partir de máximos casuales.'),
    if(groups is List && groups.isNotEmpty)
      ExpansionTile(title:const Text('Curvas de potencia observada · 90 días'),children:[
        for(final g in groups)
          if(g is Map && g['peaks'] is Map)
            ListTile(title:Text('${g["discipline"]=="indoor"?"Rodillo":g["discipline"]=="mtb_other"?"MTB / otra":g["discipline"]=="road"?"Carretera":g["discipline"]} · ${g["candidate"]}'),
              subtitle:Text([
                '${g["activities"]} actividades con candidato de dispositivo',
                for(final t in ['5','15','30','60','180','300','600','1200','1800','3600'])
                  if(g['peaks'][t] is Map)
                    '${int.parse(t)<60?"$t s":"${int.parse(t)~/60} min"}: ${g["peaks"][t]["best_observed_w"]} W (${g["peaks"][t]["activities"]} sesiones)',
              ].join('\n'))),
        const Text('Son los mejores esfuerzos observados en ventanas continuas. Los metadatos de dispositivo no certifican el origen de cada muestra.'),
      ]),
    const Text('Desacoplamiento y durabilidad: requieren revisar condiciones, sensores y ventanas comparables.'),
  ];
}

class LocalCoachPage extends StatefulWidget {
  final Future<Map<String,dynamic>> Function(Map<String,dynamic>) request;
  final bool demo;
  final bool embedded;
  final Map<String,dynamic>? setup;
  final VoidCallback? onEditProfile;
  final ValueChanged<DateTime>? onSaved;
  const LocalCoachPage({super.key,required this.request,required this.demo,this.embedded=false,this.setup,this.onEditProfile,this.onSaved});
  @override State<LocalCoachPage> createState()=>_LocalCoachPageState();
}

class _LocalCoachPageState extends State<LocalCoachPage> {
  bool busy=false;
  Map<String,dynamic>? report;
  String? error;
  final confirmedDates=<String>{};
  final checks=<String,bool>{
    'calendar_reviewed':false,
    'efforts_reviewed':false,
    'load_reviewed':false,
    'symptoms_none':false,
  };
  bool baselineConfirmed=false;
  bool acceptanceConfirmed=false;
  bool recoveryConsent=false;
  bool deviceContextReviewed=false;
  Map<String,dynamic>? reviewForAcceptance;
  final outcomes=<String,String>{};
  final links=<String,Set<String>>{};
  final adaptiveChecks=<String,bool>{
    'missed_reviewed':false,
    'unplanned_reviewed':false,
    'other_load_reviewed':false,
    'calendar_changes_reviewed':false,
  };
  final dailyChecks=<String,bool>{
    'calendar_reviewed':false,'other_load_reviewed':false,'subjective_reviewed':false,
    'performance_reviewed':false,'event_reviewed':false,'missed_reviewed':false,
    'unlinked_reviewed':false,'equipment_reviewed':false,'symptoms_none':false,
  };
  String todayState='unknown',loadState='unknown',recoveryMode='garmin',dailyCap='';
  String decision='unknown';
  int? reducedCap;
  String template='open';
  int? eventCap;
  bool eventConfirmed=false;
  final raceMinutes=<String,int>{};
  Future<void> chooseLinks(String session,List<dynamic> activities) async {
    final selected=<String>{...?links[session]};
    final result=await showDialog<Set<String>>(context:context,builder:(dialogContext)=>StatefulBuilder(
      builder:(context,setDialogState)=>AlertDialog(
        title:const Text('Vincular actividades realizadas'),
        content:SizedBox(width:360,height:300,child:ListView(children:[
          if(activities.isEmpty)const Text('No hay actividades registradas en la semana.'),
          for(final row in activities)
            CheckboxListTile(
              title:Text(row['title'].toString()),
              subtitle:Text("${row['date']} · ${row['minutes']} min"),
              value:selected.contains(row['id'].toString()),
              onChanged:(v)=>setDialogState((){final id=row['id'].toString();if(v==true){selected.add(id);}else{selected.remove(id);}}),
            ),
        ])),
        actions:[
          TextButton(onPressed:()=>Navigator.pop(dialogContext),child:const Text('Cancelar')),
          FilledButton(onPressed:()=>Navigator.pop(dialogContext,selected),child:const Text('Confirmar enlaces')),
        ],
      ),
    ));
    if(mounted&&result!=null)setState(()=>links[session]=result);
  }
  Future<void> _changeInterruption(String action, Map value) async {
    bool confirmed=false;
    String weekly='',session='';
    final starting=action=='start_return', finishing=action=='finish_return';
    final body=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(
      builder:(ctx,refresh){
        final w=int.tryParse(weekly),m=int.tryParse(session);
        final allowed=confirmed && (!starting||(w!=null&&m!=null&&w>=1&&w<=2400&&m>=1&&m<=1440&&m<=w));
        return AlertDialog(
          title:Text(starting?'Iniciar vuelta supervisada':finishing?'Cerrar revisión de vuelta':'Pausar el entrenador'),
          content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
            Text(starting?'Declara los límites que has revisado para tu vuelta. El entrenador solo ofrecerá sesiones suaves dentro de ellos. Si la pausa fue por salud, sigue las indicaciones profesionales cuando correspondan.':
              finishing?'Confirma que has revisado tu respuesta a la vuelta, las condiciones y las restricciones pendientes. No supone autorización médica.':
              'Se bloquearán los nuevos borradores del entrenador. Las sesiones ya guardadas no se cambian. Puedes revisarlas en Calendario.'),
            if(starting)...[
              TextField(key:const ValueKey('return-week-cap'),keyboardType:TextInputType.number,
                decoration:const InputDecoration(labelText:'Tope semanal (min)'),onChanged:(v)=>refresh(()=>weekly=v)),
              TextField(key:const ValueKey('return-session-cap'),keyboardType:TextInputType.number,
                decoration:const InputDecoration(labelText:'Tope por sesión (min)'),onChanged:(v)=>refresh(()=>session=v)),
            ],
            CheckboxListTile(key:const ValueKey('interruption-confirm'),contentPadding:EdgeInsets.zero,value:confirmed,
              title:Text(starting?'He revisado las condiciones y restricciones y confirmo estos límites.':
                finishing?'He revisado mi respuesta y las condiciones; no quedan restricciones pendientes para volver a revisar el plan.':'Confirmo la pausa de planificación.'),
              onChanged:(v)=>refresh(()=>confirmed=v==true)),
          ])),
          actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancelar')),
            FilledButton(onPressed:!allowed?null:()=>Navigator.pop(ctx,<String,dynamic>{
              'action':action,'revision':value['revision'],'confirm':true,
              if(starting)...{'weekly_cap_minutes':w,'session_cap_minutes':m,'conditions_reviewed':true},
              if(finishing)...{'response_reviewed':true,'conditions_reviewed':true},
            }),child:const Text('Confirmar'))],
        );
      }));
    if(mounted&&body!=null)await requestReport(body);
  }
  String _recoveryValue(dynamic v,String key){
    if(v is! num)return 'Sin dato';
    return key=='sleep'?'${(v/3600).toStringAsFixed(1)} h':key=='hrv'?'${v.toStringAsFixed(1)} ms':'${v.toStringAsFixed(1)} ppm';
  }
  Future<void> analyze({bool review=false}) => requestReport(review?{'action':'review_plan'}:{});
  Future<void> requestReport(Map<String,dynamic> body) async {
    final accepting=body['action']=='accept_scientific_draft'||body['action']=='accept_daily';
    final previewing=body['action']=='preview_draft'||body['action']=='preview_adaptation'||body['action']=='preview_daily';
    setState((){
      busy=true;error=null;
      if(accepting)return;
      report=null;acceptanceConfirmed=false;recoveryConsent=false;deviceContextReviewed=false;
      reviewForAcceptance=previewing?Map<String,dynamic>.from(body):null;
      confirmedDates.clear();
      baselineConfirmed=false;outcomes.clear();links.clear();decision='unknown';reducedCap=null;
      template='open';eventConfirmed=false;eventCap=null;raceMinutes.clear();
      for(final key in adaptiveChecks.keys){adaptiveChecks[key]=false;}
      for(final key in checks.keys){checks[key]=false;}
      for(final key in dailyChecks.keys){dailyChecks[key]=false;}
      todayState='unknown';loadState='unknown';recoveryMode='garmin';dailyCap='';
    });
    try {
      final result=await widget.request(body);
      if(mounted)setState((){report=result;
        if(result['structure_options'] is Map){
          template=result['structure_options']['suggested']??'open';
        }
        if(accepting){reviewForAcceptance=null;acceptanceConfirmed=false;}});
    } catch(e) {
      if(mounted)setState(()=>error=e.toString());
    } finally {
      if(mounted)setState(()=>busy=false);
    }
  }
  @override Widget build(BuildContext context){
    final r=report;
    final summary=r?['summary'];
    final windows=summary is Map ? summary['windows'] : null;
    final setup=widget.setup;
    final canAnalyze=setup?['ready']!=false;
    final isReview=r?['mode']=='read_only_native_planning';
    final isFollowup=r?['mode']=='training_followup';
    final isSteps=r?['mode']=='training_step_followup';
    final isLearning=r?['mode']=='individual_learning_review';
    final isRecovery=r?['mode']=='garmin_recovery';
    final isDaily=r?['mode']=='daily_joint_review';
    final isInterruption=r?['mode']=='training_interruption';
    final isDailyAdapt=r?['mode']=='daily_adaptation';
    final isDailyPreview=r?['mode']=='daily_adaptation_preview';
    final isDailyAccepted=r?['mode']=='accepted_daily_adaptation';
    final dailyPast=isDailyAdapt?(r?['past_sessions'] as List? ?? []):[];
    final dailyObserved=isDailyAdapt?(r?['observed_activities'] as List? ?? []):[];
    const dailyCheckLabels={
      'calendar_reviewed':'He revisado mi calendario y disponibilidad.',
      'other_load_reviewed':'He revisado otras cargas y esfuerzos no registrados.',
      'subjective_reviewed':'He revisado mis sensaciones actuales.',
      'performance_reviewed':'He revisado mis sensaciones de rendimiento; no se valida la fisiología.',
      'event_reviewed':'He revisado competiciones recientes y próximas.',
      'missed_reviewed':'He revisado las sesiones parciales u omitidas.',
      'unlinked_reviewed':'He revisado actividades no vinculadas.',
      'equipment_reviewed':'He revisado el material y las condiciones de entrenamiento.',
      'symptoms_none':'No tengo síntomas actuales que requieran detener la revisión.',
    };
    const dailyActionLabels={
      'hold_for_review':'Faltan comprobaciones: no se propone ningún cambio.',
      'hold_for_safety_review':'Detener la revisión por falta de contexto de síntomas.',
      'already_trained_no_extra':'Ya hay entrenamiento hoy: no añadir otra sesión.',
      'competition_review_no_additional_training':'Revisar competición: no añadir entrenamiento.',
      'preserve_rest_or_unavailable':'Respetar el descanso o la falta de disponibilidad.',
      'review_recovery_or_rest':'Revisar recuperación o descanso; sin sesión propuesta.',
      'review_cancel_session':'Revisar cancelación de la sesión.',
      'maintain_existing_for_review':'Mantener la sesión prevista para revisión.',
      'replace_hard_with_recovery_for_review':'Cambiar intervalos por recuperación suave.',
      'shorten_easy_for_review':'Acortar la sesión suave para revisión.',
    };
    const dailyBlockLabels={
      'recent_calendar_incomplete':'Historial reciente no confirmado.',
      'past_session_outcomes_unresolved':'Resultados de sesiones anteriores sin resolver.',
      'missed_sessions_require_review':'Faltan revisar sesiones omitidas o parciales.',
      'unplanned_activity_requires_review':'Faltan revisar actividades sin vínculo.',
      'competition_commitment_requires_review':'La adaptación diaria queda en pausa durante la semana de carrera. La estimación semanal no crea una sesión de competición.',
      'event_phase_review_required':'Falta revisión de la fase de competición.',
      'symptoms_or_current_context_unresolved':'Falta confirmar el contexto y los síntomas de hoy.',
      'wellbeing_incomplete':'Faltan sensaciones de hoy.',
      'load_review_missing':'Falta revisar la carga reciente.',
      'availability_or_weekly_budget_unknown':'Falta disponibilidad o presupuesto semanal.',
      'today_activity_state_unknown':'Falta confirmar si ya entrenaste hoy.',
      'current_wearable_review_missing':'Datos Garmin sin revisión actual validada.',
      'wearable_unavailable_or_not_consented':'Sin datos de recuperación Garmin autorizados y actuales.',
      'low_subjective_wellbeing':'Sensaciones bajas que requieren revisión.',
      'load_fatigue_requires_review':'Fatiga declarada que requiere revisión.',
      'wearable_recovery_not_used':'Revisión manual: no se han usado datos de recuperación Garmin.',
    };
    final recoveryStatus=r?['status'];
    const recoveryLabels={
      'unavailable':'Recuperación Garmin no disponible para esta cuenta o servidor.',
      'consent_required':'Se necesita tu autorización independiente para recopilar datos de recuperación.',
      'waiting_sync':'Autorización registrada. Se recopilarán los datos en la próxima sincronización Garmin del servidor.',
      'binding_changed':'La clave o vinculación ha cambiado. Revoca la autorización anterior antes de volver a activar.',
      'consent_anchor_missing':'Autorización externa ausente o inválida. Revoca y vuelve a autorizar antes de sincronizar.',
      'invalid_snapshot':'La copia cifrada no se ha podido validar. No se muestran valores.',
      'observations':'Observaciones de recuperación de Garmin.',
      'stale_observations':'Datos de una sincronización anterior. No se consideran actuales.',
      'revoked':'Autorización revocada y copia activa eliminada.',
    };
    const sourceLabels={'parsed_candidate_schema':'Recibido; pendiente de validación','request_failed':'Solicitud fallida','schema_review_required':'Formato pendiente de revisión'};
    final recoveryCoverage=isRecovery?(r?['coverage'] as Map?):null;
    final recoverySources=isRecovery?(r?['sources'] as Map?):null;
    final recoveryRecent=isRecovery?(r?['recent'] as List? ?? []):[];
    final isBaseline=r?['mode']=='baseline_archive';
    final isAccepted=r?['mode']=='accepted_scientific_plan';
    final dates=(r?['calendar_dates'] as List?)?.whereType<String>().toList()??<String>[];
    final calendarDay=dates.isEmpty?null:DateTime.tryParse(dates.first);
    final acceptedWeek=isAccepted?calendarDay??DateTime.tryParse(r?['week_start']?.toString()??''):null;
    const stepLabels={'interval':'Intervalo','warmup':'Calentamiento','active':'Tramo suave','recovery':'Recuperación suave','cooldown':'Vuelta a la calma'};
    final isAdaptive=r?['mode']=='adaptive_checklist'&&r?['status']=='review_required';
    final isChecklist=r?['mode']=='draft_checklist'||isAdaptive;
    final isAdaptivePreview=r?['mode']=='adaptive_preview';
    final isPreview=r?['mode']=='supervised_draft_preview'||isAdaptivePreview;
    final previous=isAdaptive?(r?['previous_sessions'] as List? ?? []):[];
    final observed=isAdaptive?(r?['observed_activities'] as List? ?? []):[];
    final adherence=isAdaptivePreview?(r?['adherence'] as Map?):null;
    final days=isChecklist?(r?['days'] as List? ?? []):[];
    final usedLinks=links.values.expand((x)=>x).toList();
    final adaptiveReady=!isAdaptive||(
      previous.isNotEmpty&&previous.every((row){
        final id=row['id'].toString();final status=outcomes[id];
        return status=='skipped'||((status=='completed'||status=='partial')&&(links[id]?.isNotEmpty??false));
      })&&usedLinks.toSet().length==usedLinks.length&&adaptiveChecks.values.every((v)=>v)&&
      (decision=='maintain'||(['reduce','consider_progression'].contains(decision)&&reducedCap!=null&&reducedCap! > 0&&reducedCap! <= 10080))
    );
    final config=r?['structure_options'] as Map?;
    final refs=config?['references'] as Map? ?? {};
    final targeted=r?['basis']?['target_mode']=='power'||r?['basis']?['target_mode']=='hr';
    final event=isChecklist ? (r?['event_context'] as Map?) : null;
    final races=event?['races'] as List? ?? const [];
    final eventReady=event==null||(eventConfirmed && (eventCap??0)>0 && eventCap! <= 10080 &&
      races.every((race){
        final minutes=raceMinutes[race['id']]??0;
        return minutes>0 && minutes<=1440;
      }));
    final basis=isPreview ? (r?['basis'] as Map?) : null;
    final budget=basis?['budget'] as Map?;
    final ready=eventReady&&days.isNotEmpty&&confirmedDates.length==days.length&&checks.values.every((v)=>v)&&adaptiveReady;
    const outcomeLabels={'unknown':'Sin revisar','completed':'Realizada','partial':'Parcial','skipped':'Omitida'};
    const adaptiveLabels={
      'missed_reviewed':'He revisado las sesiones parciales u omitidas.',
      'unplanned_reviewed':'He revisado las actividades no enlazadas al plan.',
      'other_load_reviewed':'He revisado otras cargas y actividades no registradas.',
      'calendar_changes_reviewed':'He revisado cambios respecto a la referencia original.',
    };
    const checkLabels={
      'calendar_reviewed':'He revisado mi disponibilidad y el calendario de entrenos y competiciones.',
      'efforts_reviewed':'He revisado los esfuerzos intensos y otras cargas recientes.',
      'load_reviewed':'Considero que la carga reciente es estable para revisar un borrador suave.',
      'symptoms_none':'No tengo síntomas actuales que requieran detener la revisión.',
    };
    const weekDays={'mon':'Lunes','tue':'Martes','wed':'Miércoles','thu':'Jueves','fri':'Viernes','sat':'Sábado','sun':'Domingo'};
    const wellbeingLabels={'sleep':'Sueño','legs':'Piernas','stress':'Estrés','motivation':'Motivación'};
    final availability=r?['availability'] as Map?;
    final daily=availability?['daily_minutes'] as Map?;
    final wellbeing=r?['wellbeing'] as Map?;

    const focuses={
      'competition_review':'Competición: revisar',
      'post_event_review':'Recuperación tras competición: revisar',
      'taper_review':'Puesta a punto: revisar',
      'specificity_review':'Especificidad: revisar',
      'development_review':'Desarrollo: revisar',
      'aerobic_foundation_review':'Base aeróbica: revisar',
    };
    final children=<Widget>[
      Text('Análisis científico de entrenamiento',style:Theme.of(context).textTheme.headlineSmall),
      const SizedBox(height:8),
      const Text('Prepara la próxima semana o revisa la sesión de hoy. Solo se guardan los cambios que confirmes.'),
      if(widget.onEditProfile!=null)OutlinedButton.icon(onPressed:busy?null:widget.onEditProfile,icon:const Icon(Icons.edit),label:const Text('Configurar usuario')),
      if(setup!=null&&!canAnalyze)...[
        for(final message in setup['missing']??[])Text(message.toString()),
        for(final day in setup['days']??[])
          Text("${day['day']}: ${day['rest']==true?'Descanso':day['minutes']==null?'Sin indicar':"${day['minutes']} min"}"),
      ],
      if(widget.demo)const Text('Disponible con tu cuenta real.')
      else ...[
        FilledButton.icon(key:const ValueKey('local-draft'),onPressed:busy||!canAnalyze?null:()=>requestReport({'action':'prepare_draft'}),icon:const Icon(Icons.fact_check_outlined),label:const Text('Preparar borrador semanal')),
        OutlinedButton.icon(key:const ValueKey('local-daily-adapt'),onPressed:busy?null:()=>requestReport({'action':'prepare_daily'}),icon:const Icon(Icons.event_available),label:const Text('Adaptar entrenamiento de hoy')),
        OutlinedButton.icon(key:const ValueKey('local-generate'),onPressed:busy||!canAnalyze?null:()=>analyze(),icon:const Icon(Icons.analytics_outlined),label:const Text('Analizar mi historial')),
        OutlinedButton.icon(key:const ValueKey('local-recovery'),onPressed:busy?null:()=>requestReport({'action':'recovery_status'}),icon:const Icon(Icons.favorite_border),label:const Text('Recuperación Garmin')),
        Card(child:ExpansionTile(
          key:const ValueKey('coach-more'),
          title:const Text('Otras herramientas de planificación'),
          childrenPadding:const EdgeInsets.fromLTRB(12,0,12,12),
          children:[Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
            OutlinedButton.icon(key:const ValueKey('local-review'),onPressed:busy?null:()=>analyze(review:true),icon:const Icon(Icons.calendar_today_outlined),label:const Text('Revisar planificación')),
            OutlinedButton.icon(key:const ValueKey('local-baseline'),onPressed:busy||!canAnalyze?null:()=>requestReport({'action':'prepare_baseline'}),icon:const Icon(Icons.archive_outlined),label:const Text('Conservar referencia semanal')),
            OutlinedButton.icon(key:const ValueKey('local-adapt'),onPressed:busy||!canAnalyze?null:()=>requestReport({'action':'prepare_adaptation'}),icon:const Icon(Icons.compare_arrows),label:const Text('Revisar y adaptar semana anterior')),
            OutlinedButton.icon(key:const ValueKey('local-followup'),onPressed:busy?null:()=>requestReport({'action':'training_followup'}),icon:const Icon(Icons.checklist),label:const Text('Seguimiento de mis sesiones')),
            OutlinedButton.icon(key:const ValueKey('local-learning'),onPressed:busy?null:()=>requestReport({'action':'learning_status'}),icon:const Icon(Icons.timeline),label:const Text('Aprendizaje individual')),
            OutlinedButton.icon(key:const ValueKey('local-joint-review'),onPressed:busy?null:()=>requestReport({'action':'daily_joint_review'}),icon:const Icon(Icons.fact_check_outlined),label:const Text('Revisión diaria: carga y recuperación')),
            OutlinedButton.icon(key:const ValueKey('local-interruption'),onPressed:busy?null:()=>requestReport({'action':'interruption_status'}),icon:const Icon(Icons.pause_circle_outline),label:const Text('Pausa y vuelta al entrenamiento')),
          ])],
        )),
      ],
      if(busy)const LinearProgressIndicator(),
      if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
      if(r!=null)...[
        const SizedBox(height:12),
        Text(isFollowup?'Seguimiento de sesiones':isSteps?'Revisión de pasos':isLearning?'Aprendizaje individual':isDailyAccepted?'Adaptación guardada':isDailyAdapt||isDailyPreview?'Adaptación diaria':isDaily?'Revisión diaria':isInterruption?'Pausa y vuelta':isRecovery?'Recuperación Garmin':isAccepted?'Entrenamientos aceptados':isBaseline?'Referencia semanal':isAdaptive?'Revisión adaptativa':isChecklist?'Confirmación del historial':isPreview?(r['status']=='baseline_conflict'?'Referencia semanal':r['status']=='draft_for_human_review'?'Borrador semanal para revisión':'Borrador bloqueado'):isReview?'Revisión de planificación':r['status']=='analysis_only'?'Datos registrados':'Datos pendientes de revisión',style:Theme.of(context).textTheme.titleLarge),
        if(isFollowup)...[
          Text("Últimos 28 días cerrados · ${r['reference_sessions']} sesiones con referencia previa"),
          Text("Realizadas y enlazadas: ${r['counts']?['marked_completed_linked']??0} · Con esfuerzo registrado: ${r['counts']?['reported_srpe_sessions']??0}"),
          Text("Actividades sin correspondencia con la referencia: ${r['counts']?['activities_not_matched_to_reference']??0} · Días con sensaciones: ${r['subjective_days']}"),
          const Text('Una sesión marcada como realizada no acredita el cumplimiento de los intervalos. Los cambios de calendario y las cancelaciones se distinguen de los resultados desconocidos.'),
          if((r['invalid_references'] as int? ?? 0)>0)const Text('Hay referencias que no se han podido verificar.'),
          if((r['rows'] as List? ?? []).isEmpty)const Text('Aún no hay sesiones cerradas con una referencia semanal previa.'),
          for(final row in r['rows']??[])
            Card(child:ExpansionTile(title:Text("${row['date']} · ${row['title']}"),
              subtitle:Text({
                'cancelled_by_review':'Cancelada mediante revisión',
                'calendar_changed':'Calendario modificado',
                'missing_calendar_row':'Ya no está en el calendario',
                'duration_reference_only':'Referencia de duración; sin pasos verificables',
                'marked_completed_linked':'Marcada realizada y enlazada',
                'marked_completed_unlinked':'Marcada realizada sin enlace',
                'linked_not_marked_completed':'Enlazada sin marcar realizada',
                'outcome_unknown':'Resultado sin confirmar',
              }[row['status']]??'Pendiente de revisión'),
              childrenPadding:const EdgeInsets.fromLTRB(12,0,12,12),
              children:[
                Text("Prevista: ${row['original_minutes']} min · Referencia efectiva: ${row['effective_minutes']} min"),
                Text("Duración declarada: ${row['reported_minutes']??'—'} min · Temporizador registrado: ${row['linked_timer_minutes']??'—'} min"),
                Text("RPE: ${row['rpe']??'—'} / 10 · sRPE declarada: ${row['srpe_reported']??'—'}"),
                if(row['step_review_available']==true&&row['step_ticket'] is String)
                  OutlinedButton(onPressed:busy?null:()async{
                    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
                      title:const Text('Confirmar correspondencia de pasos'),
                      content:const Text('Confirma solo si ejecutaste el entrenamiento indicado, cada vuelta FIT corresponde exactamente a un paso (incluido calentamiento y vuelta a la calma), y revisaste el equipo y las condiciones. Si no estás seguro, cancela. No se guardará el resultado ni se ajustará el plan.'),
                      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
                        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Confirmo y reviso'))]));
                    if(mounted&&ok==true)await requestReport({'action':'review_training_steps','ticket':row['step_ticket'],'laps_reviewed':true,'device_context_reviewed':true});
                  },child:const Text('Comparar pasos con vueltas FIT')),
              ])),
        ],
        if(isSteps)...[
          Text("${r['date']} · ${r['title']}"),
          if(r['status']!='owner_reviewed_lap_comparison')const Text('No existe una correspondencia temporal inequívoca de vueltas y pasos, o faltan datos. No se ha estimado el cumplimiento.')
          else ...[
            const Text('Solo muestras interiores observadas, sin rellenar ausencias. En pulso se compara el techo, no el mínimo técnico. En pasos libres no hay objetivo numérico.'),
            for(final item in r['steps']??[])
              ListTile(contentPadding:EdgeInsets.zero,title:Text("Paso ${item['step']} · ${item['planned_seconds']} s"),
                subtitle:Text(item['target']=='open'?'Esfuerzo libre':"Cobertura: ${item['coverage_pct']??'—'} % · Muestras en objetivo: ${item['observed_in_target_pct']??'—'} %")),
          ],
          const Text('Comparación descriptiva bajo tu revisión del contexto; no valida el sensor ni la respuesta fisiológica.'),
          OutlinedButton(onPressed:busy?null:()=>requestReport({'action':'training_followup'}),child:const Text('Volver a seguimiento')),
        ],
        if(isLearning)...[
          Text({
            'disabled':'El aprendizaje prospectivo no está habilitado en el servidor.',
            'consent_required':'Aún no has autorizado el estudio individual.',
            'authorized_research_only':'Autorizado para investigación individual.',
            'authorization_or_archive_review_required':'El consentimiento o archivo requiere revisión del administrador.',
          }[r['status']]??'Estado no disponible.'),
          const Text('El estudio guarda observaciones revisadas y fechadas en un archivo cifrado separado por usuario. No convierte datos antiguos en predicciones disponibles en el pasado ni decide cambios de carga o intensidad.'),
          if(r['status']=='consent_required')
            OutlinedButton(onPressed:busy?null:()async{
              final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
                title:const Text('Autorizar aprendizaje prospectivo'),
                content:const Text('Autorizo guardar mis observaciones revisadas para evaluar un modelo individual experimental. Es independiente del consentimiento Garmin. Puedo revocarlo y retirar la clave activa. No se harán cambios automáticos del entrenamiento.'),
                actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
                  FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Autorizar'))]));
              if(mounted&&ok==true)await requestReport({'action':'grant_learning','confirm':true});
            },child:const Text('Autorizar estudio individual')),
          if(r['status']=='authorized_research_only')...[
            Text("Días de duración revisada: ${r['reviewed_load_days']} · Días de resultados revisados: ${r['reviewed_outcome_days']}"),
            for(final p in r['pilot_statuses']??[])
              ListTile(title:Text("Piloto experimental · ${p['matched_days']} días comparables"),
                subtitle:Text("${p['closed_target_days']} de ${p['planned_days']} días cerrados · Intervalos evaluados: ${p['interval_scored']}")),
            OutlinedButton(onPressed:busy?null:()async{
              String minutes='';
              final value=await showDialog<int>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update){
                final n=int.tryParse(minutes);
                return AlertDialog(title:Text("Revisar ${r['review_date']}"),
                  content:Column(mainAxisSize:MainAxisSize.min,children:[
                    const Text('Indica los minutos totales de ciclismo de ese día solo tras revisar todos los entrenamientos y confirmar que no falta ninguno. Escribe 0 únicamente si no entrenaste.'),
                    TextField(key:const ValueKey('learning-duration'),keyboardType:TextInputType.number,
                      decoration:const InputDecoration(labelText:'Minutos reales'),onChanged:(v)=>update(()=>minutes=v)),
                  ]),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancelar')),
                    FilledButton(onPressed:n!=null&&n>=0&&n<=1440?()=>Navigator.pop(ctx,n):null,child:const Text('Confirmar día'))]);
              }));
              if(mounted&&value!=null)await requestReport({'action':'record_learning_duration','date':r['review_date'],'minutes':value,'confirm':true});
            },child:const Text('Registrar duración revisada de ayer')),
          ],
          if(r['consent_row_present']==true)
            OutlinedButton(onPressed:busy?null:()async{
              final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
                title:const Text('Revocar aprendizaje individual'),
                content:const Text('Se retira la clave activa y se bloquea el acceso al archivo. Los archivos cifrados y las copias anteriores no se eliminan automáticamente. No se borran actividades ni entrenamientos.'),
                actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
                  FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Revocar'))]));
              if(mounted&&ok==true)await requestReport({'action':'revoke_learning','confirm':true});
            },child:const Text('Revocar autorización')),
        ],
        if(isDailyAdapt&&r['status']=='review_required')...[
          Text("Fecha: ${r['as_of']} · disponibilidad: ${r['available_minutes']??'Sin indicar'} min"),
          for(final row in r['today_sessions']??[])Text("${row['title']} · ${row['minutes']} min"),
          if((r['today_sessions'] as List? ?? []).any((s)=>['Tempo','Umbral','VO₂max'].contains(s['title'])))
            const Text('Si necesitas reducir la sesión, en revisión manual indica un tope entre 20 minutos y un minuto menos de lo previsto, o 0 para revisar la cancelación.'),
          const Text('Confirma cada fecha cerrada solo si el historial de ese día está completo o no entrenaste.'),
          for(final day in r['days']??[])
            CheckboxListTile(key:ValueKey("daily-date-${day['date']}"),title:Text(day['date'].toString()),
              subtitle:Text(day['sessions']==0?'Sin registros: confirmo descanso':"${day['sessions']} actividades · ${day['minutes']} min"),
              value:confirmedDates.contains(day['date']),onChanged:(v)=>setState((){if(v==true){confirmedDates.add(day['date'].toString());}else{confirmedDates.remove(day['date']);}})),
          for(final row in dailyPast)...[
            Text("${row['date']} · ${row['title']} · ${row['minutes']} min"),
            DropdownButton<String>(value:outcomes[row['id'].toString()]??'unknown',isExpanded:true,
              items:[for(final e in outcomeLabels.entries)DropdownMenuItem(value:e.key,child:Text(e.value))],
              onChanged:(v)=>setState((){final id=row['id'].toString();outcomes[id]=v??'unknown';if(v!='completed'&&v!='partial'){links.remove(id);}})),
            if(['completed','partial'].contains(outcomes[row['id'].toString()]))
              OutlinedButton(onPressed:()=>chooseLinks(row['id'].toString(),dailyObserved.where((a)=>a['date']==row['date']).toList()),
                child:Text("Vincular actividades (${links[row['id'].toString()]?.length??0})")),
          ],
          const Text('Competiciones:'),
          for(final event in r['events']??[])Text("${event['date']} · ${event['discipline']} · ${event['priority']}"),
          const Text('Sensaciones de hoy:'),
          for(final item in wellbeingLabels.entries)Text("${item.value}: ${wellbeing?[item.key]??'Sin registrar'}"),
          if(r['started']==true)const Text('El servidor ya tiene indicios de entrenamiento hoy.')
          else DropdownButton<String>(key:const ValueKey('daily-today-state'),value:todayState,isExpanded:true,items:const [
            DropdownMenuItem(value:'unknown',child:Text('¿Has entrenado hoy?')),
            DropdownMenuItem(value:'not_started_confirmed',child:Text('Confirmo que todavía no he entrenado')),
            DropdownMenuItem(value:'already_trained',child:Text('Ya he entrenado hoy')),
          ],onChanged:(v)=>setState(()=>todayState=v??'unknown')),
          DropdownButton<String>(key:const ValueKey('daily-load-state'),value:loadState,isExpanded:true,items:const [
            DropdownMenuItem(value:'unknown',child:Text('Estado de carga sin revisar')),
            DropdownMenuItem(value:'stable_for_draft',child:Text('Carga revisada para sesión suave')),
            DropdownMenuItem(value:'fatigue_review',child:Text('Fatiga: requiere revisión')),
          ],onChanged:(v)=>setState(()=>loadState=v??'unknown')),
          DropdownButton<String>(key:const ValueKey('daily-recovery-mode'),value:recoveryMode,isExpanded:true,items:const [
            DropdownMenuItem(value:'garmin',child:Text('Garmin: pendiente de validación')),
            DropdownMenuItem(value:'manual',child:Text('Revisión manual sin usar recuperación Garmin')),
          ],onChanged:(v)=>setState(()=>recoveryMode=v??'garmin')),
          if(r['subjective_history_decline_count'] is num && r['subjective_history_decline_count']>=2)
            const Text('Las respuestas de varias sensaciones han descendido respecto a tu periodo anterior. Revisa la carga y las condiciones antes de elegir.'),
          const Text('La revisión manual permite acortar sesiones suaves o sustituir intervalos por recuperación. Revisa los pasos antes de guardar.'),
          for(final entry in dailyCheckLabels.entries)
            CheckboxListTile(key:ValueKey("daily-${entry.key}"),title:Text(entry.value),value:dailyChecks[entry.key],
              onChanged:(v)=>setState(()=>dailyChecks[entry.key]=v==true)),
          TextField(key:const ValueKey('daily-cap'),keyboardType:TextInputType.number,
            decoration:const InputDecoration(labelText:'Tope opcional de hoy (min; 0 para revisar cancelación)'),
            onChanged:(v)=>setState(()=>dailyCap=v)),
          FilledButton(key:const ValueKey('daily-submit'),onPressed:busy||
            (dailyCap.isNotEmpty&&(int.tryParse(dailyCap)==null||int.parse(dailyCap)<0||int.parse(dailyCap)>1440))||
            usedLinks.toSet().length!=usedLinks.length||
            dailyPast.any((row)=>['completed','partial'].contains(outcomes[row['id'].toString()])&&(links[row['id'].toString()]?.isEmpty??true))
            ?null:()=>requestReport({'action':'preview_daily','ticket':r['ticket'],'confirmed_dates':confirmedDates.toList(),
              'today_state':r['started']==true?'already_trained':todayState,'load_status':loadState,'recovery_mode':recoveryMode,
              'reduction_cap_minutes':dailyCap.isEmpty?null:int.parse(dailyCap),...dailyChecks,
              'session_outcomes':[for(final row in dailyPast){'session_id':row['id'].toString(),'status':outcomes[row['id'].toString()]??'unknown',
                'activity_ids':links[row['id'].toString()]?.toList()??<String>[] }]}),child:const Text('Consultar adaptación sin guardar')),
        ],
        if(isDailyPreview)...[
          Text(dailyActionLabels[r['action']]??'Revisión adicional requerida.'),
          if(r['proposal'] is Map)Text("Duración máxima propuesta: ${r['proposal']['minutes_cap']} min"),
          for(final code in [...(r['blockers']??[]),...(r['review_flags']??[]),...(r['recovery_unknown']??[])])
            Text(dailyBlockLabels[code]??'Comprobación pendiente: $code'),
          const Text('No se guardan cambios automáticamente ni se recolocan entrenamientos omitidos.'),
          if(r['can_accept']==true&&reviewForAcceptance!=null&&r['change'] is Map)...[
            Text("Duración original: ${r['change']['before']['minutes']} min · Nueva: ${r['change']['after']?['minutes']??0} min"),
            if(r['change']['action']=='cancel')const Text('Se eliminará únicamente la sesión de hoy del calendario. La referencia original quedará conservada.')
            else ...[
              if(r['change']['action']=='replace')
                const Text('Se sustituirán todos los intervalos por recuperación suave sin objetivos de intensidad. Descarga el nuevo FIT.')
              else
                const Text('Se conservan los objetivos originales. Revisa los pasos FIT.'),
              for(final step in r['change']['after']['steps']??[])
                  Text("${stepLabels[step['intensity']]??'Paso libre'} · ${(step['seconds'] as int)%60==0 ? '${(step['seconds'] as int)~/60} min' : '${step['seconds']} s'}${step['target']=='heart_rate' ? " · hasta ${step['high']} ppm" : step['target']=='power' ? " · ${step['low']}–${step['high']} W" : ''}"),
            ],
            const Text('Si ya has copiado el FIT al dispositivo, debes retirar el anterior y descargar el nuevo desde Calendario.'),
            CheckboxListTile(key:const ValueKey('daily-accept-confirm'),title:const Text('Confirmo guardar esta adaptación de hoy.'),
              value:acceptanceConfirmed,onChanged:busy?null:(v)=>setState(()=>acceptanceConfirmed=v==true)),
            FilledButton(key:const ValueKey('daily-accept-submit'),onPressed:busy||!acceptanceConfirmed?null:()=>requestReport({
              'action':'accept_daily','offer':r['daily_offer'],'review':reviewForAcceptance,'confirm':true,
            }),child:const Text('Guardar adaptación')),
          ],
        ],
        if(isDailyAccepted)...[
          Text("${r['as_of']} · ${r['before_minutes']} → ${r['after_minutes']} min"),
          if(widget.onSaved!=null&&DateTime.tryParse(r['as_of']?.toString()??'')!=null)
            FilledButton(onPressed:busy?null:()=>widget.onSaved!(DateTime.parse(r['as_of'])),child:const Text('Ver en Calendario')),
        ],
        if(isInterruption&&r['interruption'] is Map)...[
          Text(r['notice']?.toString()??''),
          if(r['status']=='paused')
            Text("Pausa desde ${r['interruption']['began_on']}"),
          if(r['status']=='return_review')...[
            Text("Vuelta desde ${r['interruption']['return_on']}"),
            Text("Límites: ${r['interruption']['weekly_cap_minutes']} min/semana · ${r['interruption']['session_cap_minutes']} min/sesión"),
            const Text('Los intervalos quedan bloqueados. Revisa las sesiones guardadas en Calendario.'),
            if(r['interruption']['recorded_return_activity']!=true)
              const Text('Para cerrar la revisión debe constar una actividad de vuelta en una fecha cerrada.'),
          ],
          if(r['status']!='paused')
            OutlinedButton(key:const ValueKey('pause-training'),onPressed:busy?null:()=>_changeInterruption('pause_training',r['interruption']),child:const Text('Pausar planificación')),
          if(r['status']=='paused')
            FilledButton(key:const ValueKey('start-return'),onPressed:busy?null:()=>_changeInterruption('start_return',r['interruption']),child:const Text('Revisar inicio de vuelta')),
          if(r['status']=='return_review')
            FilledButton(key:const ValueKey('finish-return'),onPressed:busy||r['interruption']['recorded_return_activity']!=true?null:()=>_changeInterruption('finish_return',r['interruption']),child:const Text('Revisar fin de vuelta')),
        ],
        if(isDaily)...[
          Text("Fecha: ${r['as_of']}"),
          const Text('Revisión necesaria. Esta consulta no cambia tu entrenamiento.'),
          const Text('Sensaciones de hoy (1 a 5):'),
          for(final item in wellbeingLabels.entries)
            Text("${item.value}: ${r['wellbeing_today']?[item.key]??'Sin contestar'}"),
          const Text('Duración registrada (fechas cerradas, no carga fisiológica):'),
          for(final n in ['7','28'])
            Text("Últimos $n días: ${r['load']?[n]?['recorded_minutes']??'Sin dato'} min · ${r['load']?[n]?['recorded_sessions']??'Sin dato'} sesiones"),
          const Text('El historial no está confirmado; una fecha sin actividad no equivale a descanso.'),
          if(r['recovery']?['status']=='no_current_snapshot')
            const Text('Sin copia Garmin actual autorizada.')
          else ...[
            const Text('Cobertura Garmin: últimas 7 / 21 fechas anteriores'),
            for(final item in {'sleep':'Sueño','hrv':'VFC nocturna','daily':'FC en reposo'}.entries)
              Text("${item.value}: ${r['recovery']?['coverage']?[item.key]?['recent']??0}/7 · ${r['recovery']?['coverage']?[item.key]?['baseline']??0}/21"),
            if(r['recovery']?['coverage']?['sleep']?['observed_without_confirmed_window'] is num &&
               r['recovery']['coverage']['sleep']['observed_without_confirmed_window']>0)
              Text("Sueño: ${r['recovery']['coverage']['sleep']['observed_without_confirmed_window']} fechas sin ventana confirmada, fuera de la comparación."),
            if(r['recovery']?['context_owner_reviewed']!=true)...[
              CheckboxListTile(key:const ValueKey('device-context-reviewed'),value:deviceContextReviewed,
                title:const Text('He revisado que el dispositivo y contexto de medida sean comparables.'),
                onChanged:(v)=>setState(()=>deviceContextReviewed=v==true)),
              OutlinedButton(key:const ValueKey('compare-recovery'),onPressed:busy||!deviceContextReviewed?null:()=>requestReport({'action':'daily_joint_review','comparable_device_context_reviewed':true}),child:const Text('Comparar con mis 21 días anteriores')),
            ]else...[
              for(final item in {'sleep':'Sueño','hrv':'VFC nocturna','daily':'FC en reposo'}.entries)
                if(r['recovery']?['metrics']?[item.key]?['recent_median']!=null)
                  ListTile(dense:true,title:Text(item.value),subtitle:Text(
                    "Mediana reciente: ${_recoveryValue(r['recovery']['metrics'][item.key]['recent_median'],item.key)} · anterior: ${_recoveryValue(r['recovery']['metrics'][item.key]['prior_median'],item.key)}")),
            ],
            const Text('Comparación descriptiva, sin validación clínica ni puntuación de recuperación.'),
          ],
          if(r['subjective_history'] is Map)
            ExpansionTile(title:const Text('Tendencia de sensaciones · 7 / 21 días'),children:[
              for(final item in wellbeingLabels.entries)
                ListTile(dense:true,title:Text(item.value),
                  subtitle:Text("Mediana reciente: ${r['subjective_history'][item.key]?['metrics']?['recent_median']??'Sin comparación'} · anterior: ${r['subjective_history'][item.key]?['metrics']?['prior_median']??'Sin comparación'}\nCobertura: ${r['subjective_history'][item.key]?['coverage']?['recent']??0}/7 · ${r['subjective_history'][item.key]?['coverage']?['baseline']??0}/21")),
              const Text('Escala personal ordinal de 1 a 5, sin puntuación conjunta.'),
            ]),
          if(r['review_indicators']?['status']=='observations_require_review')
            const Text('Hay cambios observados o sensaciones bajas que conviene revisar. No constituyen un diagnóstico de fatiga.'),
          if(r['interruption']?['status']=='paused'||r['interruption']?['status']=='return_review')
            const Text('Tienes una pausa o vuelta supervisada activa.'),
          const Text('Entrenamientos previstos para hoy:'),
          if((r['today_sessions'] as List? ?? []).isEmpty)const Text('Sin sesiones registradas en el calendario.'),
          for(final row in r['today_sessions']??[])
            ListTile(title:Text(row['title'].toString()),subtitle:Text("${row['minutes']} min · ${row['completed']==true?'Marcada realizada':'Pendiente'}")),
          const Text('La adaptación diaria está bloqueada hasta revisar el plan, sensaciones, síntomas, recuperación y carga.'),
        ],
        if(isRecovery)...[
          Text(recoveryLabels[recoveryStatus]??'Revisión de recuperación pendiente.'),
          if(recoveryStatus=='consent_required')...[
            const Text('El servidor recopilará las últimas 28 fechas cerradas de sueño, VFC nocturna y frecuencia cardíaca en reposo desde tu cuenta personal configurada. La copia se cifra y puedes revocar la autorización. No se usan todavía para ajustar automáticamente entrenamientos.'),
            CheckboxListTile(key:const ValueKey('recovery-consent'),value:recoveryConsent,
              title:const Text('Autorizo estos datos de recuperación y confirmo que la cuenta Garmin es mía.'),
              onChanged:(v)=>setState(()=>recoveryConsent=v==true)),
            FilledButton(key:const ValueKey('recovery-grant'),onPressed:recoveryConsent?()=>requestReport({'action':'grant_recovery','consent':true,'own_account':true}):null,
              child:const Text('Autorizar recuperación Garmin')),
          ],
          if(recoveryCoverage!=null&&recoverySources!=null)...[
            Text("Ventana: ${r['start']} — ${r['end']}"),
            for(final item in {'sleep':'Sueño','hrv':'VFC nocturna','daily':'FC en reposo'}.entries)
              ListTile(contentPadding:EdgeInsets.zero,title:Text(item.value),
                subtitle:Text(sourceLabels[recoverySources[item.key]]??'No disponible'),
                trailing:Text("${recoveryCoverage[item.key]} / 28 días")),
            if(r['sleep_window_coverage'] is Map)
              Text("Sueño: ${r['sleep_window_coverage']['confirmed']} ventanas confirmadas; ${r['sleep_window_coverage']['not_reported']} sin confirmación comunicada."),
            const Text('Últimas siete fechas de la copia:'),
            for(final day in recoveryRecent)
              Card(child:ListTile(
                title:Text(day['date'].toString()),
                subtitle:Text("Sueño: ${day['sleep_seconds']==null?'Sin dato':"${(day['sleep_seconds']/3600).toStringAsFixed(1)} h"} · VFC: ${day['overnight_hrv_ms']==null?'Sin dato':"${day['overnight_hrv_ms']} ms"} · FC reposo: ${day['resting_hr_bpm']==null?'Sin dato':"${day['resting_hr_bpm']} ppm"}"),
              )),
            const Text('VFC nocturna del proveedor, no RMSSD calculado de forma independiente. No hay comparación entre dispositivos ni una puntuación de recuperación validada.'),
          ],
          OutlinedButton(onPressed:busy?null:()=>requestReport({'action':'daily_joint_review'}),child:const Text('Revisar carga y sensaciones')),
          if(r['consented']==true)
            OutlinedButton(key:const ValueKey('recovery-revoke'),onPressed:()async{
              final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
                title:const Text('¿Revocar recuperación Garmin?'),
                content:const Text('Se detendrá la recopilación y se eliminará la copia activa. Las copias de seguridad antiguas pueden conservar datos cifrados.'),
                actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),
                  FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Revocar y borrar'))],
              ));
              if(mounted&&ok==true)await requestReport({'action':'revoke_recovery','confirm':true});
            },child:const Text('Revocar autorización y borrar copia activa')),
        ],
        if(!isAccepted&&calendarDay!=null&&widget.onSaved!=null&&
           (r['status']=='baseline_conflict'||r['status']=='already_archived'))
          OutlinedButton(onPressed:busy?null:()=>widget.onSaved!(calendarDay),child:const Text('Ver sesiones en Calendario')),
        if(isAccepted)...[
          Text("Nuevas sesiones: ${r['created']} · Sesiones aceptadas aún en calendario: ${r['remaining_sessions']}"),
          Text("Semana desde ${r['week_start']}. En Calendario podrás descargar sus archivos FIT."),
          if(widget.onSaved!=null&&acceptedWeek!=null)
            FilledButton(key:const ValueKey('view-accepted-plan'),onPressed:busy?null:()=>widget.onSaved!(acceptedWeek),child:const Text('Ver en Calendario')),
        ],
        if(isBaseline&&r['status']=='review_required')...[
          Text("Semana desde ${r['week_start']}"),
          for(final row in r['sessions']??[])
            ListTile(title:Text(row['title'].toString()),subtitle:Text("${row['date']} · ${row['minutes']} min")),
          const Text('Confirma solo cuando el calendario esté revisado. La referencia quedará en el historial incluso si borras sesiones. Si vas a aceptar sesiones del entrenador, hazlo antes de conservar una referencia manual. La aceptación ya incluye su propia referencia.'),
          CheckboxListTile(key:const ValueKey('baseline-confirm'),title:const Text('Confirmo la referencia prevista'),value:baselineConfirmed,onChanged:(v)=>setState(()=>baselineConfirmed=v==true)),
          FilledButton(key:const ValueKey('baseline-submit'),onPressed:baselineConfirmed?()=>requestReport({'action':'confirm_baseline','ticket':r['ticket'],'confirm':true}):null,child:const Text('Conservar referencia')),
        ],
        if(isChecklist)...[
          if(r['interruption']?['status']=='return_review')
            Text("Vuelta supervisada · límite semanal ${r['interruption']['weekly_cap_minutes']} min · límite por sesión ${r['interruption']['session_cap_minutes']} min."),
          const Text('Marca cada fecha solo si todos sus entrenamientos están registrados o si realmente no entrenaste. Si faltan actividades, sincroniza o corrige el historial antes de continuar. La revisión caduca a los 15 minutos.'),
          if(days.isNotEmpty)...[
            Text("Fechas revisadas · ${confirmedDates.length} de ${days.length}"),
            LinearProgressIndicator(value:confirmedDates.length/days.length),
          ],
          for(final day in days)
            CheckboxListTile(
              key:ValueKey("review-day-${day['date']}"),
              contentPadding:EdgeInsets.zero,
              title:Text(day['date'].toString()),
              subtitle:Text(day['sessions']==0?'Sin registros: confirmo que no entrené':"${day['sessions']} actividades · ${day['minutes']} min: confirmo historial completo"),
              value:confirmedDates.contains(day['date']),
              onChanged:(v)=>setState((){if(v==true){confirmedDates.add(day['date'].toString());}else{confirmedDates.remove(day['date']);}}),
            ),
          const Divider(),
          Text("Disponibilidad semanal: ${availability?['weekly_minutes']??'Sin indicar'} min"),
          for(final day in weekDays.entries)
            Text("${day.value}: ${daily?[day.key]??'Sin indicar'} min"),
          const Text('Sesiones ya previstas la próxima semana:'),
          if((r['existing_sessions'] as List? ?? []).isEmpty)const Text('Ninguna registrada.'),
          for(final row in r['existing_sessions']??[])
            Text("${row['date']} · ${row['title']} · ${row['minutes']} min"),
          const Text('Competiciones recientes y próximas:'),
          if((r['competitions'] as List? ?? []).isEmpty)const Text('Ninguna registrada.'),
          for(final row in r['competitions']??[])
            Text("${row['date']} · ${row['discipline']} · prioridad ${row['priority']}"),
          for(final note in r['weekly_context']??[]) Text(note.toString()),
          if(config?['roadmap'] is List)
            ExpansionTile(title:const Text('Plan de temporada'),subtitle:const Text('Previsión en minutos · sin guardar sesiones'),children:[
              const Padding(padding:EdgeInsets.all(12),child:Text('Ejemplo según tus dos últimas semanas completas registradas y tu disponibilidad. Se recalcula al abrir el borrador. Revisa cada semana antes de entrenar.')),
              for(final week in config!['roadmap'])
                ListTile(dense:true,title:Text(week['label'].toString()),subtitle:Text("${week['start']} — ${week['end']}\n${week['detail'] ?? ''}${week['next_primary_date']!=null?'\nPróxima prueba A: ${week['next_primary_date']}':''}")),
            ]),
          if(config?['horizon']!=null)Text(config!['horizon'].toString()),
          if(config?['focus']!=null)Text(focuses[config!['focus']]??'Revisión semanal',style:Theme.of(context).textTheme.titleMedium),
          if(config?['reason']!=null)Text("Propuesta inicial · ${config!['reason']}"),
          if(config!=null)...[
            if(refs.isNotEmpty)const Text('Elige solo una referencia vigente para el sensor que usarás. La adaptación diaria permite sustituir intervalos por recuperación.'),
            if((r['weekly_context'] as List? ?? []).isNotEmpty)
              TextButton.icon(icon:const Icon(Icons.trending_down),label:const Text('Prefiero descargar tras revisar mi recuperación'),
                onPressed:template.endsWith('/deload')?null:()=>setState((){
                  template="${template.split('/').first}/deload";
                  checks['efforts_reviewed']=false;
                })),
            DropdownButton<String>(value:template,isExpanded:true,items:[
              const DropdownMenuItem(value:'open',child:Text('Esfuerzo libre')),
              const DropdownMenuItem(value:'open/deload',child:Text('Descarga · esfuerzo libre')),
              for(final mode in ['open',...refs.keys])
                for(final entry in (config['choices'] as Map).entries)
                  if((mode!='open'||!['easy','deload'].contains(entry.key)) &&
                    (config['mode_choices'] is Map
                      ? ((config['mode_choices'][mode] as List?)??[]).contains(entry.key)
                      : mode!='open'&&(['easy','deload'].contains(entry.key)||(mode=='power'&&!isAdaptive&&event==null))))
                    DropdownMenuItem(value:'$mode/${entry.key}',child:Text(mode=='open'?"${entry.value} · esfuerzo libre":"${entry.value} · ${mode=='power' ? '${refs[mode]['watts']} W FTP' : 'VT1 ${refs[mode]['vt1_bpm']} ppm'} · ${refs[mode]['date']??'Perfil'}",overflow:TextOverflow.ellipsis)),
            ],onChanged:(v)=>setState((){template=v??'open';checks['efforts_reviewed']=false;})),
            const Text('Las sesiones específicas requieren una semana compatible, disponibilidad y sensaciones revisadas. Para los intervalos se requieren 50 minutos separados de salidas largas.'),
            if(config['modality_context'] is Map)...[
              Text("Modalidad de referencia · ${config['modality_context']['label']}"),
              for(final cue in config['modality_context']['route_cues']??[])Text(cue.toString()),
              if(config['modality_context']['training_venues'] is Map)
                Text((config['modality_context']['training_venues'] as Map).isEmpty?'Entorno de los días sin indicar. Puedes definirlo en Configurar usuario.':
                  'Entorno declarado · ${(config['modality_context']['training_venues'] as Map).entries.map((e)=>"${['Lu','Ma','Mi','Ju','Vi','Sá','Do'][int.parse(e.key.toString())]} ${e.value=='indoor'?'rodillo':'exterior'}").join(' · ')}'),
            ],
            if(config['library'] is List)
              ExpansionTile(title:const Text('Biblioteca de sesiones'),children:[
                for(final family in config['library'])
                  ListTile(dense:true,title:Text(family['label'].toString()),subtitle:Text("${family['purpose']} ${family['limit']}\nMínimo: ${family['min_minutes']} min. ${(config['choices'] as Map).containsKey(family['id'])?'Opción para revisar':'No disponible en este contexto'}.")),
              ]),
          ],
          if(event!=null)...[
            Text("${focuses[event['focus']]} · ${event['week_start']} — ${event['week_end']}",style:Theme.of(context).textTheme.titleMedium),
            const Text('Indica minutos completos para esta revisión. Incluye las carreras y las sesiones ya previstas en el límite semanal. El entrenador puede reducirlo.'),
            if(event['cap_hint'] is Map && event['cap_hint']['suggested_total_cap_minutes']!=null)
              Text("Punto de partida orientativo: ${event['cap_hint']['suggested_total_cap_minutes']} min (referencia de ${event['cap_hint']['observed_reference_minutes']} min registrados). No es un límite fisiológico; ajusta tras revisar tus circunstancias."),
            for(final race in races)
              TextField(key:ValueKey("race-${race['id']}"),keyboardType:TextInputType.number,
                decoration:InputDecoration(labelText:"Carrera ${race['date']} · ${race['discipline']} · ${race['priority']}",helperText:race['scenario_minutes_hint']!=null?"Escenario guardado: ${race['scenario_minutes_hint']} min. Confirma la duración.":'Duración estimada en minutos (1–1440)'),
                onChanged:(v)=>setState((){raceMinutes[race['id']]=int.tryParse(v)??0;eventConfirmed=false;})),
            TextField(key:const ValueKey('event-cap'),keyboardType:TextInputType.number,
              decoration:const InputDecoration(labelText:'Límite total semanal (min)',helperText:'Entre 1 y 10080 minutos'),
              onChanged:(v)=>setState((){eventCap=int.tryParse(v);eventConfirmed=false;})),
            CheckboxListTile(key:const ValueKey('event-confirm'),contentPadding:EdgeInsets.zero,
              title:const Text('He revisado la recuperación y el límite de esta semana.'),
              value:eventConfirmed,onChanged:(v)=>setState(()=>eventConfirmed=v==true)),
          ],
          const Text('Sensaciones de hoy (1–5):'),
          for(final item in wellbeingLabels.entries)
            Text("${item.value}: ${wellbeing?[item.key]??'Sin registrar'}"),
          const Text('Si tienes síntomas o necesitas revisar tu recuperación, no confirmes el borrador. Actualiza tus sensaciones desde Inicio.'),
          for(final item in checkLabels.entries)
            CheckboxListTile(key:ValueKey(item.key),contentPadding:EdgeInsets.zero,title:Text(item.key=='efforts_reviewed'&&template=='open/sprint'?'Confirmo un lugar seguro y aceleraciones controladas, no máximas, tras revisar mis esfuerzos recientes.':item.key=='efforts_reviewed'&&!template.startsWith('open')?'Confirmo la referencia, el sensor y la intensidad elegida tras revisar los esfuerzos recientes.':item.value),
              value:checks[item.key],onChanged:(v)=>setState(()=>checks[item.key]=v==true)),
          if(isAdaptive)...[
            const Divider(),
            Text("Referencia original: semana desde ${r['previous_week']}"),
            const Text('Declara el resultado de cada sesión y elige sus actividades reales. Una actividad no puede vincularse a dos sesiones. No se evalúa el cumplimiento de intensidad.'),
            for(final row in previous)...[
              Text("${row['date']} · ${row['title']} · ${row['minutes']} min",style:Theme.of(context).textTheme.titleSmall),
              DropdownButton<String>(
                key:ValueKey("outcome-${row['id']}"),value:outcomes[row['id'].toString()]??'unknown',isExpanded:true,
                items:[for(final e in outcomeLabels.entries)DropdownMenuItem(value:e.key,child:Text(e.value))],
                onChanged:(v)=>setState((){final id=row['id'].toString();outcomes[id]=v??'unknown';if(v!='completed'&&v!='partial'){links.remove(id);}}),
              ),
              if(['completed','partial'].contains(outcomes[row['id'].toString()]))
                OutlinedButton(key:ValueKey("links-${row['id']}"),onPressed:()=>chooseLinks(row['id'].toString(),observed),
                  child:Text("Vincular actividades (${links[row['id'].toString()]?.length??0})")),
            ],
            if(usedLinks.toSet().length!=usedLinks.length)const Text('Hay actividades vinculadas más de una vez. Corrige los enlaces.'),
            for(final item in adaptiveLabels.entries)
              CheckboxListTile(key:ValueKey(item.key),contentPadding:EdgeInsets.zero,title:Text(item.value),
                value:adaptiveChecks[item.key],onChanged:(v)=>setState(()=>adaptiveChecks[item.key]=v==true)),
            DropdownButton<String>(key:const ValueKey('adaptive-decision'),isExpanded:true,value:decision,
              items:const [
                DropdownMenuItem(value:'unknown',child:Text('Selecciona una decisión')),
                DropdownMenuItem(value:'maintain',child:Text('Mantener sin aumentar el volumen')),
                DropdownMenuItem(value:'reduce',child:Text('Reducir el volumen')),
                DropdownMenuItem(value:'consider_progression',child:Text('Revisar aumento dentro de lo ya realizado')),
              ],onChanged:(v)=>setState(()=>decision=v??'unknown')),
            if(decision=='consider_progression')const Text('Solo sesiones suaves y un límite explícito, sin superar lo ya realizado ni el menor volumen verificado. Requiere dos semanas revisadas y todas las sesiones realizadas. El límite no es una cuota.'),
            if(['reduce','consider_progression'].contains(decision))TextField(key:const ValueKey('adaptive-cap'),keyboardType:TextInputType.number,
              decoration:const InputDecoration(labelText:'Límite semanal revisado (min)'),onChanged:(v)=>setState(()=>reducedCap=int.tryParse(v))),
          ],
          if(!ready)Text(confirmedDates.length<days.length?'Revisa las fechas pendientes.':!eventReady?'Completa el límite semanal, las carreras y la confirmación de recuperación.':!adaptiveReady?'Revisa los resultados y la decisión de volumen.':'Completa las confirmaciones solo si corresponden.'),
          FilledButton(key:const ValueKey('local-preview'),onPressed:ready?()=>requestReport({
            if(template!='open')'structure':{'mode':template.split('/').first,'kind':template.split('/').last,'confirmed':true},
            if(event!=null)'event_review':{'confirmed':eventConfirmed,'cap_minutes':eventCap,'race_minutes':Map<String,int>.of(raceMinutes)},
            'action':isAdaptive?'preview_adaptation':'preview_draft','ticket':r['ticket'],'confirmed_dates':confirmedDates.toList(),...checks,
            if(isAdaptive)...{
              'session_outcomes':[for(final row in previous){'session_id':row['id'].toString(),'status':outcomes[row['id'].toString()],
                  'activity_ids':links[row['id'].toString()]?.toList()??<String>[] }],
              'decision':decision,'reviewed_cap_minutes':['reduce','consider_progression'].contains(decision)?reducedCap:null,...adaptiveChecks,
            },
          }):null,child:const Text('Consultar borrador sin guardar')),
        ],
        if(isAdaptivePreview&&adherence!=null)...[
          Text("Previsto: ${adherence['planned_minutes']} min · Registrado: ${adherence['observed_minutes']} min"),
          Text("Actividades sin enlace: ${adherence['unplanned_or_unlinked_activities']}"),
          if(r['nonprogression_ceiling_minutes']!=null)Text("Techo de revisión sin progresión: ${r['nonprogression_ceiling_minutes']} min"),
          if(r['reviewed_progression_ceiling_minutes']!=null)Text("Techo de aumento revisable dentro de lo observado: ${r['reviewed_progression_ceiling_minutes']} min"),
        ],
        if(isPreview&&r['status']=='draft_for_human_review')...[
          Text("${r['next_week_start']} — ${r['next_week_end']} · ${r['draft_minutes']} min de borrador"),
          if(basis!=null)...[
            if(budget!=null)
              Text("Límite de ${budget['cap_minutes']} min · ${budget['existing_minutes']} ya planificados · ${budget['race_minutes']} de competición"),
            if(basis['planned_distribution'] is Map)ExpansionTile(title:const Text('Reparto del tiempo previsto'),children:[
              Text("Intervalos: ${(basis['planned_distribution']['interval_seconds']/60).toStringAsFixed(1)} min"),
              Text("Recuperación explícita: ${(basis['planned_distribution']['recovery_seconds']/60).toStringAsFixed(1)} min"),
              Text("Otros pasos del borrador: ${(basis['planned_distribution']['other_draft_seconds']/60).toStringAsFixed(1)} min"),
              Text("Tiempo ya previsto y carreras sin clasificar: ${(basis['planned_distribution']['unclassified_committed_seconds']/60).toStringAsFixed(1)} min"),
              Text("Margen no asignado: ${basis['planned_distribution']['unused_minutes']} min"),
              const Text('Son objetivos de planificación, no tiempo real en zonas ni distribución fisiológica medida.'),
            ]),
            if(basis['modality'] is Map)
              Text("Modalidad · ${basis['modality']['label']}"),
            if(!targeted&&basis['explanation']!=null)Text(basis['explanation']),
            if(targeted)...[
              Text("${basis['target_mode']=='power'?'Potencia':'Pulso'} · ${focuses[basis['focus']]??'Semana revisada'}"),
              if(basis['week_focus']!=null)Text("Trabajo de la semana · ${basis['week_focus']}"),
              if(basis['explanation']!=null)Text(basis['explanation']),
              if(basis['original_minutes']!=null&&basis['original_minutes']!=r['draft_minutes'])
                Text("Antes del ajuste · ${basis['original_minutes']} min. Después · ${r['draft_minutes']} min."),
              if(basis['target_mode']=='hr')const Text('El FIT usa 30 ppm como mínimo técnico. Solo importa el límite superior.'),
            ],
            if(!targeted)ExpansionTile(title:const Text('¿Por qué entrenar por sensaciones?'),children:[
              if(basis['ftp_record']!=null)Text("FTP del historial del ${basis['ftp_record']['date']} · ${basis['ftp_record']['watts']} W"),
              if(basis['ftp_record']==null)const Text('Sin FTP histórico para esta fecha. El FTP del perfil se guarda por separado.'),
              if(basis['hr_record_date']!=null)Text("Umbrales de pulso registrados el ${basis['hr_record_date']}"),
              const Text('Este borrador usa esfuerzo libre. Para recibir objetivos FIT, elige una referencia vigente al preparar la semana.'),
              const Text('Se aplican tu disponibilidad y las semanas cerradas revisadas. Puedes consultar la recuperación antes de elegir. El entrenador no aumenta la carga automáticamente.'),
            ]),
          ],
          for(final row in r['sessions']??[])
            Card(child:ListTile(title:Text("${row['date']} · ${row['title']}"),
              subtitle:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
                Text("${row['minutes']} min · ${row['description']}"),
                for(final step in row['steps']??[])
                  Text("${stepLabels[step['intensity']]??'Paso libre'} · ${(step['seconds'] as int)%60==0 ? '${(step['seconds'] as int)~/60} min' : '${step['seconds']} s'}${step['target']=='heart_rate' ? " · hasta ${step['high']} ppm" : step['target']=='power' ? " · ${step['low']}–${step['high']} W" : ''}"),
              ]))),
          if(r['can_accept']==true&&reviewForAcceptance!=null)...[
            if(r['replanning']==true)
              const Text('La semana está vacía. Se conservará la referencia anterior en el historial.')
            else
              const Text('La aceptación añade estas sesiones a Calendario y conserva una referencia de toda la semana. No sustituye sesiones existentes ni envía archivos automáticamente.'),
            CheckboxListTile(key:const ValueKey('accept-confirm'),title:const Text('He revisado los pasos y confirmo guardar el borrador y la referencia semanal.'),
              value:acceptanceConfirmed,onChanged:busy?null:(v)=>setState(()=>acceptanceConfirmed=v==true)),
            FilledButton(key:const ValueKey('accept-submit'),onPressed:busy||!acceptanceConfirmed?null:()=>requestReport({
              'action':'accept_scientific_draft','offer':r['acceptance_offer'],'review':reviewForAcceptance,'confirm':true,
            }),child:const Text('Aceptar y añadir al calendario')),
          ],
        ],
        if(windows is Map)
          for(final key in ['last_7','last_30','last_90'])
            if(windows[key] is Map)Card(child:ListTile(
              title:Text({'last_7':'Últimos 7 días','last_30':'Últimos 30 días','last_90':'Últimos 90 días'}[key]!),
              subtitle:Text("${windows[key]['observed_sessions']} actividades · ${windows[key]['observed_minutes']} min\nMuestras: ${windows[key]['power_samples']} potencia · ${windows[key]['hr_samples']} FC"),
            )),
        if(summary is Map && summary['archive_coverage'] is Map)
          Text("Series FIT archivadas (90 días cerrados): ${summary['archive_coverage']['archived']} de ${summary['archive_coverage']['recorded']} actividades. La cobertura no acredita la integridad ni la calibración."),
        if(summary is Map && summary['observed_load'] is Map)
          ExpansionTile(title:const Text('Carga observada en FIT'),children:[
            if(summary['observed_load']['windows'] is Map)...[
              Text("Series con diagnóstico: ${summary['observed_load']['readable']} de ${summary['observed_load']['archived']} (90 días cerrados)."),
              const Text('Los escenarios usan referencias registradas. Pueden incluir ventanas interiores y dispositivos distintos. Son sumas parciales, sin equivalencia entre TSS, TRIMP y esfuerzo percibido.'),
              for(final key in ['7','30','90'])
                if(summary['observed_load']['windows'][key] is Map)
                  ListTile(title:Text('Últimos $key días'),subtitle:Text(
                    "${summary['observed_load']['windows'][key]['qualified_nonoverlapping']} actividades calificadas"
                    "\nTrabajo observado: ${summary['observed_load']['windows'][key]['observed_work_kj']??'—'} kJ"
                    "\nSesiones con NP observado: ${summary['observed_load']['windows'][key]['activities_with_observed_np']}"
                    "\nTSS escenario FIT: ${summary['observed_load']['windows'][key]['tss_recorded_ftp_scenario']['sum']??'—'} (${summary['observed_load']['windows'][key]['tss_recorded_ftp_scenario']['activities']} actividades)"
                    "\nTSS escenario FTP fechado: ${summary['observed_load']['windows'][key]['tss_dated_ftp_scenario']['sum']??'—'}"
                    "\nTRIMP escenario FC máxima FIT: ${summary['observed_load']['windows'][key]['trimp_recorded_hrmax_scenario']['sum']??'—'}"
                    "\nCarga por esfuerzo percibido: ${summary['observed_load']['windows'][key]['srpe_reported']['sum']??'—'}")),
              const Text('No se calcula CTL/ATL/TSB sin calendario y carga diarios confirmados.'),
              if(summary['observed_load']['performance_review'] is Map)
                ..._performanceEvidence(summary['observed_load']),

            ]else const Text('Diagnóstico de archivo no disponible.'),
          ]),
        for(final reason in r['reasons']??[])Padding(padding:const EdgeInsets.only(top:6),child:Text('• $reason')),
        if(r['notice']!=null&&r['replanning']!=true)Text(r['notice'].toString()),
        if(isReview&&(r['season'] as List?)?.isNotEmpty==true)
          ExpansionTile(title:const Text('Esquema orientativo de temporada'),children:[
            for(final week in r['season'])
              ListTile(title:Text(focuses[week['focus']]??'Revisión'),subtitle:Text("${week['week_start']} — ${week['week_end']}")),
          ]),
      ],
    ];
    if(widget.embedded)return Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:children);
    return Scaffold(appBar:AppBar(title:const Text('Entrenador científico')),body:SafeArea(child:ListView(padding:const EdgeInsets.all(16),children:[Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:children)])));
  }
}
