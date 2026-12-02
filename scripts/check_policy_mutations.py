"""Targeted mutation checks for the pure policy, not a whole-product mutation score."""
from itertools import product
import sys, types
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from kiro_aftermath import decision


def verify(module):
    n=0
    for provider,state,valid,attempts,prior,claim,mode in product(
            ['MOCK_IDEMPOTENT','MOCK_UNSAFE'], ['UNKNOWN','EFFECT_CONFIRMED','CONFLICTING_EVIDENCE'],
            ['CURRENT_LOCAL_CHECK','CONTINUITY_UNPROVEN'], [(),('MAY_HAVE_BEEN_SENT',),('CHANNEL_TIMEOUT',),('RESPONSE_RECEIVED',),('TRANSPORT_ERROR',)],
            [False,True],[False,True],['INITIAL','SAME_KEY','FRESH_KEY']):
        context=module.DecisionContext('test',provider,dict(effect_knowledge=state,evidence_validity=valid),attempts,prior,claim)
        expected=(valid=='CURRENT_LOCAL_CHECK' and state=='UNKNOWN' and 'MAY_HAVE_BEEN_SENT' not in attempts and
                  ((mode=='INITIAL' and not attempts and not prior) or (mode=='SAME_KEY' and bool(attempts) and claim and provider=='MOCK_IDEMPOTENT')))
        assert context.evaluate(mode)['dispatch_authorized'] is expected
        n+=1
    for states in product((False,True),repeat=3):
        inspections=tuple(dict(effect_knowledge='UNKNOWN',multiplicity='UNDETERMINED',evidence_validity='CURRENT_LOCAL_CHECK' if v else 'CONTINUITY_UNPROVEN') for v in states)
        r=module.reduce_inspections(inspections)
        assert (r['evidence_validity']=='CURRENT_LOCAL_CHECK') is all(states)
    for first,last in product(['UNKNOWN','EFFECT_CONFIRMED','CONFLICTING_EVIDENCE'],repeat=2):
        inspections=tuple(dict(effect_knowledge=v,multiplicity='UNDETERMINED',evidence_validity='CURRENT_LOCAL_CHECK') for v in (first,last))
        r=module.reduce_inspections(inspections)
        assert (r['evidence_validity']=='CURRENT_LOCAL_CHECK') is (first==last)
    try: module.reduce_inspections(())
    except ValueError: pass
    else: raise AssertionError('Empty inspection cannot be valid')
    assert n==720


def main():
    verify(decision)
    text=Path(decision.__file__).read_text()
    mutants={
        'ignore_first_inspection':('for k in inspections)','for k in inspections[1:])'),
        'ignore_active_barrier':("elif 'MAY_HAVE_BEEN_SENT' in self.attempts:","elif False:"),
        'ignore_claim':('elif not self.claim_matches:','elif False:'),
        'ignore_prior_dispatch':('elif self.prior_dispatch:','elif False:'),
        'admit_unsafe_retry':('dedup_proven=capabilities[\'receiver_idempotency\']','dedup_proven=True'),
        'permit_fresh_key':("same_key=key_mode == 'SAME_KEY'",'same_key=True'),
        'ignore_validity':("if k['evidence_validity'] != CURRENT:", 'if False:'),
        'ignore_effect_confirmation':("elif k['effect_knowledge'] == 'EFFECT_CONFIRMED':", 'elif False:'),
    }
    # For the unsafe mutant both receiver guarantees must be wrongly upgraded.
    for label,(old,new) in mutants.items():
        assert old in text,label
        mutated=text.replace(old,new,1)
        if label=='ignore_first_inspection': mutated=mutated.replace('first = inspections[0]', 'first = inspections[-1]')
        if label=='admit_unsafe_retry': mutated=mutated.replace("window_proven=capabilities['receiver_idempotency']",'window_proven=True')
        name='kiro_aftermath._policy_mutant'; mod=types.ModuleType(name);sys.modules[name]=mod
        try:
            exec(compile(mutated, '<'+label+'>','exec'),mod.__dict__)
            try: verify(mod)
            except AssertionError: print('KILLED',label)
            else: raise AssertionError('Surviving targeted mutant: '+label)
        finally: sys.modules.pop(name,None)
    print(f'PASS: {len(mutants)} targeted policy mutants detected; 720 admission combinations plus reduction checks')

if __name__=='__main__': main()
