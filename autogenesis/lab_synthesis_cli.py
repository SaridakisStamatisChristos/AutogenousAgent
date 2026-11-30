"""Explicit local operator control. No approval or activation from model text."""
import json
import sys
from contextlib import closing
from .habitat import exclusive_habitat
from .store import Store
from . import lab_synthesis as k,composition as c


def dispatch(args):
    try:
        if args.action=='schema':
            print(json.dumps(c.proposal(),indent=2));return 0
        if not (args.home/'state.sqlite3').is_file():raise ValueError('initialize habitat first')
        with exclusive_habitat(args.home),closing(Store(args.home/'state.sqlite3')) as store:
            ok,reason=store.audit()
            if not ok:raise RuntimeError(reason)
            k.reconcile(store,store.latest_tick()+1)
            if args.action=='list':result=k.catalog(store,args.after,args.limit)
            elif args.action=='submit':
                from .cognition import strict_json
                result={'digest':k.submit(store,strict_json(args.json))}
            elif args.action=='show':result=k.view(store,k.lookup(store,args.id))
            elif args.action=='export':
                item=k.lookup(store,args.id)
                result={'sha256':item['digest'],'proposal':item['proposal']}
            elif args.action=='review':result=k.review(store,args.id)
            elif args.action=='approve':result=k.approve(store,args.id,args.runs)
            elif args.action=='replay':result=k.replay(store,args.goal)
            elif args.action in ('activate','revoke','disable','retire'):result=k.operator_action(store,args.id,args.action)
            else:raise ValueError('unknown operation')
            print(json.dumps(result,indent=2,allow_nan=False))
            return 0
    except (ValueError,TypeError,KeyError,RuntimeError,OSError) as exc:
        print('Controlled laboratory operation failed: '+str(exc),file=sys.stderr)
        return 2
