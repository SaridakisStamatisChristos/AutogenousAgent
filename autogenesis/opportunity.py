"""Bounded deterministic opportunity allocation. Scores are heuristic, not evidence."""
from .director_types import integer, exact_keys
from .registry import REGISTRY

MODES=('exploration','exploitation','replication','negative_followup')
POLICIES=('fair_v1','adaptive_v1')


def choose(candidates,policy):
    if policy not in POLICIES or not 1<=len(candidates)<=64:
        raise ValueError('invalid policy or candidate set')
    for c in candidates:
        exact_keys(c,'family parameters fingerprint age visits failure_count novelty cost source mode')
        if c['family'] not in REGISTRY or c['mode'] not in MODES: raise ValueError('invalid opportunity')
        REGISTRY[c['family']].validate(c['parameters'])
        from .store import fingerprint
        if c['fingerprint']!=fingerprint(c['family'],c['parameters']): raise ValueError('fingerprint mismatch')
        for k in ('age','visits','failure_count','novelty','cost'):
            integer(c[k],0,10**12)
        if c['cost']!=REGISTRY[c['family']].cost or c['novelty']!=1: raise ValueError('invalid cost/novelty')
        if c['source'] is not None: integer(c['source'],1)
    def score(c):
        return 12*c['novelty']+min(20,c['age'])+min(10,c['failure_count'])*2-2*c['cost']-min(10,c['visits'])
    # Overdue families outrank all other utility; failures are not suppressed.
    overdue=[c for c in candidates if c['age']>=2*len({x['family'] for x in candidates})]
    if policy=='fair_v1' or overdue:
        chosen=min(overdue or candidates,key=lambda c:(-c['age'],c['visits'],c['family'],c['fingerprint']))
    else:
        chosen=min(candidates,key=lambda c:(-score(c),-c['age'],c['family'],c['fingerprint']))
    return {'selected':chosen['fingerprint'],'utility':score(chosen),
            'components':{k:chosen[k] for k in ('novelty','age','visits','failure_count','cost')},
            'starvation_override':bool(overdue)}
