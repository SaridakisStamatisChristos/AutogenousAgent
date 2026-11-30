"""Explicit operator surface for Campaign N (stopped-owner semantics)."""
from contextlib import closing
import json
import sys
from .habitat import exclusive_habitat
from .store import Store
from . import synthesis_store as journal, synthesis_search as search
from . import synthesis_artifacts as artifacts


def dispatch(args):
    try:
        if not (args.home/"state.sqlite3").is_file():raise ValueError("initialize the habitat with run first")
        with exclusive_habitat(args.home),closing(Store(args.home/"state.sqlite3")) as store:
            ok,why=store.audit()
            if not ok:raise ValueError(why)
            action=args.action
            if action in ("records","archive"):
                result=journal.page(store,after=args.after,limit=args.limit,domain=args.domain,archive=action=="archive")
            elif action=="show":result=journal.get(store,args.node)
            elif action=="replay":
                record=journal.get(store,args.node);result={"node":args.node,"replayed":search.replay(record["project"]),
                                                           "state":record["project"]["state"]}
            elif action=="export":
                result=artifacts.export(store,args.home/"artifacts",args.node,args.python_image,args.cpp_image)
            elif action=="artifact":
                result=artifacts.artifact(store,args.home/"artifacts",args.address)
            elif action=="replay-artifact":
                result=artifacts.replay_artifact(store,args.home/"artifacts",args.address,args.seed)
            else:raise ValueError("unknown synthesis action")
            ok,why=store.audit()
            if not ok:raise ValueError(why)
            print(json.dumps(result,indent=2,allow_nan=False))
            if action=="export" and not result["exported"]:return 2
            if action=="replay-artifact" and result["state"]!="verified":return 2
            if action=="replay" and not result["replayed"]:return 2
            return 0
    except (ValueError,TypeError,KeyError,ArithmeticError,RuntimeError,OSError) as exc:
        print("Synthesis operation failed: "+str(exc),file=sys.stderr)
        return 2
