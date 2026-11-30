"""Stopped-owner, audited operator surface for Campaign I."""
import json
import sys
from contextlib import closing
from .habitat import exclusive_habitat
from .store import Store
from .cognition import strict_json
from .director_types import exact_keys
from . import director as d,director_graph as g,director_corpus as corpus

KINDS={'hypotheses':'hypothesis','assessments':'assessment','opportunities':'opportunity',
       'sources':'source','packets':'packet'}


def dispatch(args):
    try:
        action=args.action
        payload=strict_json(args.json) if args.json is not None else None
        if not (args.home/'state.sqlite3').is_file(): raise ValueError('initialize the habitat with run first')
        with exclusive_habitat(args.home),closing(Store(args.home/'state.sqlite3')) as store:
            ok,reason=store.audit()
            if not ok:raise RuntimeError(reason)
            if action=='plan':
                from .cognition import decode_project_plan
                from .registry import EXPANSION_FAMILIES,REGISTRY
                plan=decode_project_plan(args.json,allowed=EXPANSION_FAMILIES)
                result={'plan':plan,'abstract_cost_units':2*sum(REGISTRY[s['family']].cost for s in plan['steps']),
                        'admission_authorized':False}
            elif action=='propose':
                result={'id':d.propose(store,payload)}
            elif action=='assess':
                if args.goal is None:raise ValueError('--goal required')
                with store.atomic():d.observe(store,args.goal)
                result=g.graph(store,args.goal,limit=args.limit)
            elif action=='ingest':
                if args.file is None:raise ValueError('--file required')
                result={'id':d.ingest(store,corpus.load_local(args.file,payload))}
            elif action=='packet':
                exact_keys(payload,'claim citations hypotheses')
                if type(payload['citations']) is not list or not 1<=len(payload['citations'])<=d.MAX_PACKET_CITATIONS:
                    raise ValueError('bounded citation list required')
                if type(payload['hypotheses']) is not list or len(payload['hypotheses'])>d.MAX_PACKET_HYPOTHESES:
                    raise ValueError('bounded hypothesis list required')
                citations=[]
                for c in payload['citations']:
                    exact_keys(c,'source_id first last')
                    citations.append(corpus.cite(d.get(store,'source',c['source_id']),c['first'],c['last']))
                result={'id':d.packet(store,payload['claim'],citations,payload['hypotheses'])}
            elif action=='frontier':
                from .frontier import inspect_evidence
                result=inspect_evidence(store,after=args.after,limit=args.limit)
            elif action=='projects':
                result=g.projects(store,after=args.after,limit=args.limit)
            elif action=='retrieve':
                result=g.retrieve(store,args.concept,after=args.after,limit=args.limit)
            elif action=='graph':
                result=g.graph(store,args.goal,limit=args.limit)
            elif action=='packet-graph':
                result=g.packet_graph(store,args.id)
            elif args.id:
                result=d.get(store,KINDS[action],args.id)
            else:
                result=d.scan(store,KINDS[action],after=args.after,limit=args.limit)
                if action=='sources':
                    result=[{**r,'data':{k:v for k,v in r['data'].items() if k!='text'}} for r in result]
            ok,reason=store.audit()
            if not ok:raise RuntimeError(reason)
            print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))
            return 0
    except (ValueError,TypeError,KeyError,RuntimeError,OSError) as exc:
        print(f'Director operation failed: {exc}',file=sys.stderr)
        return 2
