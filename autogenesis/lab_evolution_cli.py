"""Operator-only Q promotion; model output never enters this command path."""
from contextlib import closing
import json
import sys
from . import lab_evolution as q,lab_evolution_dsl as d
from .habitat import exclusive_habitat
from .store import Store

def dispatch(args):
    try:
        if args.action=="schema":
            result=d.proposal(args.domain,scale=args.scale)
        else:
            if not (args.home/"state.sqlite3").is_file():raise ValueError("initialize habitat first")
            with exclusive_habitat(args.home),closing(Store(args.home/"state.sqlite3")) as store:
                ok,reason=store.audit()
                if not ok:raise RuntimeError(reason)
                q.recover(store)
                if args.action=="list":result=q.catalog(store,args.after,args.limit)
                elif args.action=="submit":
                    if args.source is None:plan=d.proposal(args.domain,scale=args.scale)
                    else:
                        with args.source.open("r",encoding="utf-8") as f:raw=f.read(16385)
                        if len(raw)>16384:raise ValueError("proposal file bound")
                        plan=d.load(raw)
                    result={"digest":q.submit(store,plan)}
                elif args.action=="show":result=q.lookup(store,args.id)
                elif args.action=="review":result=q.review(store,args.id)
                elif args.action=="approve":result=q.approve(store,args.id,args.runs)
                elif args.action=="replay":result=q.replay(store,args.id,args.run)
                elif args.action in ("activate","revoke","disable","retire"):
                    result={"digest":args.id,"phase":q.operator_action(store,args.id,args.action)}
                else:raise ValueError("unknown operation")
        print(json.dumps(result,indent=2,allow_nan=False));return 0
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,ArithmeticError,OSError) as exc:
        print("Laboratory evolution operation failed: "+str(exc),file=sys.stderr);return 2
