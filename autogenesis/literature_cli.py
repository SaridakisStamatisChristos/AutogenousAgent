"""Stopped-owner, explicit operator CLI for R; all input is inert."""
import json
import sys
from contextlib import closing
from .store import Store
from .habitat import exclusive_habitat
from . import literature as l,literature_corpus as c

def dispatch(args):
    try:
        with exclusive_habitat(args.home),closing(Store(args.home/"state.sqlite3")) as store:
            ok,reason=store.audit()
            if not ok:raise RuntimeError(reason)
            action=args.action
            if action=="ingest":result=l.ingest(store,c.load(args.source))
            elif action=="import-i":result=l.import_source(store,args.id)
            elif action=="cite":
                state=l.history(store);doc=state["sources"][c.hexid(args.id)]["document"]
                result=c.citation(doc,args.first,args.last)
            elif action=="annotate":result=l.annotate(store,c.load(args.source))
            elif action=="search":result=l.search(store,args.query,args.policy,args.limit)
            elif action=="propose":result=l.propose(store,args.seq)
            elif action=="assess":result=l.assess(store,args.seq,c.load(args.source))
            elif action=="list":result=l.catalog(store,args.kind,args.after,args.limit)
            elif action=="lookup":
                from .literature_network import lookup
                result=lookup(store,args.topic,enabled=args.allow_network)
            else:raise ValueError("unknown literature command")
            print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))
            return 0
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,OSError,UnicodeError,RecursionError) as exc:
        print("Literature operation failed: "+str(exc),file=sys.stderr)
        return 2
