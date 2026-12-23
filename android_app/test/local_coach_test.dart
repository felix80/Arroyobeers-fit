import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ciclismo_ia/local_coach.dart';
void main(){
  testWidgets('Seguimiento sin referencia no ofrece una decisión de entrenamiento',(tester)async{
    tester.view.physicalSize=const Size(900,1300);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      return {'mode':'training_followup','status':'descriptive_only','reference_sessions':0,
        'counts':<String,dynamic>{},'subjective_days':0,'rows':<dynamic>[]};
    })));
    await tester.tap(find.byKey(const ValueKey('coach-more')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('local-followup')));
    await tester.tap(find.byKey(const ValueKey('local-followup')));
    await tester.pumpAndSettle();
    expect(calls,[{'action':'training_followup'}]);
    expect(find.text('Seguimiento de sesiones'),findsOneWidget);
    expect(find.text('Aún no hay sesiones cerradas con una referencia semanal previa.'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
  testWidgets('Pausa y estado de vuelta requieren acción explícita',(tester)async{
    tester.view.physicalSize=const Size(900,1300);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      final paused=body['action']=='pause_training';
      return {'mode':'training_interruption','status':paused?'paused':'normal',
        'notice':'Estado de planificación','interruption':{'status':paused?'paused':'normal','revision':paused?'1:1':'none','began_on':'2026-12-22'}};
    })));
    await tester.tap(find.byKey(const ValueKey('coach-more')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('local-interruption')));
    await tester.tap(find.byKey(const ValueKey('local-interruption')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('pause-training')));
    await tester.tap(find.byKey(const ValueKey('pause-training')));
    await tester.pumpAndSettle();
    expect(calls.length,1);
    expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton,'Confirmar')).onPressed,isNull);
    await tester.tap(find.byKey(const ValueKey('interruption-confirm')));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton,'Confirmar'));
    await tester.pumpAndSettle();
    expect(calls.last,{'action':'pause_training','revision':'none','confirm':true});
    expect(find.byKey(const ValueKey('start-return')),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
  testWidgets('El entrenador científico analiza sin guardar planes',(tester)async{
    tester.view.physicalSize=const Size(900,1000);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      return {'status':'analysis_only','summary':{'windows':{'last_7':{'observed_sessions':1,'observed_minutes':75,'power_samples':10,'hr_samples':20}}},
        'reasons':['Calendario pendiente'],'notice':'Solo lectura'};
    })));
    expect(find.byKey(const ValueKey('coach-more')),findsOneWidget);
    expect(find.byKey(const ValueKey('local-baseline')),findsNothing);
    await tester.ensureVisible(find.byKey(const ValueKey('local-generate')));
    await tester.tap(find.byKey(const ValueKey('local-generate')));
    await tester.pumpAndSettle();
    expect(calls,[<String,dynamic>{}]);
    expect(find.text('Datos registrados'),findsOneWidget);
    expect(find.text('Últimos 7 días'),findsOneWidget);
    expect(find.byKey(const ValueKey('local-save')),findsNothing);
    expect(tester.takeException(),isNull);
  });
  testWidgets('La revisión muestra bloqueos sin ofrecer guardado',(tester)async{
    tester.view.physicalSize=const Size(900,1000);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      return {'mode':'read_only_native_planning','status':'planning_review',
        'reasons':['Historial pendiente'],'season':[{'week_start':'2026-12-21','week_end':'2026-12-27','focus':'competition_review'}]};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('coach-more')));
    await tester.tap(find.byKey(const ValueKey('coach-more')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('local-review')));
    await tester.tap(find.byKey(const ValueKey('local-review')));
    await tester.pumpAndSettle();
    expect(calls,[{'action':'review_plan'}]);
    expect(find.text('Revisión de planificación'),findsOneWidget);
    expect(find.text('• Historial pendiente'),findsOneWidget);
    expect(find.byKey(const ValueKey('local-save')),findsNothing);
    await tester.ensureVisible(find.text('Esquema orientativo de temporada'));
    await tester.tap(find.text('Esquema orientativo de temporada'));
    await tester.pumpAndSettle();
    expect(find.text('Competición: revisar'),findsOneWidget);
  });
  testWidgets('Borrador exige revisión individual y no guarda',(tester)async{
    tester.view.physicalSize=const Size(1000,2200);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      if(body['action']=='prepare_draft')return {
        'mode':'draft_checklist','ticket':'test-ticket',
        'structure_options':{'suggested':'open/deload','references':<String,dynamic>{},'choices':{'easy':'Resistencia','deload':'Descarga'}},
        'days':[{'date':'2026-12-19','sessions':0,'minutes':0},{'date':'2026-12-18','sessions':1,'minutes':45}],
        'availability':{'weekly_minutes':240,'daily_minutes':{'mon':60}},
        'existing_sessions':[],'competitions':[],'wellbeing':{'sleep':4,'legs':4,'stress':4,'motivation':4},
      };
      return {'mode':'supervised_draft_preview','status':'draft_for_human_review','sessions':[
        {'date':'2026-12-21','title':'Resistencia suave','minutes':30,'description':'Borrador sin objetivos numéricos'}],
        'next_week_start':'2026-12-21','next_week_end':'2026-12-27','draft_minutes':30};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('local-draft')));
    await tester.tap(find.byKey(const ValueKey('local-draft')));
    await tester.pumpAndSettle();
    final preview=find.byKey(const ValueKey('local-preview'));
    expect(tester.widget<FilledButton>(preview).onPressed,isNull);
    for(final key in ['review-day-2026-12-19','review-day-2026-12-18','calendar_reviewed','efforts_reviewed','load_reviewed','symptoms_none']){
      final item=find.byKey(ValueKey(key));
      await tester.ensureVisible(item);
      await tester.tap(item);
      await tester.pumpAndSettle();
    }
    expect(tester.widget<FilledButton>(preview).onPressed,isNotNull);
    await tester.ensureVisible(preview);
    await tester.ensureVisible(preview);
    await tester.tap(preview);
    await tester.pumpAndSettle();
    expect(calls.length,2);
    expect(calls.last['confirmed_dates'],['2026-12-19','2026-12-18']);
    expect(calls.last['ticket'],'test-ticket');
    expect(calls.last['structure'],{'mode':'open','kind':'deload','confirmed':true});
    expect(calls.last['action'],'preview_draft');
    expect(find.text('Borrador semanal para revisión'),findsOneWidget);
    expect(find.byKey(const ValueKey('local-save')),findsNothing);
    expect(tester.takeException(),isNull);
  });
  testWidgets('Conservar referencia exige confirmación explícita',(tester)async{
    tester.view.physicalSize=const Size(1000,1300);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      if(body['action']=='prepare_baseline')return {'mode':'baseline_archive','status':'review_required',
        'week_start':'2026-12-21','ticket':'example','sessions':[{'title':'Sesión prevista','date':'2026-12-21','minutes':60}]};
      return {'mode':'baseline_archive','status':'archived','notice':'Referencia conservada'};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('coach-more')));
    await tester.tap(find.byKey(const ValueKey('coach-more')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('local-baseline')));
    await tester.tap(find.byKey(const ValueKey('local-baseline')));
    await tester.pumpAndSettle();
    final submit=find.byKey(const ValueKey('baseline-submit'));
    expect(tester.widget<FilledButton>(submit).onPressed,isNull);
    await tester.ensureVisible(find.byKey(const ValueKey('baseline-confirm')));
    await tester.tap(find.byKey(const ValueKey('baseline-confirm')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(submit);
    await tester.tap(submit);
    await tester.pumpAndSettle();
    expect(calls.last,{'action':'confirm_baseline','ticket':'example','confirm':true});
    expect(find.text('Referencia conservada'),findsOneWidget);
  });
  testWidgets('Adaptación requiere resultado y enlaces explícitos',(tester)async{
    tester.view.physicalSize=const Size(1300,3000);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      if(body['action']=='prepare_adaptation')return {'mode':'adaptive_checklist','status':'review_required','ticket':'example',
        'days':[{'date':'2026-12-21','sessions':1,'minutes':45}],
        'previous_week':'2026-12-21','previous_sessions':[{'id':'p1','date':'2026-12-21','title':'Prevista','minutes':60}],
        'observed_activities':[{'id':'a1','title':'Actividad de ejemplo','date':'2026-12-21','minutes':45}],
        'existing_sessions':[],'competitions':[]};
      return {'mode':'adaptive_preview','status':'review_required','adherence':{'planned_minutes':60,'observed_minutes':45,'unplanned_or_unlinked_activities':0},'sessions':[]};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('coach-more')));
    await tester.tap(find.byKey(const ValueKey('coach-more')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('local-adapt')));
    await tester.tap(find.byKey(const ValueKey('local-adapt')));
    await tester.pumpAndSettle();
    final preview=find.byKey(const ValueKey('local-preview'));
    expect(tester.widget<FilledButton>(preview).onPressed,isNull);
    for(final key in ['review-day-2026-12-21','calendar_reviewed','efforts_reviewed','load_reviewed','symptoms_none','missed_reviewed','unplanned_reviewed','other_load_reviewed','calendar_changes_reviewed']){
      final f=find.byKey(ValueKey(key));await tester.ensureVisible(f);await tester.tap(f);await tester.pumpAndSettle();
    }
    await tester.ensureVisible(find.byKey(const ValueKey('outcome-p1')));
    await tester.tap(find.byKey(const ValueKey('outcome-p1')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Parcial').last);await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('links-p1')));
    await tester.tap(find.byKey(const ValueKey('links-p1')));await tester.pumpAndSettle();
    await tester.tap(find.text('Actividad de ejemplo'));await tester.pumpAndSettle();
    await tester.tap(find.text('Confirmar enlaces'));await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('adaptive-decision')));
    await tester.tap(find.byKey(const ValueKey('adaptive-decision')));await tester.pumpAndSettle();
    await tester.tap(find.text('Mantener sin aumentar el volumen').last);await tester.pumpAndSettle();
    expect(tester.widget<FilledButton>(preview).onPressed,isNotNull);
    await tester.ensureVisible(preview);
    await tester.tap(preview);await tester.pumpAndSettle();
    expect(calls.last['action'],'preview_adaptation');
    expect(calls.last['session_outcomes'],[{'session_id':'p1','status':'partial','activity_ids':['a1']}]);
    expect(find.text('Previsto: 60 min · Registrado: 45 min'),findsOneWidget);
    expect(find.byKey(const ValueKey('local-save')),findsNothing);
  });
  testWidgets('Aceptar exige confirmación y conserva exactamente la revisión',(tester)async{
    tester.view.physicalSize=const Size(1000,2200);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    DateTime? opened;
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,onSaved:(day)=>opened=day,request:(body)async{
      calls.add(body);
      if(body['action']=='prepare_draft')return {'mode':'draft_checklist','ticket':'review-ticket',
        'days':[{'date':'2026-12-19','sessions':1,'minutes':45}],
        'availability':{'weekly_minutes':240,'daily_minutes':{'mon':60}},'existing_sessions':[],'competitions':[]};
      if(body['action']=='preview_draft')return {'mode':'supervised_draft_preview','status':'draft_for_human_review','can_accept':true,
        'acceptance_offer':'offer-ticket','next_week_start':'2026-12-21','next_week_end':'2026-12-27','draft_minutes':30,
        'sessions':[{'date':'2026-12-21','title':'Resistencia suave','minutes':30,'description':'Borrador','steps':[{'seconds':1800,'intensity':'active','target':'open'}]}]};
      return {'mode':'accepted_scientific_plan','status':'accepted','created':1,'remaining_sessions':1,'week_start':'2026-12-21'};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('local-draft')));
    await tester.tap(find.byKey(const ValueKey('local-draft')));
    await tester.pumpAndSettle();
    for(final key in ['review-day-2026-12-19','calendar_reviewed','efforts_reviewed','load_reviewed','symptoms_none']){
      final f=find.byKey(ValueKey(key));await tester.ensureVisible(f);await tester.tap(f);await tester.pumpAndSettle();
    }
    await tester.ensureVisible(find.byKey(const ValueKey('local-preview')));
    await tester.tap(find.byKey(const ValueKey('local-preview')));await tester.pumpAndSettle();
    final submit=find.byKey(const ValueKey('accept-submit'));
    expect(find.text('Tramo suave · 30 min'),findsOneWidget);
    expect(tester.widget<FilledButton>(submit).onPressed,isNull);
    await tester.ensureVisible(find.byKey(const ValueKey('accept-confirm')));
    await tester.ensureVisible(find.byKey(const ValueKey('accept-confirm')));
    await tester.tap(find.byKey(const ValueKey('accept-confirm')));await tester.pumpAndSettle();
    await tester.ensureVisible(submit);await tester.tap(submit);await tester.pumpAndSettle();
    expect(calls.last,{'action':'accept_scientific_draft','offer':'offer-ticket','review':calls[1],'confirm':true});
    expect(find.text('Entrenamientos aceptados'),findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('view-accepted-plan')));
    await tester.ensureVisible(find.byKey(const ValueKey('view-accepted-plan')));
    await tester.tap(find.byKey(const ValueKey('view-accepted-plan')));
    expect(opened,DateTime(2026,12,21));
  });
  testWidgets('Carrera y límite semanal se confirman y se conservan hasta aceptar',(tester)async{
    tester.view.physicalSize=const Size(1000,4500);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    DateTime? opened;
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,onSaved:(day)=>opened=day,request:(body)async{
      calls.add(body);
      if(body['action']=='prepare_draft')return {'mode':'draft_checklist','ticket':'review-ticket',
        'event_context':{'week_start':'2026-12-21','week_end':'2026-12-27','focus':'competition_review',
          'races':[{'id':'22','date':'2026-12-27','discipline':'road','priority':'A'}]},
        'days':[{'date':'2026-12-19','sessions':1,'minutes':45}],
        'availability':{'weekly_minutes':240,'daily_minutes':{'mon':60}},'existing_sessions':[],'competitions':[]};
      if(body['action']=='preview_draft')return {'mode':'supervised_draft_preview','status':'draft_for_human_review','can_accept':true,
        'basis':{'budget':{'cap_minutes':90,'existing_minutes':0,'race_minutes':60}},
        'acceptance_offer':'offer-ticket','next_week_start':'2026-12-21','next_week_end':'2026-12-27','draft_minutes':30,
        'sessions':[{'date':'2026-12-21','title':'Resistencia suave','minutes':30,'description':'Borrador','steps':[{'seconds':1800,'intensity':'active','target':'open'}]}]};
      return {'mode':'accepted_scientific_plan','status':'accepted','created':1,'remaining_sessions':1,'week_start':'2026-12-21'};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('local-draft')));
    await tester.tap(find.byKey(const ValueKey('local-draft')));
    await tester.pumpAndSettle();
    for(final key in ['review-day-2026-12-19','calendar_reviewed','efforts_reviewed','load_reviewed','symptoms_none']){
      final f=find.byKey(ValueKey(key));await tester.ensureVisible(f);await tester.tap(f);await tester.pumpAndSettle();
    }
    final preview=find.byKey(const ValueKey('local-preview'));
    expect(tester.widget<FilledButton>(preview).onPressed,isNull);
    await tester.enterText(find.byKey(const ValueKey('race-22')),'60');
    await tester.enterText(find.byKey(const ValueKey('event-cap')),'90');
    await tester.pumpAndSettle();
    expect(tester.widget<FilledButton>(preview).onPressed,isNull);
    final confirm=find.byKey(const ValueKey('event-confirm'));
    await tester.ensureVisible(confirm);await tester.tap(confirm);await tester.pumpAndSettle();
    await tester.ensureVisible(preview);
    await tester.tap(find.byKey(const ValueKey('local-preview')));await tester.pumpAndSettle();
    expect(calls.last['event_review'],{'confirmed':true,'race_minutes':{'22':60},'cap_minutes':90});
    expect(find.textContaining('Límite de 90 min'),findsOneWidget);
    final submit=find.byKey(const ValueKey('accept-submit'));
    expect(find.text('Tramo suave · 30 min'),findsOneWidget);
    expect(tester.widget<FilledButton>(submit).onPressed,isNull);
    await tester.ensureVisible(find.byKey(const ValueKey('accept-confirm')));
    await tester.ensureVisible(find.byKey(const ValueKey('accept-confirm')));
    await tester.tap(find.byKey(const ValueKey('accept-confirm')));await tester.pumpAndSettle();
    await tester.ensureVisible(submit);await tester.tap(submit);await tester.pumpAndSettle();
    expect(calls.last,{'action':'accept_scientific_draft','offer':'offer-ticket','review':calls[1],'confirm':true});
    expect(find.text('Entrenamientos aceptados'),findsOneWidget);
    await tester.ensureVisible(find.byKey(const ValueKey('view-accepted-plan')));
    await tester.ensureVisible(find.byKey(const ValueKey('view-accepted-plan')));
    await tester.tap(find.byKey(const ValueKey('view-accepted-plan')));
    expect(opened,DateTime(2026,12,21));
  });
  testWidgets('Recuperación Garmin requiere consentimiento separado y permite revocar',(tester)async{
    tester.view.physicalSize=const Size(1000,1800);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      if(body['action']=='recovery_status')return {'mode':'garmin_recovery','status':'consent_required','consented':false};
      if(body['action']=='grant_recovery')return {'mode':'garmin_recovery','status':'waiting_sync','consented':true};
      return {'mode':'garmin_recovery','status':'revoked','consented':false};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('local-recovery')));
    await tester.tap(find.byKey(const ValueKey('local-recovery')));await tester.pumpAndSettle();
    final grant=find.byKey(const ValueKey('recovery-grant'));
    expect(tester.widget<FilledButton>(grant).onPressed,isNull);
    await tester.ensureVisible(find.byKey(const ValueKey('recovery-consent')));
    await tester.tap(find.byKey(const ValueKey('recovery-consent')));await tester.pumpAndSettle();
    await tester.tap(grant);await tester.pumpAndSettle();
    expect(calls.last,{'action':'grant_recovery','consent':true,'own_account':true});
    await tester.ensureVisible(find.byKey(const ValueKey('recovery-revoke')));
    await tester.tap(find.byKey(const ValueKey('recovery-revoke')));await tester.pumpAndSettle();
    await tester.tap(find.text('Revocar y borrar'));await tester.pumpAndSettle();
    expect(calls.last,{'action':'revoke_recovery','confirm':true});
    expect(find.text('Autorización revocada y copia activa eliminada.'),findsOneWidget);
  });
  testWidgets('Revisión diaria muestra observaciones sin modificar sesiones',(tester)async{
    tester.view.physicalSize=const Size(1000,1800);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      return {'mode':'daily_joint_review','status':'review_required','as_of':'2026-12-20',
        'wellbeing_today':{'sleep':4},'load':{'7':{'recorded_minutes':60,'recorded_sessions':1}},
        'recovery':{'status':'no_current_snapshot'},'today_sessions':[{'title':'Sesión de hoy','minutes':45,'completed':false}]};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('coach-more')));
    await tester.tap(find.byKey(const ValueKey('coach-more')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('local-joint-review')));
    await tester.tap(find.byKey(const ValueKey('local-joint-review')));await tester.pumpAndSettle();
    expect(calls,[{'action':'daily_joint_review'}]);
    expect(find.text('Revisión diaria'),findsOneWidget);
    expect(find.text('Sin copia Garmin actual autorizada.'),findsOneWidget);
    expect(find.text('Sesión de hoy'),findsOneWidget);
    expect(find.byKey(const ValueKey('local-save')),findsNothing);
    expect(tester.takeException(),isNull);
  });
  testWidgets('Adaptación diaria consulta el motor sin guardar la sesión',(tester)async{
    tester.view.physicalSize=const Size(1000,2200);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      if(body['action']=='prepare_daily')return {'mode':'daily_adaptation','status':'review_required',
        'as_of':'2026-12-21','ticket':'daily-ticket','available_minutes':60,'started':false,
        'days':[{'date':'2026-12-20','sessions':0,'minutes':0}],
        'today_sessions':[{'id':'1','title':'Resistencia aeróbica suave','minutes':60}],
        'past_sessions':[],'observed_activities':[],'events':[],'wellbeing':{'sleep':4}};
      return {'mode':'daily_adaptation_preview','status':'review_only','action':'hold_for_review',
        'proposal':null,'blockers':['recent_calendar_incomplete'],'review_flags':[],'recovery_unknown':[]};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('local-daily-adapt')));
    await tester.tap(find.byKey(const ValueKey('local-daily-adapt')));await tester.pumpAndSettle();
    final submit=find.byKey(const ValueKey('daily-submit'));
    await tester.ensureVisible(submit);await tester.tap(submit);await tester.pumpAndSettle();
    expect(calls.last['action'],'preview_daily');
    expect(calls.last['ticket'],'daily-ticket');
    expect(calls.last['recovery_mode'],'garmin');
    expect(calls.last['confirmed_dates'],isEmpty);
    expect(find.text('Historial reciente no confirmado.'),findsOneWidget);
    expect(find.byKey(const ValueKey('accept-submit')),findsNothing);
    expect(tester.takeException(),isNull);
  });
  testWidgets('La reducción diaria exige confirmación y envía la oferta, no los pasos',(tester)async{
    tester.view.physicalSize=const Size(1000,2200);
    tester.view.devicePixelRatio=1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls=<Map<String,dynamic>>[];
    await tester.pumpWidget(MaterialApp(home:LocalCoachPage(demo:false,request:(body)async{
      calls.add(body);
      if(body['action']=='prepare_daily')return {'mode':'daily_adaptation','status':'review_required',
        'as_of':'2026-12-21','ticket':'daily-ticket','available_minutes':60,'started':false,
        'days':[],'today_sessions':[{'id':'1','title':'Resistencia aeróbica suave','minutes':60}],
        'past_sessions':[],'observed_activities':[],'events':[],'wellbeing':{}};
      if(body['action']=='preview_daily')return {'mode':'daily_adaptation_preview','status':'review_only',
        'action':'shorten_easy_for_review','proposal':{'minutes_cap':40},'blockers':[],'review_flags':[],'recovery_unknown':[],
        'can_accept':true,'daily_offer':'daily-offer','change':{'action':'shorten','before':{'minutes':60},
        'after':{'minutes':40,'steps':[{'seconds':2400,'intensity':'active'}]}}};
      return {'mode':'accepted_daily_adaptation','status':'accepted','as_of':'2026-12-21','before_minutes':60,'after_minutes':40};
    })));
    await tester.ensureVisible(find.byKey(const ValueKey('local-daily-adapt')));
    await tester.tap(find.byKey(const ValueKey('local-daily-adapt')));await tester.pumpAndSettle();
    final preview=find.byKey(const ValueKey('daily-submit'));
    await tester.ensureVisible(preview);await tester.tap(preview);await tester.pumpAndSettle();
    final submit=find.byKey(const ValueKey('daily-accept-submit'));
    expect(tester.widget<FilledButton>(submit).onPressed,isNull);
    final confirm=find.byKey(const ValueKey('daily-accept-confirm'));
    await tester.ensureVisible(confirm);await tester.tap(confirm);await tester.pumpAndSettle();
    await tester.ensureVisible(submit);await tester.tap(submit);await tester.pumpAndSettle();
    expect(calls.last,{'action':'accept_daily','offer':'daily-offer','review':calls[1],'confirm':true});
    expect(find.text('Adaptación guardada'),findsOneWidget);
    expect(tester.takeException(),isNull);
  });
}
