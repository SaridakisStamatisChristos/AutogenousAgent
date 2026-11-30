"""O operator surface: inventory, explicit readiness/benchmark and local records."""
from contextlib import closing
from dataclasses import asdict
import json
import math
import statistics
import sys
import time
from . import hardware_backend as hb, hardware_kernels as k, hardware_evidence as he


def add_policy_args(parser):
    parser.add_argument("--backend-policy",choices=hb.POLICIES,default="auto")
    parser.add_argument("--allow-cuda",action="store_true",help="Authorize only the explicit device and pinned local image")
    parser.add_argument("--cuda-device",help="Exact NVIDIA GPU UUID, not all devices")
    parser.add_argument("--cuda-image",help="Local immutable CUDA compiler image ID")
    parser.add_argument("--cpp-image",help="Local immutable C++ compiler image ID; otherwise trusted portable CPU")
    parser.add_argument("--cpu-fallback",action="store_true",help="Explicit CUDA to pinned isolated C++ fallback")
    parser.add_argument("--hardware-workers",type=int,default=4)


def policy(args):
    return hb.Policy(args.backend_policy,args.allow_cuda,args.cuda_device,args.cuda_image,args.cpp_image,
                     args.cpu_fallback,args.hardware_workers)


def _rss():
    try:
        import resource
        factor=1 if sys.platform=="darwin" else 1024
        return {"coordinator_peak_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*factor,
                "completed_child_peak_rss_bytes":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss*factor,
                "scope":"host process high-water marks; not container RSS or GPU peak VRAM"}
    except (ImportError,AttributeError):return {"scope":"host RSS unavailable"}


def _stats(values,n):
    if not values:return None
    ordered=sorted(values);p50=statistics.median(ordered);p95=ordered[math.ceil(.95*len(ordered))-1]
    return {"trials_ns":values,"p50_ns":p50,"p95_ns":p95,"min_ns":ordered[0],"max_ns":ordered[-1],
            "throughput_items_per_second":n*1e9/p50 if p50 else None}


def benchmark(home,pol,trials=3,*,sizes=(1024,32768,131072,262144)):
    if type(trials) is not int or not 3<=trials<=10:
        raise ValueError("benchmark requires 3..10 repeated trials")
    if type(sizes) is not tuple or not sizes or len(sizes)>8 or any(type(n) is not int or not 1<=n<=k.MAX_N for n in sizes):
        raise ValueError("benchmark workload bounds")
    # Fixed portable baseline on identical inputs. Optional compiled/GPU
    # comparisons use actual explicit local provisioning, not simulated speeds.
    controllers={"cpu":hb.Controller(home,hb.Policy("cpu",max_workers=pol.max_workers,min_free_bytes=pol.min_free_bytes))}
    if pol.cpp_image:
        controllers["cpp"]=hb.Controller(home,hb.Policy("cpu",cpp_image=pol.cpp_image,max_workers=pol.max_workers,min_free_bytes=pol.min_free_bytes))
    if pol.allow_cuda or pol.mode=="cuda":
        controllers["cuda"]=hb.Controller(home,hb.Policy("cuda",pol.allow_cuda,pol.cuda_device,pol.cuda_image,
            max_workers=pol.max_workers,min_free_bytes=pol.min_free_bytes))
    rows=[];cross=None
    for n in sizes:
        task=k.Task(2**32-n,n,65520,65520,32761)
        group={}
        for name,ctrl in controllers.items():
            warm=ctrl.run(task)
            if not he.verify_record(warm,task):raise RuntimeError("benchmark warmup evidence mismatch")
            records=[];walls=[];dispatch=[]
            if warm["state"]=="verified":
                for _ in range(trials):
                    start=time.perf_counter_ns();r=ctrl.run(task);elapsed=time.perf_counter_ns()-start
                    if not he.verify_record(r,task):raise RuntimeError("benchmark trial evidence mismatch")
                    records.append(r)
                    if r["state"]=="verified" and r["attempts"][-1]["backend"]==name:
                        walls.append(elapsed);dispatch.append(r["attempts"][-1]["telemetry"]["wall_ns"])
            valid=len(walls)==trials and warm["state"]=="verified" and warm["attempts"][-1]["backend"]==name
            row={"backend":name,"task":asdict(task),"state":"verified" if valid else "unverified",
                "warmup":warm,"trials":records,"end_to_end":_stats(walls,n) if valid else None,
                "dispatch":_stats(dispatch,n) if valid else None,"rss":_rss()}
            group[name]=row;rows.append(row)
        if "cuda" in group and group["cuda"]["state"]==group["cpu"]["state"]=="verified":
            if cross is None and group["cuda"]["end_to_end"]["p50_ns"]<group["cpu"]["end_to_end"]["p50_ns"]:cross=n
    return {"version":1,"abi":k.ABI,"trials_per_workload":trials,"rows":rows,
            "observed_cuda_crossover_items":cross,
            "cuda_physical_qualification":"verified_on_observed_device" if any(r["backend"]=="cuda" and r["state"]=="verified" for r in rows) else "UNVERIFIED",
            "scope":"warm-up then repeated matched exact workload; end-to-end includes probing, compilation, transfers and verification; dispatch includes isolated startup and compilation; p95 nearest-rank; no energy or SOTA claim"}


def dispatch(args):
    try:
        pol=policy(args)
        if args.action=="inspect":
            # Preserve the M v1 command exactly. O capabilities are explicit.
            from .hardware import inspect
            if pol!=hb.Policy():raise ValueError("use hardware profile for backend policy")
            result=inspect(args.home)
        elif args.action=="profile":
            p,caps=hb.Controller(args.home,pol).snapshot()
            result={"version":1,"profile":asdict(p),"capabilities":{n:asdict(c) for n,c in caps.items()},
                    "registry":{n:asdict(b) for n,b in hb.REGISTRY.items()},
                    "cuda_physical_qualification":"verified_on_observed_device" if caps["cuda"].state=="ready" else "UNVERIFIED"}
        elif args.action=="bench":
            result=benchmark(args.home,pol,args.trials)
        elif args.action=="records":
            if pol!=hb.Policy():raise ValueError("records do not authorize execution")
            from .store import Store
            from .habitat import exclusive_habitat
            if not (args.home/"state.sqlite3").is_file():raise ValueError("initialize habitat first")
            with exclusive_habitat(args.home),closing(Store(args.home/"state.sqlite3")) as store:
                ok,why=store.audit()
                if not ok:raise ValueError(why)
                result=he.page(store,args.after,args.limit)
        else:raise ValueError("unknown hardware action")
        print(json.dumps(result,indent=2,allow_nan=False))
        if args.action=="profile" and pol.mode=="cuda" and result["cuda_physical_qualification"]=="UNVERIFIED":return 2
        if args.action=="bench":
            required="cuda" if pol.mode=="cuda" else "cpp" if pol.cpp_image else "cpu"
            if not all(r["state"]=="verified" for r in result["rows"] if r["backend"]==required):return 2
        return 0
    except (ValueError,TypeError,KeyError,RuntimeError,OSError) as exc:
        print("Hardware operation failed: "+str(exc),file=sys.stderr)
        return 2
