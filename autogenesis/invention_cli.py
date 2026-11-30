"""Stopped-owner, audited invention catalog, replay, export and reuse commands."""
from contextlib import closing
import json
import sys
from .store import Store
from .habitat import exclusive_habitat
from . import invention_artifacts as artifacts,invention_spaces as spaces


def dispatch(args):
    try:
        if args.action=='replay':
            from .cognition import strict_json
            p=strict_json(args.json);obs=spaces.discover(p)
            print(json.dumps({'observation':obs,'independently_checked':spaces.verify(p,obs)},indent=2))
            return 0
        if not (args.home/'state.sqlite3').is_file():raise ValueError('initialize habitat first')
        with exclusive_habitat(args.home),closing(Store(args.home/'state.sqlite3')) as store:
            ok,reason=store.audit()
            if not ok:raise RuntimeError(reason)
            if args.action=='catalog':result=artifacts.catalog(store,after=args.after,limit=args.limit,domain=args.domain)
            elif args.action=='show':result=artifacts.project(store,args.goal)
            elif args.action=='export':result={'path':str(artifacts.export(store,args.home/'artifacts',args.goal))}
            elif args.action=='reuse':result=artifacts.reuse(store,args.home/'artifacts',args.id,args.domain,image_id=args.image_id)
            elif args.action=='replay-artifact':
                from .coding import DockerSandbox
                sandbox=DockerSandbox(image=args.image_id,workspace_root=args.home/'sandbox_workspaces') if args.image_id else None
                result=artifacts.replay_artifact(store,args.home/'artifacts',args.id,args.domain,sandbox=sandbox,image_id=args.image_id,seed=args.seed)
                if not result['replayed']:return 1
            else:raise ValueError('unknown invention command')
            print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))
            return 0
    except (ValueError,TypeError,KeyError,RuntimeError,OSError) as exc:
        print('Generalized invention operation failed: '+str(exc),file=sys.stderr)
        return 2
