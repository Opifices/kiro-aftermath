import {createElement as h,useState,useRef} from 'react';
import {PageHeader,Card,CardTitle} from '@kirocrew/app-sdk/ui';
import {inspect} from './inspect.mjs';
import {createReviewController} from './review.mjs';
export default function EvidenceDesk(){
 const [text,setText]=useState(''),[result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const controller=useRef(null);
 if(!controller.current)controller.current=createReviewController(inspect,({result,error,busy})=>{setResult(result);setError(error);setBusy(busy)});
 const button=(label,fn,disabled=false)=>h('button',{className:'px-3 py-2 rounded border',onClick:fn,disabled},label);
 async function review(){await controller.current.review(text)}
 return h('div',{className:'flex flex-col min-h-0'},h(PageHeader,{title:'Aftermath Evidence Desk',subtitle:'Read-only review of historical agent recovery handoffs'}),
 h('div',{className:'px-6 pb-8 overflow-y-auto flex-1 min-h-0 space-y-4'},
 h(Card,null,h(CardTitle,null,'Import a local handoff'),h('p',{className:'text-sm text-muted'},'Paste the JSON exported by Ghost Operations Lab. It stays in this page. No network request or operation dispatch is performed.'),h('textarea',{className:'w-full border rounded p-3 font-mono text-sm my-3',rows:9,value:text,maxLength:100000,placeholder:'Paste Aftermath v1.0 handoff JSON',onChange:e=>{controller.current.invalidate();setText(e.target.value)}}),button('Inspect digest and expiry',review,busy||!text.trim()),error?h('p',{role:'alert',className:'text-red-500'},error):null),
 result?h(Card,null,h(CardTitle,null,'Evidence assessment'),h('dl',{className:'grid gap-3'},...Object.entries({'Digest consistency':result.validDigest?'MATCH':'MISMATCH','Expiry':result.expired?'EXPIRED':'NOT EXPIRED','Snapshot knowledge':result.state,'Historical knowledge':result.historical,'Validity at issuance':result.validity,'HMAC authentication':result.authentication,'Mutation authority':result.authority}).map(([k,v])=>h('div',{key:k},h('dt',{className:'text-sm text-muted'},k),h('dd',{className:'font-semibold'},v)))),h('p',{className:'text-sm mt-4'},'A digest match does not establish provenance or freshness. Verify the document at the local source; observe the receiver again before making a decision.'),h('label',{className:'block mt-4'},'Review prompt for your Crew recovery reviewer',h('textarea',{className:'w-full border rounded p-3 font-mono text-sm',rows:6,readOnly:true,value:result.reviewPrompt})),h('p',{className:'text-sm text-muted'},'Copy the prompt into aftermath-recovery-reviewer. No automatic chat or tool invocation.')):null));
}
