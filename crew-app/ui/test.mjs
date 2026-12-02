import test from 'node:test';import assert from 'node:assert/strict';import {webcrypto} from 'node:crypto';import {inspect,canonical} from './src/inspect.mjs';
const payload={handoff_id:'h',operation_id:'o',scope:'HISTORICAL_LOCAL_SIMULATOR_SNAPSHOT',authority_transferred:false,permitted_by_handoff:['READ_ONLY_INSPECTION'],issued_at:'2026-12-01T10:00:00Z',expires_at:'2026-12-01T10:10:00Z',knowledge:{effect_knowledge:'UNKNOWN',historical_knowledge:'EFFECT_CONFIRMED',evidence_validity:'CONTINUITY_UNPROVEN'}};
const hex=async p=>'sha256:'+Buffer.from(await webcrypto.subtle.digest('SHA-256',new TextEncoder().encode(canonical(p)))).toString('hex');
const make=async()=>({payload,canonical_subset:'ASCII_KEYS_SAFE_INTS_v1',authenticator_type:'HMAC_SHA256_DEMO_ONLY',is_provider_signature:false,digest:await hex(payload),authenticator:'not-verified'});
test('valid digest is not authority',async()=>{const r=await inspect(JSON.stringify(await make()),Date.parse('2026-12-01T10:05:00Z'),webcrypto);assert.equal(r.validDigest,true);assert.equal(r.authentication,'NOT_VERIFIED');assert.equal(r.authority,'NONE');assert.equal(r.expired,false)});
test('tampered payload fails digest check',async()=>{const d=await make();d.payload={...payload,operation_id:'changed'};assert.equal((await inspect(JSON.stringify(d),Date.parse('2026-12-01T10:05:00Z'),webcrypto)).validDigest,false)});
test('expired handoff cannot be used for review prompt',async()=>{const r=await inspect(JSON.stringify(await make()),Date.parse('2026-12-01T11:00:00Z'),webcrypto);assert.equal(r.expired,true);assert.match(r.reviewPrompt,/Do not rely/)});
test('unsafe canonical domain rejected',()=>{assert.throws(()=>canonical({x:9007199254740992}));assert.throws(()=>canonical({'é':1}));assert.equal(canonical({'10':1,'2':2,a:'é'}),'{"10":1,"2":2,"a":"é"}')});
import {createReviewController} from './src/review.mjs';
for(const fails of [false,true])test(`stale ${fails?'error':'result'} cannot publish after edit and new review`,async()=>{
 let resolveA,rejectA,resolveB;
 const snapshots=[];
 const c=createReviewController(t=>new Promise((resolve,reject)=>{if(t==='A'){resolveA=resolve;rejectA=reject}else resolveB=resolve}),s=>snapshots.push(s));
 const a=c.review('A');c.invalidate();const b=c.review('B');
 if(fails)rejectA(new Error('old error'));else resolveA('old result');await a;
 assert.deepEqual(snapshots.at(-1),{result:null,error:'',busy:true});
 resolveB('new result');await b;assert.deepEqual(snapshots.at(-1),{result:'new result',error:'',busy:false});
});
for(const variant of ['duplicate','float','exponent','escaped_duplicate','surrogate','unsafe_integer'])test(`strict import rejects ${variant}`,async()=>{
 const doc=await make();let raw=JSON.stringify(doc);
 if(variant==='duplicate')raw=raw.replace('"operation_id":"o"','"operation_id":"previous","operation_id":"o"');
 if(variant==='escaped_duplicate')raw=raw.replace('"operation_id":"o"','"operation_id":"previous","operation_\\u0069d":"o"');
 if(variant==='float'||variant==='exponent'||variant==='unsafe_integer')raw=raw.replace('"operation_id":"o"','"operation_id":"o","extra":'+({float:'1.0',exponent:'1e0',unsafe_integer:'9007199254740993'})[variant]);
 if(variant==='surrogate')raw=raw.replace('"operation_id":"o"','"operation_id":"\\ud800"');
 await assert.rejects(inspect(raw,Date.parse('2026-12-01T10:05:00Z'),webcrypto));
});
test('strict import preserves Unicode and whitespace',async()=>{const p={...payload,operation_id:'á🌍'};const d={...await make(),payload:p,digest:await hex(p)};const r=await inspect(JSON.stringify(d,null,2),Date.parse('2026-12-01T10:05:00Z'),webcrypto);assert.equal(r.validDigest,true);assert.equal(r.operationId,'á🌍')});
