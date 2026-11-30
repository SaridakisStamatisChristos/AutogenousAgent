"""Campaign O falsification. GPU fixtures test policy only, never physical speed."""
import copy
from dataclasses import asdict,replace
import itertools
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from autogenesis import hardware_profile as hp,hardware_backend as hb
from autogenesis import hardware_kernels as k,hardware_evidence as he
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier_spaces import advance,Checkpoint
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.portfolio import Portfolio,Rule

UUID="GPU-12345678-1234-1234-1234-123456789abc"
OTHER="GPU-87654321-1234-1234-1234-123456789abc"
IMAGE="sha256:"+"a"*64
CPP="sha256:"+"b"*64
GIB=1024**3


def profile(*,gpu=False,arch="x86_64",memory=4*GIB,free=2*GIB,disk=4*GIB,cpus=8,visibility=None,docker="observed"):
    return hp.MachineProfile(1,time.time_ns(),arch,"Linux",16,8,cpus,8*GIB,memory,disk,
        ("avx2",) if arch=="x86_64" else ("neon",),visibility or ("observed" if gpu else "not-observed"),
        (hp.Device(UUID,"550.54.14",4*GIB,free),) if gpu else (),"not-observed",docker,("fixture",))


def policy(mode="auto",**kw):
    return hb.Policy(mode,True,UUID,IMAGE,**kw)


def metrics(t):
    return {"uuid":UUID,"driver":12040,"runtime":12040,"free_bytes":2*GIB,"total_bytes":4*GIB,
            "allocated_bytes":40+4*((t.n+k.BLOCK-1)//k.BLOCK),
            "h2d_ms":.1,"kernel_ms":.2,"d2h_ms":.1}


class Fixture:
    """Trusted in-process test instrumentation; not actual CUDA qualification."""
    def __init__(self,mode="ok"):
        self.mode=mode;self.calls=[]
    def factory(self,image,device):
        self.calls.append(("construct",image,device))
        outer=self
        class Runner:
            def pin(self):
                outer.calls.append(("pin",device))
                if outer.mode=="missing-image":raise hb.WorkerFailure("capability-unavailable","local-image-unavailable")
            def visible(self):
                outer.calls.append(("visible",device))
                return outer.mode!="denied"
            def compiler(self,name):
                outer.calls.append(("compiler",name))
                if outer.mode=="missing-compiler":raise hb.WorkerFailure("capability-unavailable","isolated-start-or-toolchain")
                return "fixture compiler, not real"
            def run(self,t,name):
                outer.calls.append(("run",name,t.n))
                smoke=t==hb.SMOKE
                if name=="cuda" and not smoke and outer.mode in ("oom","device-lost","timeout"):
                    state={"oom":"resource-limited","device-lost":"capability-unavailable","timeout":"timeout"}[outer.mode]
                    raise hb.WorkerFailure(state,outer.mode)
                out=k.oracle(t);m=metrics(t) if name=="cuda" else {}
                if name=="cuda":
                    if outer.mode=="bad-smoke" and smoke or outer.mode=="wrong" and not smoke:
                        out[0]=(out[0]+1)%(min(k.BLOCK,t.n)+1)
                    if outer.mode=="bad-telemetry":m["kernel_ms"]=float("nan")
                    if outer.mode=="malformed-output":out=[True]
                return out,{"wall_ns":123,"device_metrics":m}
        return Runner()


class KernelTests(unittest.TestCase):
    def test_exact_oracle_at_boundaries(self):
        for start,n,a,b,threshold in itertools.product((0,2**32-1031),(1,17,1031),(0,1,65520),(0,65520),(0,1,32761,65521)):
            t=k.Task(start,n,a,b,threshold)
            expected=k.oracle(t)
            self.assertEqual(k.scalar(t),expected)
            self.assertEqual(k.cpu(t,1,1),expected)
        for rank in (0,1,8,9,2**63-3):
            t=k.task_for(rank);self.assertEqual(k.scalar(t),k.oracle(t))
        for bad in (dict(start=True,n=1,a=0,b=0,threshold=0),
                    dict(start=2**32-1,n=2,a=0,b=0,threshold=0),
                    dict(start=0,n=0,a=0,b=0,threshold=0),
                    dict(start=0,n=k.MAX_N+1,a=0,b=0,threshold=0),
                    dict(start=0,n=1,a=65521,b=0,threshold=0)):
            with self.assertRaises(ValueError):k.Task(**bad)
        self.assertFalse(k.valid_output(k.Task(0,1,0,0,0),[False]))

    def test_parallel_native_processes_actual(self):
        t=k.Task(2**32-8193,8193,65520,234,32761)
        self.assertEqual(k.cpu(t,2,2),k.oracle(t))

    def test_gpu_inventory_strict(self):
        raw=UUID+", 550.54.14, 4096, 2048\n"
        self.assertEqual(hp.parse_devices(raw)[0].free_bytes,2*GIB)
        for bad in (raw+raw,"junk",UUID+", N/A, 4096, 2048",UUID+", 550.54, 4, 5",
                    UUID+", 550.54, 4, -1",UUID+", 550.54, NaN, 1",UUID+", 550.54, 0, 0"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):hp.parse_devices(bad)
        with patch.object(hp.shutil,"which",return_value="/bin/nvidia-smi"),patch.object(hp,"_bounded",return_value=("malformed","observed")):
            self.assertEqual(hp._nvidia(),("malformed-probe",()))
        with patch.object(hp.shutil,"which",return_value="/bin/nvidia-smi"),patch.object(hp,"_bounded",return_value=(None,"probe-failed")):
            self.assertEqual(hp._nvidia(),("driver-probe-failed",()))
        with patch.object(hp,"bounded_run",side_effect=subprocess.TimeoutExpired("probe",4)):
            self.assertEqual(hp._bounded(["/bin/false"]),(None,"probe-failed"))

    def test_machine_profile_constraints(self):
        p=hp.inspect(Path("."))
        self.assertLessEqual(p.effective_cpus,p.affinity_cpus)
        self.assertLessEqual(p.affinity_cpus,p.logical_cpus)
        self.assertEqual(he.decode_profile(asdict(p)),p)
        with patch.object(hp,"_cgroup_roots",return_value=(Path("/fake"),)),patch.object(hp,"_read",side_effect=lambda x:{"memory.max":"1073741824","memory.current":"805306368"}.get(Path(x).name)):
            cap,head=hp._memory_constraints()
            self.assertLessEqual(cap,1024**3);self.assertEqual(head,256*hp.MIB)

    def test_resource_limits_and_heterogeneous_cpu(self):
        t=k.Task(0,k.MAX_N,1,1,1)
        for arch in ("x86_64","aarch64","unknown"):
            p=profile(arch=arch,cpus=2,memory=80*hp.MIB)
            r=hb.resource_plan(p,t,hb.Policy(max_workers=4),"cpu")
            self.assertEqual(r.workers,2);self.assertLessEqual(r.estimated_host_bytes,p.memory_available)
        p=profile(memory=None)
        self.assertEqual(hb.resource_plan(p,t,hb.Policy(),"cpu").workers,1)
        for p in (profile(memory=1),profile(disk=1),profile(disk=None)):
            with self.assertRaises(hb.WorkerFailure):hb.resource_plan(p,t,hb.Policy(),"cpu")


class SelectionTests(unittest.TestCase):
    def run_fixture(self,p,pol,mode="ok",t=None):
        f=Fixture(mode);c=hb.Controller(Path("."),pol,profile_probe=lambda _:p,runner_factory=f.factory)
        r=c.run(t or k.Task(0,1024,1,1,5))
        self.assertTrue(he.verify_record(r),r)
        return r,f,c

    def test_cpu_only_and_unauthorized_do_not_invoke_gpu(self):
        for p,pol in ((profile(),hb.Policy()),(profile(gpu=True),hb.Policy()),
                      (profile(visibility="driver-probe-failed"),policy()),
                      (profile(),policy())):
            r,f,_=self.run_fixture(p,pol)
            self.assertEqual(r["attempts"][0]["backend"],"cpu")
            self.assertEqual(r["state"],"verified");self.assertFalse(f.calls)
        r,f,_=self.run_fixture(profile(),hb.Policy("cuda"))
        self.assertEqual(r["state"],"capability-unavailable");self.assertFalse(r["attempts"]);self.assertFalse(f.calls)
        with self.assertRaises(ValueError):hb.Policy("auto",False,UUID,IMAGE)
        with self.assertRaises(ValueError):hb.Policy("auto",True,UUID,"cuda:latest")
        with self.assertRaises(ValueError):hb.Policy("auto",True,"all",IMAGE)
        with self.assertRaises(ValueError):policy(cpu_fallback=True)

    def test_host_presence_not_readiness(self):
        for mode,reason in (("missing-image","local-image-unavailable"),("denied","isolated-device-visibility-mismatch"),
                            ("missing-compiler","isolated-start-or-toolchain"),("bad-smoke","smoke-oracle-mismatch"),
                            ("malformed-output","malformed-smoke-output"),("bad-telemetry","invalid-smoke-telemetry")):
            r,f,_=self.run_fixture(profile(gpu=True),policy("cuda"),mode)
            self.assertEqual(r["state"],"capability-unavailable")
            self.assertEqual(r["capabilities"]["cuda"]["reason"],reason)
            self.assertFalse(r["attempts"])
        r,f,_=self.run_fixture(profile(gpu=True,free=1),policy("cuda"))
        self.assertEqual(r["capabilities"]["cuda"]["reason"],"insufficient-vram");self.assertFalse(f.calls)
        r,f,_=self.run_fixture(profile(gpu=True,docker="unavailable"),policy("cuda"))
        self.assertFalse(f.calls);self.assertEqual(r["state"],"capability-unavailable")

    def test_qualified_policy_threshold_and_explicit_device(self):
        r,f,c=self.run_fixture(profile(gpu=True),policy())
        self.assertEqual(r["capabilities"]["cuda"]["state"],"ready")
        self.assertEqual(r["selection"]["backend"],"cpu")
        big=k.Task(0,hb.CUDA_THRESHOLD,1,1,5)
        r=c.run(big);self.assertTrue(he.verify_record(r,big))
        self.assertEqual(r["selection"]["backend"],"cuda")
        self.assertEqual(r["attempts"][0]["device"],UUID)
        self.assertEqual(sum(call[:2]==("run","cuda") and call[2]==hb.SMOKE.n for call in f.calls),1)
        r,_,_=self.run_fixture(profile(gpu=True),policy("cuda"))
        self.assertEqual(r["selection"]["backend"],"cuda")

    def test_fault_invalidation_and_no_host_fallback(self):
        for mode,state in (("oom","resource-limited"),("device-lost","capability-unavailable"),("timeout","timeout"),("wrong","refuted")):
            r,f,c=self.run_fixture(profile(gpu=True),policy("cuda"),mode)
            self.assertEqual(r["state"],state);self.assertEqual(len(r["attempts"]),1)
            c.run(k.Task(0,1024,1,1,5))
            self.assertEqual(sum(call[:2]==("run","cuda") and call[2]==hb.SMOKE.n for call in f.calls),2)
            r,f,_=self.run_fixture(profile(gpu=True),policy("cuda",cpp_image=CPP,cpu_fallback=True),mode)
            self.assertEqual(r["state"],"verified")
            self.assertEqual([x["backend"] for x in r["attempts"]],["cuda","cpp"])
            self.assertEqual(r["attempts"][0]["state"],state)

    def test_compiled_cpu_missing_no_native_fallback(self):
        r,_,_=self.run_fixture(profile(),hb.Policy("cpu",cpp_image=CPP),"missing-compiler")
        self.assertEqual(r["state"],"capability-unavailable")
        self.assertFalse(r["attempts"])

    def test_cache_ttl_and_driver_change(self):
        clock=[0];cache=hp.CapabilityCache(ttl=3,clock=lambda:clock[0]);calls=[]
        def probe():calls.append(1);return len(calls)
        self.assertEqual(cache.get("key",probe),1);clock[0]=2
        self.assertEqual(cache.get("key",probe),1);clock[0]=3
        self.assertEqual(cache.get("key",probe),2);cache.invalidate()
        self.assertEqual(cache.get("key",probe),3)
        f=Fixture();current=[profile(gpu=True)]
        c=hb.Controller(Path("."),policy("cuda"),profile_probe=lambda _:current[0],runner_factory=f.factory)
        c.run(k.Task(0,1,1,1,5))
        current[0]=replace(current[0],nvidia_devices=(replace(current[0].nvidia_devices[0],driver="551.1"),))
        c.run(k.Task(0,1,1,1,5))
        self.assertEqual(sum(x==("run","cuda",hb.SMOKE.n) for x in f.calls),2)

    def test_evidence_tamper(self):
        r,_,_=self.run_fixture(profile(gpu=True),policy("cuda"))
        for mutate in (
            lambda d:d["attempts"][0]["outputs"].__setitem__(0,True),
            lambda d:d["attempts"][0]["telemetry"].__setitem__("wall_ns",True),
            lambda d:d["attempts"][0]["telemetry"]["device_metrics"].__setitem__("allocated_bytes",1),
            lambda d:d["attempts"][0].__setitem__("image",CPP),
            lambda d:d["capabilities"]["cuda"].__setitem__("permission",False),
            lambda d:d["capabilities"]["cuda"].__setitem__("smoke_evidence",None),
            lambda d:d["selection"].__setitem__("backend","cpu"),
            lambda d:d["policy"].__setitem__("cuda_device",OTHER),
            lambda d:d["profile"].__setitem__("effective_cpus",99),
            lambda d:d.__setitem__("oracle_sha256","0"*64),
        ):
            d=copy.deepcopy(r);mutate(d);self.assertFalse(he.verify_record(d))
        for raw in (b'{"x":1,"x":2}',b'NaN',b'{"x":Infinity}',b'\xff'):
            with self.assertRaises(hb.WorkerFailure):hb._json(raw)

    def test_container_arguments_isolation(self):
        import subprocess
        runner=hb.Isolated(IMAGE,UUID)
        with patch.object(runner.docker,"_env",return_value={"PATH":"/usr/bin:/bin"}),patch.object(hb,"bounded_run",return_value=subprocess.CompletedProcess([],0,b"ok",b"")) as call:
            runner._invoke("nvcc",["--version"])
            cmd=call.call_args.args[0]
            self.assertEqual(cmd[cmd.index("--gpus")+1],"device="+UUID)
            self.assertIn("--network=none",cmd);self.assertIn("--read-only",cmd)
            self.assertIn("--cap-drop=ALL",cmd);self.assertIn("--pull=never",cmd)
            self.assertIn("--user=65534:65534",cmd)
            self.assertNotIn("--privileged",cmd);self.assertNotIn("all",cmd)
        runner=hb.Isolated(CPP)
        with patch.object(runner.docker,"_env",return_value={}),patch.object(hb,"bounded_run",return_value=subprocess.CompletedProcess([],0,b"ok",b"")) as call:
            runner._invoke("g++",["--version"])
            self.assertNotIn("--gpus",call.call_args.args[0])


class FrontierTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def engine(self,name="home",**kw):
        cfg=Config(home=self.root/name,open_ended=True,hardware_adaptive=kw.pop("hardware_adaptive",True),
            enable_coding=False,max_experiments=kw.pop("max_experiments",None),
            daily_experiment_limit=100,**kw)
        return Autogenesis(cfg)
    def only_o(self):
        return Portfolio("only_o",(Rule("modular_permutation",1,1),),False,"fair_v1")
    def test_config_compatibility_and_quota(self):
        with self.assertRaises(ValueError):Config(home=self.root,hardware_adaptive=True)
        with self.assertRaises(ValueError):Config(home=self.root,backend_policy="cuda")
        e=self.engine("legacy",hardware_adaptive=False,max_experiments=4)
        try:
            for _ in range(10):
                if e.frontier.step(supervised=False) is None:break
            self.assertFalse(he.page(e.store)["rows"])
        finally:e.close()
        e=self.engine("quota",portfolio=self.only_o(),max_experiments=1)
        try:
            self.assertEqual(e.frontier.step(supervised=False),"verified")
            self.assertEqual(e.store.budget_count(),1)
            self.assertEqual(e.store.budget_family_counts(),{"modular_permutation":1})
            self.assertIsNone(e.frontier.claim())
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_fenced_policy_and_atomic_completion(self):
        e=self.engine(portfolio=self.only_o())
        try:
            w=e.frontier.claim();self.assertEqual(w.candidate.space.name,he.SPACE)
            cp,done=advance(w)
            with self.assertRaises(ValueError):e.frontier.complete(w,cp,done)
            r=e.frontier.hardware_controller.run(k.task_for(w.candidate.rank))
            self.assertTrue(he.verify_record(r))
            wrong=hb.Controller(self.root,hb.Policy("cpu")).run(k.task_for(w.candidate.rank))
            with self.assertRaises(ValueError):e.frontier.complete(w,cp,done,hardware_result=wrong)
            original=he.seal
            def fail(*args):
                original(*args);raise RuntimeError("after journal")
            with patch.object(he,"seal",side_effect=fail):
                with self.assertRaises(RuntimeError):e.frontier.complete(w,cp,done,hardware_result=r)
            self.assertIsNone(he.existing(e.store,w.fence))
            self.assertEqual(e.frontier.complete(w,cp,done,hardware_result=r),"verified")
            self.assertEqual(e.frontier.complete(w,cp,done,hardware_result=r),"duplicate")
            conflicting=copy.deepcopy(r);conflicting["attempts"][0]["telemetry"]["wall_ns"]+=1
            with self.assertRaises(RuntimeError):e.frontier.complete(w,cp,done,hardware_result=conflicting)
            self.assertTrue(e.store.audit()[0],e.store.audit())
            e.store.db.execute("DELETE FROM events WHERE type=?",(he.EVENT,))
            self.assertFalse(he.audit(e.store)[0]);e.store.db.rollback()
        finally:e.close()
        snap=archive_habitat(self.root/"home",self.root/"snapshot")
        self.assertTrue(verify_snapshot(snap)[0])
        restore_snapshot(snap,self.root/"restored")
        e=self.engine("restored",portfolio=self.only_o())
        try:self.assertTrue(e.store.audit()[0]);self.assertEqual(len(he.page(e.store)["rows"]),1)
        finally:e.close()

    def test_explicit_blocked_does_not_expand_queue_or_bypass(self):
        e=self.engine(portfolio=self.only_o(),backend_policy="cuda")
        try:
            self.assertEqual(e.frontier.step(supervised=False),"capability-unavailable")
            self.assertIsNone(e.frontier.claim())
            self.assertEqual(e.store.budget_count(),1)
            self.assertEqual(he.page(e.store)["rows"][0]["record"]["attempts"],[])
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()
        e=self.engine(portfolio=self.only_o(),hardware_adaptive=False)
        try:
            self.assertIsNone(e.frontier.claim())
            self.assertEqual(e.store.budget_count(),1)
        finally:e.close()

    def test_lease_recovery_rechecks_authority(self):
        e=self.engine(portfolio=self.only_o(),backend_policy="cuda")
        w=e.frontier.claim();e.close()
        e=self.engine(portfolio=self.only_o(),backend_policy="cpu")
        try:
            self.assertEqual(e.frontier.step(supervised=False),"verified")
            row=he.page(e.store)["rows"][0]
            self.assertGreater(row["fence"],w.fence)
            self.assertEqual(row["record"]["policy"]["mode"],"cpu")
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()


if __name__=="__main__":unittest.main()
