"""User interface: launch an open-ended autonomous run without specifying goals."""
from __future__ import annotations
import argparse
from contextlib import closing
import json
import sys
from pathlib import Path
from .config import Config
from . import __version__
from .registry import REGISTRY, G_FAMILIES, SCIENCE_FAMILIES, EXPANSION_FAMILIES
from .engine import Autogenesis
from .store import Store
from .inference import pacific_day
import time


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog='autogenesis',description=f'AUTOGENESIS v{__version__} — autonomous coding and evidence research labs')
    p.add_argument('--home',type=Path,default=Path('./habitat'),help='Persistent habitat directory')
    sub = p.add_subparsers(dest='command',required=True)
    run = sub.add_parser('run',help='Self-generate objectives and research them (no task prompt)',allow_abbrev=False)
    from .unified import PROFILES,FRONTIER_POLICIES
    run.add_argument('--research-profile',choices=PROFILES,help='Reviewed offline preset; never grants GPU/remote/laboratory authority')
    run.add_argument('--integrated-research',action='store_true',help='Opt in to fair integrated M–S research coordination')
    run.add_argument('--frontier-policy',choices=FRONTIER_POLICIES,default='hybrid_v1')
    group = run.add_mutually_exclusive_group()
    group.add_argument('--cycles',type=int,default=12,help='Finite run length (default 12)')
    group.add_argument('--forever',action='store_true',help='Continue until halted or resource budget reached')
    run.add_argument('--program-synthesis',action='store_true',help='Opt in to typed program synthesis within the open-ended frontier')
    run.add_argument('--synthesis-policy',choices=('enumerative_v1','adaptive_v1'),default='adaptive_v1')
    run.add_argument('--distributed-workers',type=int,default=1,help='Maximum concurrent reviewed research slices (1..8)')
    run.add_argument('--distributed-config',type=Path,help='Operator-provisioned mutually authenticated worker inventory')
    run.add_argument('--open-ended',action='store_true',help='Opt in to the persistent Campaign M research frontier')
    run.add_argument('--laboratory-evolution',action='store_true',help='Opt in to controlled Campaign Q declarative laboratories')
    run.add_argument('--literature-research',action='store_true',help='Opt in to offline literature-grounded opportunities')
    run.add_argument('--mathematical-discovery',action='store_true',help='Opt in to Campaign P exact conjecture research')
    run.add_argument('--proof-policy',choices=('fixed_v1','adaptive_v1'),default='adaptive_v1')
    run.add_argument('--hardware-adaptive',action='store_true',help='Opt in to Campaign O reviewed hardware workloads')
    from .hardware_cli import add_policy_args
    add_policy_args(run)
    run.add_argument('--managed',action='store_true',help='Supervise with graceful signals, bounded waits and advisory heartbeat')
    run.add_argument('--seed',type=int,default=20261109)
    run.add_argument('--profile',type=Path,help='Operator-owned v1 portfolio JSON; restrict new admissions')
    run.add_argument('--lab',action='append',choices=EXPANSION_FAMILIES,default=[],help='Opt in to a registered expansion lab (repeatable)')
    run.add_argument('--all-expansion-labs',action='store_true',help='Opt in to all bounded Campaign G labs')
    run.add_argument('--all-science-labs',action='store_true',help='Opt in to all bounded Campaign H scientific labs')
    run.add_argument('--no-coding',action='store_true',help='Disable coding experiments')
    run.add_argument('--coding-image',default='python:3.11-alpine',
                     help='Locally pre-pulled Docker image for executing candidate code')
    run.add_argument('--propose-code-without-sandbox',action='store_true',
                     help='Save unverified code proposals if Docker is unavailable; never execute on host')
    run.add_argument('--research-network',action='store_true',
                     help='Opt in to bounded, read-only OpenAlex bibliographic metadata lookups')
    run.add_argument('--research-daily-lookups',type=int,default=20,
                     help='Maximum metadata lookups per UTC day (shared in the habitat database)')
    run.add_argument('--interval',type=float,default=0.0)
    run.add_argument('--max-experiments',type=int,default=None,help='Optional lifetime cap (finite runs default to 500; forever has no implicit cap)')
    run.add_argument('--min-free-mib',type=int,default=128,help='Stop safely below this free storage reserve')
    run.add_argument('--max-pending-tasks',type=int,default=64,help='Maximum active scheduler tasks (2..4096)')
    run.add_argument('--task-max-attempts',type=int,default=3,help='Persisted attempts per task (1..10)')
    run.add_argument('--research-director',action='store_true',help='Opt in to typed cross-domain projects and opportunity allocation (requires knowledge/cognitive)')
    run.add_argument('--director-policy',choices=('fair_v1','adaptive_v1'),default='adaptive_v1')
    run.add_argument('--lab-synthesis',action='store_true',help='Opt in to inert laboratory proposals and approved compositions')
    run.add_argument('--lab-synthesis-model',action='store_true',help='Opt in to quota-routed model proposals (requires --lab-synthesis)')
    run.add_argument('--generalized-invention',action='store_true',help='Opt in to bounded generalized invention (requires knowledge/cognitive)')
    run.add_argument('--invention',action='store_true',help='Opt in to bounded algorithm research projects (requires --knowledge --cognitive)')
    run.add_argument('--knowledge',action='store_true',help='Opt in to historical evidence reuse (requires --cognitive)')
    run.add_argument('--cognitive',action='store_true',help='Enable bounded planner/critic collaboration and connected experiments')
    run.add_argument('--cognitive-max-steps',type=int,default=3,help='Maximum goals per cognitive round (1..4)')
    run.add_argument('--cognitive-call-budget',type=int,default=2,help='Maximum model attempts per cognitive round (2..8, also capped by fleet settings)')
    run.add_argument('--daily-limit',type=int,default=100)
    run.add_argument('--max-agents',type=int,default=6)
    run.add_argument('--ollama-model',type=str,default=None,help='Optional local model name')
    run.add_argument('--ollama-url',type=str,default='http://127.0.0.1:11434')
    run.add_argument('--max-llm-calls',type=int,default=1000000,help='Local-model calls per process (no external charges)')
    run.add_argument('--gemini-config',type=Path,default=None,
                     help='Per-model Gemini fleet JSON configuration (Gemini-first by default)')
    run.add_argument('--gemini-free-model',type=str,default=None,
                     help='Opt-in: model ID confirmed free for your AI Studio project')
    run.add_argument('--gemini-confirmed-free-tier',action='store_true',
                     help='Confirm your project is free-only and model eligible; not verifiable by this program')
    run.add_argument('--gemini-daily-requests',type=int,default=40)
    run.add_argument('--gemini-minute-requests',type=int,default=5)
    run.add_argument('--gemini-daily-tokens',type=int,default=50000)
    run.add_argument('--gemini-minute-tokens',type=int,default=10000)
    run.add_argument('--gemini-probe-every',type=int,default=8)
    models = sub.add_parser('models',help='Show per-model limits, usage, cooldowns and availability')
    models.add_argument('--gemini-config',type=Path,required=True)
    planner = sub.add_parser('model-plan',help='Show per-model output allocations for a task (offline)')
    planner.add_argument('--gemini-config',type=Path,required=True)
    planner.add_argument('--task',choices=('ideation','complex_ideation','coding','deep_research'),default='deep_research')
    planner.add_argument('--prompt-text',default='')
    meta = sub.add_parser('model-limits',help='Read actual output-token ceilings via the Gemini model metadata API')
    meta.add_argument('--gemini-config',type=Path,required=True)
    meta.add_argument('--sync',action='store_true',help='Safely update the JSON ceiling values from confirmed metadata (creates .bak)')
    portfolio=sub.add_parser('portfolio',help='Validate research portfolios and pause/resume admissions')
    portfolio.add_argument('action',choices=('schema','validate','status','pause','resume'))
    portfolio.add_argument('--file',type=Path)
    sub.add_parser('status',help='Inspect independently generated goals, agents, and evidence')
    sub.add_parser('audit',help='Recheck event-ledger integrity')
    queue=sub.add_parser('queue',help='Inspect bounded scheduler task pages without dispatching')
    queue.add_argument('--after',type=int,default=0,help='Only task IDs greater than this cursor')
    queue.add_argument('--limit',type=int,default=50,help='Page size 1..200')
    queue.add_argument('--all',action='store_true',help='Include terminal tasks')
    cognitive=sub.add_parser('cognitive-history',help='Inspect bounded cognitive journal pages')
    cognitive.add_argument('--after',type=int,default=0)
    cognitive.add_argument('--limit',type=int,default=50)
    search=sub.add_parser('knowledge-search',help='Retrieve finite evidence by controlled concepts')
    search.add_argument('query',nargs='?',default='')
    hypotheses=sub.add_parser('hypotheses',help='Inspect fixed hypothesis registry and finite evidence')
    hypotheses.add_argument('--id',default=None,help='Page through assessments for a hypothesis ID')
    lineage=sub.add_parser('knowledge-lineage',help='Inspect direct experiment dependency edges')
    lineage.add_argument('goal_id',type=int)
    failures=sub.add_parser('knowledge-failures',help='Inspect historical operational failures')
    for command in (search,hypotheses,lineage,failures):
        command.add_argument('--after',type=int,default=0)
        command.add_argument('--limit',type=int,default=50)
    for name in ('invention-projects','invention-extensions'):
        command=sub.add_parser(name,help='Inspect bounded invention journal pages')
        command.add_argument('--after',type=int,default=0)
        command.add_argument('--limit',type=int,default=50)
    for name in ('invention-approve','invention-export','invention-check-source'):
        command=sub.add_parser(name,help='Approve a typed extension or export replicated source')
        command.add_argument('project',type=int)
    sub.add_parser('report',help='Write concise research digest')
    archive = sub.add_parser('archive',help='Create a verified offline habitat snapshot (stop engine first)')
    archive.add_argument('--destination',type=Path,required=True)
    check_archive = sub.add_parser('check-archive',help='Verify snapshot hashes and database ledger')
    check_archive.add_argument('--source',type=Path,required=True)
    health=sub.add_parser('health',help='Read managed-service heartbeat without opening the database')
    health.add_argument('--stale-seconds',type=float,default=120)
    health.add_argument('--require-ready',action='store_true',help='Return nonzero also during an operational pause')
    dash=sub.add_parser('dashboard',help='Render local operational dashboard or serve it on loopback')
    dash.add_argument('--serve',action='store_true')
    dash.add_argument('--port',type=int,default=8765)
    restore=sub.add_parser('restore',help='Restore verified archive into a new habitat')
    restore.add_argument('--source',type=Path,required=True)
    labs = sub.add_parser('labs',help='Read trusted registry metadata as JSON; no execution')
    labs.add_argument('action',choices=('list','describe','replay'))
    labs.add_argument('family',nargs='?',choices=tuple(REGISTRY))
    labs.add_argument('--parameters',help='Bounded JSON parameters for deterministic offline replay')
    director=sub.add_parser('director',help='Inspect or explicitly extend the typed research director')
    director.add_argument('action',choices=('hypotheses','assessments','projects','opportunities','sources','packets','retrieve','graph','packet-graph','plan','propose','assess','ingest','packet','frontier'))
    director.add_argument('--json',help='Strict JSON input for typed proposals and source metadata')
    director.add_argument('--file',type=Path,help='Operator-provided local corpus file')
    director.add_argument('--goal',type=int)
    director.add_argument('--id')
    director.add_argument('--concept',action='append',default=[])
    director.add_argument('--after',type=int,default=0)
    director.add_argument('--limit',type=int,default=8)
    synth=sub.add_parser('lab-synthesis',help='Review and explicitly control inert laboratory proposals')
    synth.add_argument('action',choices=('schema','list','submit','show','export','review','approve','revoke','activate','disable','retire','replay'))
    synth.add_argument('--id')
    synth.add_argument('--json')
    synth.add_argument('--runs',type=int)
    synth.add_argument('--goal',type=int)
    synth.add_argument('--after',type=int,default=0)
    synth.add_argument('--limit',type=int,default=16)
    inv=sub.add_parser('general-invention',help='Replay, inspect and export bounded generalized invention projects')
    inv.add_argument('action',choices=('catalog','show','replay','export','reuse','replay-artifact'))
    inv.add_argument('--json')
    inv.add_argument('--goal',type=int)
    inv.add_argument('--id')
    inv.add_argument('--domain')
    inv.add_argument('--image-id')
    inv.add_argument('--seed',type=int)
    inv.add_argument('--after',type=int,default=0)
    inv.add_argument('--limit',type=int,default=20)
    synthn=sub.add_parser('synthesis',help='Inspect, replay and explicitly export Campaign N programs')
    synthn.add_argument('action',choices=('records','archive','show','replay','export','artifact','replay-artifact'))
    synthn.add_argument('--node',type=int)
    synthn.add_argument('--domain',choices=('sort','range','graph','knapsack'))
    synthn.add_argument('--after',type=int,default=0)
    synthn.add_argument('--limit',type=int,default=20)
    synthn.add_argument('--python-image')
    synthn.add_argument('--cpp-image')
    synthn.add_argument('--address')
    synthn.add_argument('--seed',type=int)
    lit=sub.add_parser('literature',help='Inspect and curate licensed literature and prior-art evidence')
    lit.add_argument('action',choices=('ingest','import-i','cite','annotate','search','propose','assess','list','lookup'))
    lit.add_argument('--source',type=Path)
    lit.add_argument('--id')
    lit.add_argument('--seq',type=int)
    lit.add_argument('--query')
    lit.add_argument('--policy',choices=('title_v1','lexical_v1'),default='lexical_v1')
    lit.add_argument('--kind',choices=('sources','assertions','searches','opportunities','reviews','network'),default='sources')
    lit.add_argument('--first',type=int,default=1)
    lit.add_argument('--last',type=int,default=1)
    lit.add_argument('--after',type=int,default=0)
    lit.add_argument('--limit',type=int,default=8)
    lit.add_argument('--topic',type=int,default=0)
    lit.add_argument('--allow-network',action='store_true')
    q=sub.add_parser('lab-evolution',help='Review and control typed laboratory composition')
    q.add_argument('action',choices=('schema','list','submit','show','review','approve','activate','revoke','disable','retire','replay'))
    q.add_argument('--domain',choices=('graph_optimization','symbolic_proof','algorithm_benchmark','simulation_statistics'),default='graph_optimization')
    q.add_argument('--scale',type=int,default=4)
    q.add_argument('--source',type=Path)
    q.add_argument('--id')
    q.add_argument('--runs',type=int,default=2)
    q.add_argument('--run',type=int,default=0)
    q.add_argument('--after',type=int,default=0)
    q.add_argument('--limit',type=int,default=20)
    mathp=sub.add_parser('math',help='Investigate, inspect and verify exact mathematical certificates')
    mathp.add_argument('action',choices=('investigate','records','show','certificate','check'))
    mathp.add_argument('--rank',type=int)
    mathp.add_argument('--node',type=int)
    mathp.add_argument('--after',type=int,default=0)
    mathp.add_argument('--limit',type=int,default=20)
    mathp.add_argument('--state',choices=('refuted','finite_surviving','finite_verified','proved','unknown'))
    mathp.add_argument('--source',type=Path)
    mathp.add_argument('--proof-policy',choices=('fixed_v1','adaptive_v1'),default='adaptive_v1')
    hardware=sub.add_parser('hardware',help='Bounded offline machine capability inventory')
    hardware.add_argument('action',choices=('inspect','profile','bench','records'))
    hardware.add_argument('--json',action='store_true')
    add_policy_args(hardware)
    hardware.add_argument('--trials',type=int,default=3)
    hardware.add_argument('--after',type=int,default=0)
    hardware.add_argument('--limit',type=int,default=20)
    distributed=sub.add_parser('distributed',help='Inspect sealed worker routing and outcomes')
    distributed.add_argument('action',choices=('status',))
    distributed.add_argument('--after',type=int,default=0)
    distributed.add_argument('--limit',type=int,default=50)
    frontier=sub.add_parser('frontier',help='Inspect or pause/resume the persistent research frontier')
    frontier.add_argument('action',choices=('status','evidence','pause','resume'))
    frontier.add_argument('--after',type=int,default=0)
    frontier.add_argument('--limit',type=int,default=50)
    sub.add_parser('lab-check',help='Check coding isolation readiness without running any untrusted code')
    sub.add_parser('inspect',help='Read machine inventory, profiles and service status without opening the database')
    ready=sub.add_parser('ready',help='Check actual managed heartbeat readiness (not just hardware presence)')
    ready.add_argument('--stale-seconds',type=float,default=120)
    sub.add_parser('pause',help='Pause admissions in an existing habitat')
    sub.add_parser('resume',help='Resume admissions in an existing habitat')
    evidence=sub.add_parser('evidence',help='Read bounded frontier evidence pages')
    evidence.add_argument('--after',type=int,default=0)
    evidence.add_argument('--limit',type=int,default=50)
    transfers=sub.add_parser('transfers',help='Inspect bounded source-bound research transfer evidence')
    transfers.add_argument('--after',type=int,default=0)
    transfers.add_argument('--limit',type=int,default=10)
    args=p.parse_args(argv)
    if args.command=='run':
        from .unified import apply_profile
        try:apply_profile(args,sys.argv[1:] if argv is None else argv)
        except ValueError as exc:p.error(str(exc))
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    if args.command=='inspect':
        from .unified import inventory
        print(json.dumps(inventory(args.home),indent=2,allow_nan=False));return 0
    if args.command=='transfers':
        try:
            if not 0<=args.after<2**63 or not 1<=args.limit<=20:raise ValueError('invalid transfer page')
            from .transfer import EVENT
            from .habitat import exclusive_habitat
            if not (args.home/'state.sqlite3').is_file():raise ValueError('initialize habitat first')
            with exclusive_habitat(args.home),closing(Store(args.home/'state.sqlite3')) as store:
                ok,reason=store.audit()
                if not ok:raise RuntimeError(reason)
                rows=[{'seq':r['seq'],**json.loads(r['data_json'])} for r in store.db.execute('SELECT seq,data_json FROM events WHERE type=? AND seq>? ORDER BY seq LIMIT ?',(EVENT,args.after,args.limit))]
            print(json.dumps({'version':1,'rows':rows,'next_after':rows[-1]['seq'] if rows else args.after},indent=2,allow_nan=False));return 0
        except (ValueError,OSError,RuntimeError) as exc:
            print(str(exc),file=sys.stderr);return 2
    if args.command=='ready':
        args.command='health';args.require_ready=True
    if args.command in ('pause','resume','evidence'):
        args.action=args.command;args.command='frontier'
    if args.command=='synthesis':
        from .synthesis_cli import dispatch
        return dispatch(args)
    if args.command=='literature':
        from .literature_cli import dispatch
        return dispatch(args)
    if args.command=='lab-evolution':
        from .lab_evolution_cli import dispatch
        return dispatch(args)
    if args.command=='math':
        from .math_cli import dispatch
        return dispatch(args)
    if args.command=='hardware':
        from .hardware_cli import dispatch
        return dispatch(args)
    if args.command=='distributed':
        from .distributed import status
        try:
            with closing(Store(args.home/'state.sqlite3')) as store:
                ok,reason=store.audit()
                if not ok:raise RuntimeError(reason)
                print(json.dumps(status(store,after=args.after,limit=args.limit),indent=2,allow_nan=False))
            return 0
        except (OSError,ValueError,RuntimeError) as exc:
            print(str(exc),file=sys.stderr);return 2
    if args.command=='frontier':
        from .frontier import inspect_frontier,inspect_evidence
        from .portfolio import set_pause
        try:
            if args.action in ('pause','resume'):
                result=set_pause(args.home,args.action=='pause')
            elif not (args.home/'state.sqlite3').is_file():
                result={'version':1,'initialized':False,'rows':[]}
            else:
                with closing(Store(args.home/'state.sqlite3')) as store:
                    ok,reason=store.audit()
                    if not ok:raise RuntimeError(reason)
                    inspect=inspect_evidence if args.action=='evidence' else inspect_frontier
                    result=inspect(store,after=args.after,limit=args.limit)
            print(json.dumps(result,indent=2,allow_nan=False))
            return 0
        except (ValueError,OSError,RuntimeError) as exc:
            print('Frontier operation failed: '+str(exc),file=sys.stderr)
            return 2
    if args.command=='portfolio':
        from .portfolio import dispatch_cli
        return dispatch_cli(args)
    if args.command=='lab-synthesis':
        from .lab_synthesis_cli import dispatch
        return dispatch(args)
    if args.command=='general-invention':
        from .invention_cli import dispatch
        return dispatch(args)
    if args.command=='director':
        from .director_cli import dispatch
        return dispatch(args)
    if args.command=='labs':
        if (args.action!='list') != (args.family is not None) or (args.action=='replay') != (args.parameters is not None):
            print('labs describe/replay require a family; replay also requires --parameters',file=sys.stderr)
            return 2
        if args.action=='replay':
            if args.family not in EXPANSION_FAMILIES:
                print('replay is limited to bounded expansion labs',file=sys.stderr); return 2
            try:
                from .cognition import strict_json
                p=strict_json(args.parameters); lab=REGISTRY[args.family]; lab.validate(p)
                inputs=lab.inputs(p)
                obs=lab.execute(p); ok=lab.verify(p,obs)
                data={'family':lab.id,'parameters':p,'inputs':inputs,'observations':obs,'independently_checked':ok}
                print(json.dumps(data,sort_keys=True,indent=2)); return 0 if ok else 1
            except (ValueError,TypeError) as exc:
                print(str(exc),file=sys.stderr); return 2
        data=REGISTRY[args.family].metadata() if args.family else [lab.metadata() for lab in REGISTRY.values()]
        print(json.dumps(data,sort_keys=True,indent=2))
        return 0
    if args.command=='run':
        profile=None
        if args.profile is not None:
            from .portfolio import parse as parse_profile,read_json
            try:profile=parse_profile(read_json(args.profile))
            except (OSError,ValueError,TypeError,KeyError,UnicodeError,RecursionError) as exc:
                print('Invalid portfolio: '+str(exc),file=sys.stderr);return 2
        cfg = Config(home=args.home,seed=args.seed,interval_seconds=args.interval,
                     max_experiments=args.max_experiments if args.max_experiments is not None or args.forever or args.open_ended else 500,
                     open_ended=args.open_ended,program_synthesis=args.program_synthesis,
                     integrated_research=args.integrated_research,frontier_policy=args.frontier_policy,
                     synthesis_policy=args.synthesis_policy,
                     mathematical_discovery=args.mathematical_discovery,proof_policy=args.proof_policy,
                     laboratory_evolution=args.laboratory_evolution,
                     literature_research=args.literature_research,
                     distributed_workers=args.distributed_workers,distributed_config=args.distributed_config,
                     hardware_adaptive=args.hardware_adaptive,backend_policy=args.backend_policy,
                     allow_cuda=args.allow_cuda,cuda_device=args.cuda_device,cuda_image=args.cuda_image,
                     cpp_image=args.cpp_image,cpu_fallback=args.cpu_fallback,hardware_workers=args.hardware_workers,
                     min_free_bytes=args.min_free_mib*1024*1024,daily_experiment_limit=args.daily_limit,
                     max_agents=args.max_agents,llm_model=args.ollama_model,
                     max_pending_tasks=args.max_pending_tasks,task_max_attempts=args.task_max_attempts,
                     research_director=args.research_director if profile is None else False,director_policy=args.director_policy,
                     lab_synthesis=args.lab_synthesis if profile is None else args.lab_synthesis_model,lab_synthesis_model=args.lab_synthesis_model,
                     generalized_invention=args.generalized_invention,
                     invention=args.invention,knowledge=args.knowledge or profile is not None,cognitive=args.cognitive or profile is not None,cognitive_max_steps=args.cognitive_max_steps,cognitive_call_budget=args.cognitive_call_budget,
                     enabled_labs=tuple(dict.fromkeys((* (G_FAMILIES if args.all_expansion_labs else ()),
                         *(SCIENCE_FAMILIES if args.all_science_labs else ()),*args.lab))),
                     enable_coding=not args.no_coding, coding_image=args.coding_image,
                     coding_proposals_without_sandbox=args.propose_code_without_sandbox,
                     research_network=args.research_network,
                     research_daily_lookups=args.research_daily_lookups,
                     llm_url=args.ollama_url,max_llm_calls=args.max_llm_calls,
                     fleet_config_path=args.gemini_config,
                     gemini_model=args.gemini_free_model,
                     gemini_confirmed_free_tier=args.gemini_confirmed_free_tier,
                     gemini_day_limit=args.gemini_daily_requests,
                     gemini_minute_limit=args.gemini_minute_requests,
                     gemini_day_token_limit=args.gemini_daily_tokens,
                     gemini_minute_token_limit=args.gemini_minute_tokens,
                     gemini_probe_every=args.gemini_probe_every)
        if profile is not None:
            from .portfolio import apply
            cfg=apply(cfg,profile)
        engine = Autogenesis(cfg)
        try:
            if engine.unified_startup is not None:
                print(json.dumps({'research_startup':engine.unified_startup},allow_nan=False),file=sys.stderr)
            if args.managed:
                import threading
                from .operations import supervise,stop_signals
                stop=threading.Event()
                with stop_signals(stop):
                    return supervise(engine,None if args.forever else args.cycles,stop=stop)
            engine.run(None if args.forever else args.cycles)
        except KeyboardInterrupt:
            print('\nInterrupted safely. State remains persistent.')
        finally:
            engine.close()
        return 0
    if args.command in ('health','dashboard','restore'):
        from .operations import read_status,dashboard,serve_dashboard,restore_snapshot
        try:
            if args.command=='health':
                result=read_status(args.home,stale_seconds=args.stale_seconds)
                print(json.dumps(result,indent=2,allow_nan=False))
                return 0 if result['health']=='active' and (not args.require_ready or result['ready_for_research']) else 2
            if args.command=='dashboard':
                if args.serve:
                    try:serve_dashboard(args.home,args.port)
                    except KeyboardInterrupt:pass
                else:print(dashboard(args.home),end='')
                return 0
            print(restore_snapshot(args.source,args.home))
            return 0
        except (ValueError,OSError,RuntimeError) as exc:
            print(f'Operation failed: {exc}',file=sys.stderr)
            return 2
    if args.command=='model-plan':
        from .fleet import FleetSettings, GeminiFleetRouter
        from dataclasses import replace
        settings=FleetSettings.load(args.gemini_config)
        store=Store(args.home/'state.sqlite3')
        try:
            router=GeminiFleetRouter(store,replace(settings,enabled=False))
            for row in router.plan(args.task,args.prompt_text):
                print(f"{row['model']:<27} ceiling={row['model_ceiling']:>6} "
                      f"request={row['requested_output_tokens']:>6} "
                      f"input≈{row['estimated_input_tokens']:>6} {row['reason']}")
        finally:store.close()
        return 0
    if args.command=='model-limits':
        from .metadata import check_model_limits, sync_model_limits
        from .fleet import FleetSettings
        settings=FleetSettings.load(args.gemini_config)
        checked=check_model_limits(settings)
        for item in checked:
            remote = item.get('provider_output_limit')
            print(f"{item['model']:<27} configured={item['configured_output_limit']:<6} "
                  f"provider={remote if remote is not None else 'unavailable'} "
                  f"status={item['status']}")
        if args.sync:
            if not all(item['status']=='ok' for item in checked):
                print('NOT SYNCED: every model must return valid metadata before any file changes.',file=sys.stderr)
                return 2
            backup=sync_model_limits(args.gemini_config,checked)
            print(f'Updated {args.gemini_config} (backup: {backup})')
        return 0 if all(item['status']=='ok' for item in checked) else 2
    if args.command=='models':
        from .fleet import FleetSettings, GeminiFleetRouter
        settings=FleetSettings.load(args.gemini_config)
        store=Store(args.home/'state.sqlite3')
        try:
            # This status command never requires an API key or a network call.
            import dataclasses
            status_settings=dataclasses.replace(settings,enabled=False)
            router=GeminiFleetRouter(store,status_settings)
            print(f'Project: {settings.project}, routing: {settings.routing}, policy: {settings.policy}')
            print(f'Gemini configured: {settings.enabled}; free-tier confirmed: {settings.free_tier_confirmed}')
            overall=store.fleet_usage(settings.project,None,time.time(),pacific_day(time.time()))
            print(f"Project reservations: {overall['day_requests']}/{int(settings.project_rpd*settings.safety_fraction)} today; "
                  f"{overall['minute_requests']}/{int(settings.project_rpm*settings.safety_fraction)} per minute")
            for m in router.status():
                print(f"{m['model']:<27} {m['used_day']:>5}/{m['limit_day']:<5} RPD | "
                      f"{m['used_minute']:>3}/{m['limit_minute']:<3} RPM | "
                      f"{m['reserved_tokens_minute']:>6}/{m['limit_tpm']:<6} input-TPM | "
                      f"output_reserved={m['reserved_output_tokens_minute']} quality={m['quality']} "
                      f"max_output={m['max_output_tokens_cap']} enabled={m['enabled']} "
                      f"cooldown={'yes' if m['cooldown_until']>time.time() else 'no'}")
            return 0
        finally: store.close()
    if args.command.startswith('invention-'):
        from . import invention
        from .habitat import exclusive_habitat
        try:
            with exclusive_habitat(args.home), closing(Store(args.home/'state.sqlite3')) as store:
                ok,reason=store.audit()
                if not ok:raise RuntimeError(reason)
                if args.command=='invention-approve':
                    invention.approve(store,args.project)
                    print('Typed extension approved; no code or tool permissions granted')
                elif args.command=='invention-check-source':
                    from .coding import DockerSandbox
                    print(json.dumps(invention.check_source(store,args.project,DockerSandbox(workspace_root=args.home/'sandbox_workspaces')),indent=2))
                elif args.command=='invention-export':
                    print(invention.export_project(store,args.project),end='')
                else:
                    fn=invention.projects if args.command=='invention-projects' else invention.extensions
                    rows=fn(store,args.after,args.limit)
                    print(json.dumps({'records':rows,'next_after':rows[-1]['seq'] if rows else args.after},indent=2))
            return 0
        except (ValueError,RuntimeError,OSError) as exc:
            print(f'Invention inspection failed: {exc}',file=sys.stderr)
            return 2
    if args.command in ('knowledge-search','hypotheses','knowledge-lineage','knowledge-failures'):
        with closing(Store(args.home/'state.sqlite3')) as store:
            try:
                k=store.knowledge
                # Explicit operator inspection fails closed on omissions/tampered indexes.
                ok,reason=store.audit()
                if not ok:raise RuntimeError(reason)
                if args.command=='knowledge-lineage':
                    result=k.lineage(args.goal_id,after=args.after,limit=args.limit)
                elif args.command=='hypotheses' and args.id is None:
                    result={'hypotheses':k.hypotheses()}
                else:
                    if args.command=='knowledge-search':rows=k.search(args.query,after=args.after,limit=args.limit)
                    elif args.command=='hypotheses':rows=k.assessments(args.id,after=args.after,limit=args.limit)
                    else:rows=k.failures(after=args.after,limit=args.limit)
                    key='seq' if args.command=='knowledge-failures' else 'goal_id'
                    result={'records':rows,'next_after':rows[-1][key] if rows else args.after}
                print(json.dumps(result,indent=2))
            except (ValueError,RuntimeError) as exc:
                print(f'Knowledge inspection failed: {exc}',file=sys.stderr)
                return 2
        return 0
    if args.command=='cognitive-history':
        from .cognition import history_page
        with closing(Store(args.home/'state.sqlite3')) as store:
            try:
                rows=history_page(store,after=args.after,limit=args.limit)
                print(json.dumps({'events':rows,'next_after':rows[-1]['seq'] if rows else args.after},indent=2))
            except ValueError as exc:
                print(f'Cognitive history failed: {exc}',file=sys.stderr)
                return 2
        return 0
    if args.command=='queue':
        with closing(Store(args.home/'state.sqlite3')) as store:
            try:
                tasks=store.scheduler.page(after=args.after,limit=args.limit,include_terminal=args.all)
                # Avoid exposing source checkpoint contents in operator status.
                for task in tasks:
                    task['checkpoint_present']=task.pop('checkpoint_json') is not None
                print(json.dumps({'tasks':tasks,'next_after':tasks[-1]['id'] if tasks else args.after},indent=2))
            except (ValueError,RuntimeError) as exc:
                print(f'Queue inspection failed: {exc}',file=sys.stderr)
                return 2
        return 0
    if args.command in {'audit','status'}:
        store = Store(args.home/'state.sqlite3')
        try:
            if args.command=='audit':
                ok,msg = store.audit()
                print(('PASS' if ok else 'FAIL')+': '+msg)
                return 0 if ok else 2
            print(f'AUTOGENESIS habitat: {args.home.resolve()}')
            print(f'Active agents: {len(store.agents())}; experiment goals: {store.count()}')
            print('Goal states:', {s:store.count(s) for s in ('proposed','running','needs_verification','verified','evidence_checked','rejected','blocked')})
            print('Scheduler states:',store.scheduler.counts())
            print('Agents:', [(a['name'],a['role']) for a in store.agents()])
            print('Legacy single-model Gemini reservations (Pacific):',store.inference_usage('gemini',pacific_day(time.time())))
            store.fleet_initialize()
            for p in store.db.execute('SELECT DISTINCT project FROM fleet_requests ORDER BY project'):
                usage=store.fleet_usage(p['project'],None,time.time(),pacific_day(time.time()))
                print(f"Gemini fleet project {p['project']}: {usage['day_requests']} requests reserved today (Pacific)")
            for g in store.latest(7):
                print(f'  #{g["id"]} [{g["status"]}] {g["title"]}')
            ok,msg = store.audit()
            print(('Ledger PASS: ' if ok else 'Ledger FAIL: ')+msg)
            return 0 if ok else 2
        finally:
            store.close()
    if args.command in ('archive','check-archive'):
        from .habitat import archive_habitat,verify_snapshot
        if args.command=='archive':
            try:
                print(archive_habitat(args.home,args.destination))
                return 0
            except (OSError,ValueError,RuntimeError) as exc:
                print(f'Archive failed: {exc}',file=sys.stderr)
                return 2
        ok,reason=verify_snapshot(args.source)
        print(('PASS: ' if ok else 'FAIL: ')+reason)
        return 0 if ok else 2
    if args.command=='lab-check':
        from .coding import DockerSandbox
        checker=DockerSandbox()
        ready=checker.available()
        print('Coding sandbox:', 'READY' if ready else 'BLOCKED (Docker/image unavailable)')
        print('Engine does not execute generated code outside the sandbox.')
        print('Deep research offline source catalogue: READY')
        print('OpenAlex bibliographic lookup: opt-in with run --research-network')
        return 0 if ready else 2
    if args.command=='report':
        agent = Autogenesis(Config(home=args.home))
        try:
            print(agent.write_report())
        finally:
            agent.close()
        return 0
    return 1


if __name__=='__main__':
    sys.exit(main())
