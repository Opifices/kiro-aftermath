'use strict';
// No remote API, CDN, dynamic scripts, HTML injection or agent-authored markup.
const $ = id => document.getElementById(id);
const state = {operationId: null, step: 0, completed: new Set(), busy: false, lastVerdict: null, snapshot: null};
const guideLabels = [
  '01 — Prepare operation', '02 — Dispatch + lose acknowledgement',
  '03 — Check retry decision', '04 — Observe receiver', '05 — Compare outcomes',
];
const meanings = {
  LEDGER_CONTINUITY_UNPROVEN:'The ledger and receiver no longer share a verified history. Dispatch is disabled; inspect the surviving evidence.',
  PRIOR_DISPATCH_WITNESS:'The independent receiver remembers a prior send or effect. A missing local attempt cannot authorize a new send.',
  DISPATCH_WITNESS_UNPROVEN:'The independent send witness is missing or inconsistent. No retry is authorized.',
  PRIOR_VIOLATION_POSSIBLE:'A previous duplicate cannot be ruled out. Review before changing remote state.',
  INITIAL_DISPATCH:'This is the first protected dispatch for this logical operation.',
  RETRY_GUARANTEE_NOT_CERTIFIED:'The receiver has not demonstrated that repeating this request is safe.',
  FRESH_KEY_WITHOUT_PROVEN_ABSENCE:'A new remote key might create a duplicate effect.',
  EFFECT_ALREADY_CONFIRMED:'A confirmed effect must not be dispatched as though it were absent.',
  POSSIBLE_CONCURRENT_DISPATCH:'A previous send may still be active. A local timeout cannot cancel it.',
  CONFLICTING_EVIDENCE:'The available observations disagree; new mutations are not justified.',
  SAME_KEY_RETRY_PROVEN:'The receiver guarantees that this same key does not create a second effect.',
  NO_PRIOR_ATTEMPT:'No earlier attempt exists. This cannot be classified as a retry.',
  INITIAL_ALREADY_ATTEMPTED:'An initial send has already been recorded. Re-evaluate the next action.',
  IDEMPOTENCY_WINDOW_UNPROVEN:'The retention window or retry window has not been proved.',
  UNSAFE_COMPATIBLE_WORLD:'A possible remote state would make this action unsafe.',
  ABSENCE_NOT_PROVEN:'No proof of absence is available; avoid a new remote key.',
};
const safeText = value => String(value === undefined || value === null ? '' : value);
const headers = () => ({
  'Authorization':'Bearer '+$('token').value,
  'Content-Type':'application/json',
  'X-Tenant':'local-tenant', 'X-Principal':'local-developer',
});
async function api(method,path,body,rawBody=false){
  const response=await fetch(path,{method,headers:headers(),signal:AbortSignal.timeout(20000),
    body:body===undefined?undefined:rawBody?body:JSON.stringify(body),cache:'no-store'});
  let payload;
  try {payload=await response.json()} catch {throw new Error('Gateway response uncertain: invalid JSON. Inspect before any retry.')}
  if (!payload || typeof payload!=='object' || Array.isArray(payload)) throw new Error('Gateway response uncertain: unexpected response shape. Inspect before any retry.');
  if (!response.ok){
    const detail=payload && payload.detail ? payload.detail : payload;
    const error=new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
    error.data=payload;
    throw error;
  }
  return payload;
}
function element(tag, className, text){
  const node=document.createElement(tag);
  if(className) node.className=className;
  if(text!==undefined) node.textContent=safeText(text);
  return node;
}
function clear(node){node.replaceChildren()}
function responseDetails(data){$('output').textContent=JSON.stringify(data,null,2)}
function notify(message){
  const box=$('notice');box.textContent=safeText(message);box.hidden=false;
}
function hideNotice(){$('notice').hidden=true}
function statusBadge(value){
  const chip=$('status');chip.textContent=value;
  chip.className='status-chip '+({'UNKNOWN':'unknown','EFFECT_CONFIRMED':'confirmed',
    'CONFLICTING_EVIDENCE':'conflict'}[value] || 'neutral');
}
function decisionView(result){
  const box=$('decisionResult');clear(box);
  const verdict=safeText(result.verdict||'NEED_OBSERVATION');
  const type={'ADMIT':'admitted','BLOCK':'blocked','NEED_OBSERVATION':'needs-observation','REVIEW':'review'}[verdict] || 'awaiting';
  box.className='decision-box '+type;
  box.appendChild(element('span','decision-icon',({'ADMIT':'✓','BLOCK':'×','NEED_OBSERVATION':'?','REVIEW':'!'}[verdict]||'—')));
  const text=element('div');
  text.appendChild(element('strong',null,({'ADMIT':'Admitted — under the mock contract','BLOCK':'Blocked — unsafe continuation','NEED_OBSERVATION':'More evidence required','REVIEW':'Review required'}[verdict]||verdict)));
  const reason=safeText(result.reason_code||'');
  text.appendChild(element('p',null,meanings[reason]||reason.replaceAll('_',' ').toLowerCase()||'A typed decision is not yet available.'));
  text.appendChild(element('small',null,'Snapshot decision only; the gateway always re-evaluates before dispatch.'));
  if(reason) text.appendChild(element('code','reason-code',reason));
  box.appendChild(text);
  state.lastVerdict=verdict==='ADMIT' && result.dispatch_authorized!==true ? null : verdict;
}
function resetDecision(){
  const box=$('decisionResult');box.className='decision-box awaiting';clear(box);
  box.appendChild(element('span','decision-icon','—'));
  const body=element('div');body.appendChild(element('strong',null,'Awaiting evaluation'));
  body.appendChild(element('p',null,'Evaluate the current evidence before repeating an operation.'));
  box.appendChild(body);state.lastVerdict=null;$('retry').disabled=true;
}
function guideProgress(){
  const steps=[...$('guideSteps').querySelectorAll('li')];
  const current=guideLabels.length<=state.step ? -1 : state.step;
  steps.forEach((item,i)=>{
    item.classList.toggle('complete',state.completed.has(i));
    item.classList.toggle('current',current===i);
    item.querySelector('.step-state').textContent=state.completed.has(i)?'✓':current===i?'NOW':'—';
  });
  $('nextStep').disabled=state.step>=guideLabels.length || state.busy;
  $('nextStep').textContent=state.step>=guideLabels.length?'Walkthrough complete ✓':guideLabels[state.step]+' →';
}
function finishStep(index){
  state.completed.add(index);
  while(state.completed.has(state.step) && state.step<guideLabels.length) state.step++;
  guideProgress();
}
function setBusy(value){
  state.busy=value;
  for(const b of document.querySelectorAll('button, input, select, textarea')) b.disabled=value;
  $('retry').disabled=value || state.lastVerdict!=='ADMIT';
  guideProgress();
  // Any step that can mutate a previous operation must still be evaluated by the server.
}
function invalidateDerived(message='Evidence changed. Evaluate again before taking action.'){
  resetDecision();
  clear($('recoveryPlan'));$('recoveryPlan').appendChild(element('p','empty',message));
  clear($('receipt'));$('receipt').appendChild(element('p','empty','Previous receipt is not current proof. Request a new snapshot.'));
}
function unverified(){
  state.snapshot=null;invalidateDerived('Inspection failed. No current recovery plan is verified.');
  $('evidenceValidity').textContent='NOT CHECKED';$('transportState').textContent='NOT VERIFIED';
  statusBadge('UNKNOWN');$('ghostCard').hidden=true;
  $('currentSummary').textContent='Gateway response or inspection uncertain. Inspect again; never retry automatically.';
  for(const id of ['agentLane','providerLane']){clear($(id));$(id).appendChild(element('p','empty','Timeline not verified.'))}
}
async function perform(fn){
  if(state.busy)return;
  hideNotice();setBusy(true);
  try{
    const data=await fn();
    if(data!==undefined)responseDetails(data);
    if(state.operationId)await refresh();
    await inbox();
  }catch(err){
    const message=err instanceof SyntaxError?'Invalid JSON payload; check the scenario configuration.':safeText(err.message||err);
    unverified();
    // Best-effort read only. Preserve original error and never reuse ADMIT.
    if(state.operationId)try{await refresh()}catch{unverified()}
    const denial=err.data?.detail;
    if(denial && typeof denial==='object' && denial.dispatch_authorized===false && ['BLOCK','REVIEW','NEED_OBSERVATION'].includes(denial.verdict))decisionView(denial);
    // A failed or ambiguous response always requires explicit fresh evaluation.
    notify(message);
    responseDetails(err.data||{error:message});
  }finally{setBusy(false)}
}
function newOperationId(kind){
  const suffix=typeof crypto!=='undefined' && crypto.randomUUID ? crypto.randomUUID().slice(0,8) : Math.random().toString(16).slice(2,10);
  return `demo-${kind}-${suffix}`;
}
function applyPreset(){
  const type=$('scenario').value;
  if(type==='refund'){
    $('payload').value=JSON.stringify({amount_minor:20000,currency:'EUR',payment_reference:'mock-payment-42'},null,2);
  }else{
    $('payload').value=JSON.stringify({service:'web-api',revision:7},null,2);
  }
  $('businessId').value=newOperationId(type);
  resetOperation();
}
function resetOperation(){
  state.operationId=null;state.snapshot=null;state.step=0;state.completed.clear();
  $('opId').textContent='Not prepared';$('evidenceValidity').textContent='NOT CHECKED';$('transportState').textContent='NOT STARTED';
  $('currentSummary').textContent='Prepare an effect to assign a stable identity before sending anything.';
  statusBadge('NOT STARTED');$('ghostCard').hidden=true;resetDecision();guideProgress();
  clear($('agentLane'));$('agentLane').appendChild(element('p','empty','No agent events yet.'));
  clear($('providerLane'));$('providerLane').appendChild(element('p','empty','No receiver evidence yet.'));
  clear($('recoveryPlan'));$('recoveryPlan').appendChild(element('p','empty','Prepare an operation to inspect recovery options.'));
  clear($('receipt'));$('receipt').appendChild(element('p','empty','Request a receipt after preparing an operation.'));
  $('output').textContent='No response yet.';
}
function requireOp(){if(!state.operationId)throw new Error('Prepare an operation first.');return state.operationId}
function timelineEvent(title,detail,kind){
  const card=element('article','timeline-event '+kind);
  card.appendChild(element('strong',null,title.replaceAll('_',' ')));
  card.appendChild(element('small',null,detail));return card;
}
async function refresh(){
  if(!state.operationId)return;
  const id=encodeURIComponent(state.operationId);
  const [knowledge,timeline]=await Promise.all([
    api('GET',`/v1/operations/${id}/knowledge`),api('GET',`/v1/operations/${id}/timeline`),
  ]);
  if(knowledge.operation_id!==state.operationId || timeline.operation_id!==state.operationId || !Array.isArray(timeline.attempts) || !Array.isArray(timeline.events) || !Array.isArray(timeline.observations) || !['CURRENT_LOCAL_CHECK','CONTINUITY_UNPROVEN'].includes(knowledge.evidence_validity) || !['UNKNOWN','EFFECT_CONFIRMED','CONFLICTING_EVIDENCE'].includes(knowledge.effect_knowledge))throw new Error('Inspection response invalid');
  const snapshot=JSON.stringify([knowledge,timeline.attempts,timeline.events.map(x=>[x.event_id,x.evidence_digest]),timeline.observations]);
  if(state.snapshot!==null && state.snapshot!==snapshot)invalidateDerived();
  if(knowledge.evidence_validity!=='CURRENT_LOCAL_CHECK' || knowledge.effect_knowledge!=='UNKNOWN' || timeline.attempts.some(a=>a.state==='MAY_HAVE_BEEN_SENT')){
    if(state.lastVerdict==='ADMIT')resetDecision();
  }
  state.snapshot=snapshot;
  const latest=timeline.attempts.at(-1)?.state || 'PREPARED';
  const hasTimeout=['CHANNEL_TIMEOUT','TRANSPORT_ERROR','MAY_HAVE_BEEN_SENT'].includes(latest);
  const received=latest==='RESPONSE_RECEIVED';
  $('evidenceValidity').textContent=knowledge.evidence_validity.replaceAll('_',' ');
  $('transportState').textContent=timeline.attempts.length?timeline.attempts.at(-1).state.replaceAll('_',' '):'PREPARED';
  $('ghostCard').hidden=!(hasTimeout && knowledge.effect_knowledge==='UNKNOWN');
  statusBadge(knowledge.effect_knowledge);
  $('currentSummary').textContent=knowledge.evidence_validity==='CONTINUITY_UNPROVEN'
    ? 'Historical evidence is not current proof. Stop and review the receiver history.'
    : knowledge.effect_knowledge==='CONFLICTING_EVIDENCE'
    ? 'Conflicting receiver evidence. Do not dispatch or continue until reviewed.'
    : knowledge.effect_knowledge==='EFFECT_CONFIRMED'
    ? 'An external effect is visible in the separate mock receiver. This does not prove the business goal was met.'
    : knowledge.effect_knowledge==='UNKNOWN' && hasTimeout
      ? ({CHANNEL_TIMEOUT:'The response was lost. Whether the remote effect exists remains unknown until observation.',TRANSPORT_ERROR:'The transport failed. The remote effect remains unknown.',MAY_HAVE_BEEN_SENT:'A send may still be active. Inspect the receiver before recovery.'}[latest])
      : received?'Response received. An independent effect observation is still required.':'Operation is prepared. No independent remote-effect conclusion is yet available.';
  const agent=$('agentLane'),provider=$('providerLane');clear(agent);clear(provider);
  for(const row of timeline.events){
    if(row.event_type==='PROVIDER_OBSERVATION'){
      const witness=timeline.observations.find(x=>x.observation_id===row.observation_id);
      provider.appendChild(timelineEvent('PROVIDER OBSERVATION',
        witness ? `${witness.outcome} · observed count ${witness.observed_count}` : 'Recorded remote read', 'witness'));
    }else{
      agent.appendChild(timelineEvent(row.event_type,row.occurred_at,'agent'));
    }
  }
  if(!agent.childNodes.length)agent.appendChild(element('p','empty','No agent events yet.'));
  if(!provider.childNodes.length)provider.appendChild(element('p','empty','No independent observation. A request acknowledgement does not prove a remote effect.'));
}
async function prepare(){
  const payload=JSON.parse($('payload').value);
  function validate(v,depth=0){if(depth>32)throw new Error('JSON nesting exceeds 32');if(typeof v==='number'&&!Number.isSafeInteger(v))throw new Error('Use safe integers, not decimal or out-of-range numbers.');if(v&&typeof v==='object')Object.values(v).forEach(x=>validate(x,depth+1));}
  validate(payload);
  // Preserve the literal payload so duplicate keys cannot disappear in JSON.parse.
  const raw=JSON.stringify({business_operation_id:$('businessId').value,provider:$('provider').value}).slice(0,-1)+',"payload":'+$('payload').value+'}';
  const result=await api('POST','/v1/operations/prepare',raw,true);
  state.operationId=result.operation_id;$('opId').textContent=result.operation_id;$('resumeId').value=result.operation_id;
  resetDecision();finishStep(0);return result;
}
async function resume(){
  const id=$('resumeId').value.trim();
  if(!id)throw new Error('Paste a saved operation ID first.');
  const timeline=await api('GET',`/v1/operations/${encodeURIComponent(id)}/timeline`);
  resetOperation();state.operationId=id;$('opId').textContent=id;
  finishStep(0);
  if(timeline.attempts.length)finishStep(1);
  // Never send as part of resume; preview and observation are explicit actions.
  return timeline;
}
async function dispatch(){
  invalidateDerived();
  const result=await api('POST','/v1/actions/dispatch',{
    operation_id:requireOp(),key_mode:'INITIAL',simulate_timeout_after_commit:true,
  });
  resetDecision();finishStep(1);return result;
}
async function preview(){
  if(state.snapshot===null)await refresh();
  const result=await api('POST','/v1/actions/evaluate',{
    operation_id:requireOp(),key_mode:'SAME_KEY',
  });
  if(result.operation_id!==state.operationId || !['ADMIT','BLOCK','REVIEW','NEED_OBSERVATION'].includes(result.verdict) || typeof result.dispatch_authorized!=='boolean' || result.dispatch_authorized!==(result.verdict==='ADMIT'))throw new Error('Invalid admission response');
  decisionView(result);finishStep(2);return result;
}
async function observe(){
  const result=await api('POST',`/v1/operations/${encodeURIComponent(requireOp())}/observe`);
  resetDecision();finishStep(3);return result;
}
async function retry(){
  // Explicit manual request; the server re-evaluates under its current rules.
  invalidateDerived();
  const result=await api('POST','/v1/actions/dispatch',{
    operation_id:requireOp(),key_mode:'SAME_KEY',
  });
  resetDecision();return result;
}
async function proposal(){
  if(state.snapshot===null)await refresh();
  const result=await api('GET',`/v1/operations/${encodeURIComponent(requireOp())}/recovery-plan`);
  const list=$('recoveryPlan');clear(list);
  list.appendChild(element('p','subnote','Plan snapshot · '+new Date().toISOString()+' · not dispatch authority'));
  result.proposal.forEach((name,i)=>{
    const item=element('div','plan-step');item.appendChild(element('span','plan-number',String(i+1).padStart(2,'0')));
    const text=element('div');text.appendChild(element('strong',null,name.replaceAll('_',' ')));
    text.appendChild(element('small',null,name==='HUMAN_HANDOFF'?'Requires an informed human decision':
      name==='ABSTAIN'?'No unverified side effects are authorized':
      name==='OBSERVE'?'Read remote evidence without performing a mutation':'Proposal only; no automatic execution'));
    item.appendChild(text);list.appendChild(item);
  });return result;
}
async function certificate(){
  if(state.snapshot===null)await refresh();
  const id=requireOp();
  const c=await api('POST','/v1/cases/open',{title:'Kiro Aftermath local effect evidence',operation_ids:[id]});
  const signed=await api('GET',`/v1/cases/${encodeURIComponent(c.case_id)}/certificate`);
  const receipt=$('receipt');clear(receipt);
  const knowledge=signed.payload.knowledge[id];
  const rows=[
    ['Mock provider effect',knowledge.effect_knowledge==='EFFECT_CONFIRMED'?'Observed':'Not proved'],
    ['Multiplicity',knowledge.multiplicity],
    ['Business obligations','NOT CERTIFIED'],
    ['Vendor signature','NOT PRESENT'],
    ['Local digest · historical snapshot '+signed.payload.issued_at+' · '+knowledge.evidence_validity,signed.digest.slice(0,27)+'…'],
  ];
  rows.forEach(([name,value])=>{
    const row=element('div','receipt-row');row.appendChild(element('span',null,name));row.appendChild(element('strong',null,value));receipt.appendChild(row);
  });return signed;
}
async function contrast(){
  const result=await api('POST','/v1/demo/contrast');
  const grid=$('contrastGrid');clear(grid);
  for(const row of result.comparisons){
    const card=element('article','contrast-card '+row.id);
    card.appendChild(element('h3',null,row.title));
    const number=element('div','effect-number',String(row.remote_effects));
    card.appendChild(number);card.appendChild(element('p','effect-label','REMOTE EFFECT'+(row.remote_effects===1?'':'S')));
    card.appendChild(element('p','contrast-decision',row.decision.replaceAll('_',' ')));
    card.appendChild(element('small',null,row.risk.replaceAll('_',' ')));
    grid.appendChild(card);
  }
  finishStep(4);return result;
}
async function impact(){
  const nodes=['deploy','configuration','notification','docs','release_note'];
  const edges=[
    {source:'deploy',target:'configuration',certainty:'PROVEN'},
    {source:'configuration',target:'notification',certainty:'POSSIBLE'},
    {source:'docs',target:'release_note',certainty:'PROVEN'},
  ];
  const result=await api('POST','/v1/impact/explain',{nodes,seeds:['deploy'],edges});
  const view=$('impactGraph');clear(view);
  const path=element('div','graph-flow');
  for(const node of nodes){
    const className=safeText(result.classification[node]||'UNRESOLVED');
    const box=element('div','graph-node '+className.toLowerCase());
    box.appendChild(element('strong',null,node.replaceAll('_',' ')));
    box.appendChild(element('small',null,className.replaceAll('_',' ')));
    path.appendChild(box);
  }
  view.appendChild(path);view.appendChild(element('p','graph-warning',
    'Synthetic graph only. No positive non-interference certificates were supplied; absence of an edge is not proof of independence.'));
  return result;
}
async function inbox(){
  const [data,health]=await Promise.all([api('GET','/v1/operations'),api('GET','/healthz')]);
  $('healthStatus').textContent=health.status==='ok'?'Gateway ready · database pair matches; inspect operation evidence separately':'Review required · dispatch may be restricted';
  const list=$('inboxList');clear(list);
  for(const op of data.operations){
    const item=element('option',null,`${op.business_operation_id} — ${op.transport_state} / ${op.effect_knowledge} / ${op.evidence_validity}`);
    item.value=op.operation_id;list.appendChild(item);
  }
  if(!data.operations.length){const item=element('option',null,'No saved operations');item.value='';list.appendChild(item)}
  if(state.operationId)list.value=state.operationId;
  // The inbox is also an inspection. Never ignore a newer contradictory
  // summary merely because the detailed refresh just completed.
  const active=data.operations.find(op=>op.operation_id===state.operationId);
  if(active && state.snapshot!==null){
    const [known,attempts]=JSON.parse(state.snapshot);
    const transport=attempts.at(-1)?.state || 'PREPARED';
    if(active.effect_knowledge!==known.effect_knowledge || active.evidence_validity!==known.evidence_validity || active.multiplicity!==known.multiplicity || active.transport_state!==transport){
      unverified();
      notify('Operation changed during inspection. Refresh and evaluate again.');
    }
  }
}
$('refreshInbox').addEventListener('click',()=>perform(inbox));
$('inspectInbox').addEventListener('click',()=>perform(async()=>{if(!$('inboxList').value)throw new Error('No operation selected.');$('resumeId').value=$('inboxList').value;return resume()}));
$('recoverBarrier').addEventListener('click',()=>perform(async()=>{
  const result=await api('POST',`/v1/operations/${encodeURIComponent(requireOp())}/mark-uncertain`);resetDecision();return result;
}));
$('exportHandoff').addEventListener('click',()=>perform(async()=>{
  const result=await api('POST','/v1/handoffs',{operation_id:requireOp()});
  const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
  const a=element('a');a.href=url;a.download='aftermath-handoff.json';a.click();URL.revokeObjectURL(url);return result;
}));
const guideActions=[prepare,dispatch,preview,observe,contrast];
$('nextStep').addEventListener('click',()=>perform(async()=>{
  if(state.step<guideActions.length)return guideActions[state.step]();
}));
$('resume').addEventListener('click',()=>perform(resume));
$('preview').addEventListener('click',()=>perform(preview));
$('retry').addEventListener('click',()=>perform(retry));
$('observe').addEventListener('click',()=>perform(observe));
$('propose').addEventListener('click',()=>perform(proposal));
$('certificate').addEventListener('click',()=>perform(certificate));
$('contrast').addEventListener('click',()=>perform(contrast));
$('impact').addEventListener('click',()=>perform(impact));
$('scenario').addEventListener('change',applyPreset);
$('resetScenario').addEventListener('click',()=>{applyPreset();hideNotice()});
$('provider').addEventListener('change',()=>{applyPreset()});
$('token').addEventListener('input',()=>{if(state.operationId)unverified()});
applyPreset();
inbox().catch(()=>{$('healthStatus').textContent='Connect to the local gateway and refresh.'});
