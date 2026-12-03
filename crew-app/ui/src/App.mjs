import {createElement as h,useState,useRef} from 'react';
import {PageHeader,Card,CardTitle} from '@kirocrew/app-sdk/ui';
import {useAppApi,useChatLauncher} from '@kirocrew/app-sdk';
import {inspect} from './inspect.mjs';
import {createReviewController} from './review.mjs';
import {apiBase,operationPath,planPrompt,nativeDraft,handoffDraft,createReadController} from './native.mjs';
const idle={data:null,error:'',busy:false};
const button=(label,fn,disabled=false)=>h('button',{type:'button',className:'px-3 py-2 rounded border font-medium',onClick:fn,disabled},label);
const note=t=>h('p',{className:'text-sm text-muted'},t);
const error=t=>t?h('p',{role:'alert',className:'text-sm border rounded p-2'},t):null;
const fields=values=>h('dl',{className:'grid gap-3'},...Object.entries(values).map(([k,v])=>h('div',{key:k},h('dt',{className:'text-sm text-muted'},k),h('dd',{className:'font-semibold break-all'},v))));
export default function EvidenceDesk(){
 const api=useAppApi(), {openChat}=useChatLauncher();
 const [tab,setTab]=useState('operations'),[list,setList]=useState(idle),[detail,setDetail]=useState(idle),[op,setOp]=useState(''),[launchError,setLaunchError]=useState(''),[query,setQuery]=useState('');
 const [text,setText]=useState(''),[result,setResult]=useState(null),[importError,setImportError]=useState(''),[busy,setBusy]=useState(false);
 const l=useRef(null),d=useRef(null),c=useRef(null),fileGen=useRef(0);
 if(!l.current)l.current=createReadController(setList);
 if(!d.current)d.current=createReadController(setDetail);
 if(!c.current)c.current=createReviewController(inspect,({result,error,busy})=>{setResult(result);setImportError(error);setBusy(busy)});
 function launch(options){setLaunchError('');try{Promise.resolve(openChat(options())).catch(()=>setLaunchError('Crew could not open the draft. No message was sent by Aftermath.'))}catch(e){setLaunchError(e.message)}}
 const read=path=>api.get(path,{redirect:'error'});
 function refresh(){setOp('');d.current.invalidate();l.current.read(()=>read(apiBase+'/operations'));}
 function select(id){setOp(id);setLaunchError('');d.current.read(async()=>{const p=await read(operationPath(id,'plan'));planPrompt(p);let history=null,historyError='';try{history=await read(operationPath(id,'timeline'))}catch{historyError='Historical timeline unavailable; plan is a separate read.'}return {p,history,historyError}})}
 const active=detail.data?.p;
 const matches=list.data?.operations.filter(r=>`${r.operation_id} ${r.business_operation_id}`.toLowerCase().includes(query.trim().toLowerCase()))||[];
 return h('div',{className:'flex flex-col min-h-0'},h(PageHeader,{title:'Aftermath Evidence Desk',subtitle:'Kiro-native incident review · local simulated receiver'}),
 h('div',{className:'px-6 pb-8 overflow-y-auto flex-1 min-h-0 space-y-4'},
 h('nav',{className:'flex gap-2 flex-wrap','aria-label':'Evidence sources'},button('Local operations',()=>{setTab('operations');setLaunchError('')},tab==='operations'),button('Import handoff',()=>{setTab('handoff');setLaunchError('')},tab==='handoff')),
 error(launchError),
 tab==='operations'?h(Card,null,h(CardTitle,null,'Local incident inbox'),note('Read the same incident that Kiro IDE investigated. Start the local Aftermath gateway, then refresh. This desk never creates, observes or dispatches an effect.'),button(list.busy?'Loading…':'Refresh operations',refresh,list.busy),error(list.error),
 !list.data&&!list.busy&&!list.error?note('Start here: refresh the inbox, then select the operation ID reported in Kiro.'):null,
 list.data?h('div',{className:'space-y-2 mt-3'},list.data.operations.length===0?note('No operations yet. Run the Aftermath Power workflow in Kiro IDE first.'):h('div',{className:'space-y-2'},h('label',{className:'block text-sm'},'Find by operation or business ID',h('input',{type:'search',className:'block w-full border rounded p-2 mt-1',value:query,onChange:e=>setQuery(e.target.value)})),h('p',{role:'status',className:'text-sm text-muted'},`${matches.length} of ${list.data.operations.length} operations`),...matches.map((r,i)=>h('div',{key:r.operation_id+'-'+i,className:'border rounded p-3 flex flex-wrap items-center justify-between gap-2'},h('div',null,h('strong',null,r.business_operation_id),h('p',{className:'font-mono text-xs break-all'},r.operation_id),note(`${r.provider} · ${r.transport_state} · ${r.effect_knowledge} · ${r.evidence_validity}`)),button(op===r.operation_id?'Refresh inspection':'Inspect',()=>select(r.operation_id)))))):null,
 detail.busy?note('Reading plan and historical timeline…'):null,error(detail.error),
 active?h('div',{className:'space-y-3 mt-4 border-t pt-4'},h(CardTitle,null,'Recovery assessment'),fields({'Operation':active.operation_id,'Knowledge at read':active.effect_knowledge,'Evidence validity':active.evidence_validity,'Same-key preview (not authorization)':active.same_key_preview.verdict+' · '+active.same_key_preview.reason_code,'Mutation authority':'NONE','Suggested actions':active.proposal.join(' / '),'Residual obligations':active.residual_obligations.join(' / ')}),note('Plan is a point-in-time read. Refresh before relying on it; the reviewer cannot execute effects.'),button('Open reviewer draft',()=>launch(()=>nativeDraft(planPrompt(active)))),h('h3',{className:'font-semibold'},'Historical timeline (separate read)'),error(detail.data.historyError),detail.data.history?h('ol',{className:'space-y-1'},...detail.data.history.events.map((e,i)=>h('li',{key:i,className:'text-sm'},`${e.event_type} · ${e.occurred_at} · digest ${e.digest_valid?'matched':'invalid'}`))):null):null)
 :h(Card,null,h(CardTitle,null,'Import historical handoff'),note('Paste JSON or select a local file. Digest is checked here, not the private HMAC; no network upload.'),h('label',{className:'block my-2'},'Choose handoff JSON',h('input',{type:'file',accept:'.json,application/json',className:'block',disabled:busy,onChange:async e=>{const f=e.target.files?.[0];if(!f)return;const gen=++fileGen.current;c.current.invalidate();setText('');if(f.size>100000){setImportError('File too large');return}try{const raw=await f.text();if(gen===fileGen.current){c.current.invalidate();setText(raw)}}catch{if(gen===fileGen.current)setImportError('File could not be read')}}})),h('label',{className:'block'},'Handoff JSON',h('textarea',{className:'w-full border rounded p-3 font-mono text-sm my-3',rows:9,value:text,maxLength:100000,onChange:e=>{fileGen.current++;c.current.invalidate();setText(e.target.value)}})),button('Inspect digest and expiry',()=>c.current.review(text),busy||!text.trim()),error(importError),
 result?h('div',{className:'space-y-3 mt-4 border-t pt-4'},fields({'Digest consistency':result.validDigest?'MATCH':'MISMATCH','Expiry at inspection':result.expired?'EXPIRED':'NOT EXPIRED','Snapshot knowledge':result.state,'Historical knowledge':result.historical,'Validity at issuance':result.validity,'HMAC authentication':result.authentication,'Mutation authority':result.authority}),note('A matching digest does not establish provenance or freshness.'),button('Open reviewer draft',()=>launch(()=>handoffDraft(result)),!result.validDigest||result.expired),h('details',null,h('summary',null,'Review text'),h('pre',{className:'whitespace-pre-wrap text-sm'},result.reviewPrompt))):null),
 note('Opening a draft does not send an LLM request. Review it in the native Crew chat and send only when you choose.')));
}
