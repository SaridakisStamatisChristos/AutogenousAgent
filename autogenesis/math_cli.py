"""Offline math commands; standalone checking needs no habitat or provider."""
from contextlib import closing
import json
import sys
from . import math_statements as m,math_search as search,math_store as journal


def dispatch(args):
    try:
        if args.action=="check":
            if args.source is None:raise ValueError("certificate file required")
            with args.source.open("r",encoding="utf-8") as f:raw=f.read(journal.MAX_RECORD+1)
            data=m.strict_load(raw)
            if not journal.verify_bundle(data):raise ValueError("certificate rejected")
            out={"state":data["claim"],"statement_id":m.identity(data["statement"]),"checker":data["checker"],
                 "certificate_sha256":data["certificate_sha256"]}
        elif args.action=="investigate":
            if args.rank is None:raise ValueError("conjecture rank required")
            out=search.research(m.generated(args.rank),policy=args.proof_policy)
            if not search.verify_record(out):raise RuntimeError("independent result verification failed")
        else:
            from .habitat import exclusive_habitat
            from .store import Store
            if not (args.home/"state.sqlite3").is_file():raise ValueError("initialize habitat first")
            with exclusive_habitat(args.home),closing(Store(args.home/"state.sqlite3")) as store:
                ok,reason=store.audit()
                if not ok:raise ValueError(reason)
                if args.action=="records":out=journal.page(store,after=args.after,limit=args.limit,state=args.state)
                elif args.action=="show":out=journal.get(store,args.node)
                elif args.action=="certificate":out=journal.bundle(store,args.node)
                else:raise ValueError("unknown math command")
        print(json.dumps(out,indent=2,allow_nan=False))
        return 0
    except (ValueError,TypeError,KeyError,RuntimeError,ArithmeticError,OSError) as exc:
        print("Mathematics operation failed: "+str(exc),file=sys.stderr)
        return 2
