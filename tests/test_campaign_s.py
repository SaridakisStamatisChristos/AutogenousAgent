"""S1-S5: real processes, authenticated transport, independent receipts, faults."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
import json
import os
import shutil
import signal
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from autogenesis import distributed as d, distributed_protocol as p
from autogenesis.distributed_worker import Worker, serve
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier_spaces import SearchSpace, Checkpoint, WorkSlice, advance, check
from autogenesis.frontier_worker import execute_bounded
from autogenesis.hardware_backend import Policy
from autogenesis.hardware_profile import MachineProfile, Device
from autogenesis.hardware_kernels import task_for, oracle
from autogenesis.hardware_evidence import verify_record
from autogenesis.store import Store
from autogenesis.portfolio import set_pause
from autogenesis.habitat import archive_habitat, verify_snapshot
from autogenesis.operations import restore_snapshot

MIB=1024**2


def profile(cpus=2, memory=1024*MIB, gpu=False):
    devices=(Device("GPU-01234567-0123-0123-0123-0123456789ab","550.1",8*1024*MIB,6*1024*MIB),) if gpu else ()
    return MachineProfile(1,time.time_ns(),"x86_64","Linux",cpus,cpus,cpus,memory,memory,
                          8*1024*MIB,(),"observed" if gpu else "not-observed",devices,
                          "not-observed","unavailable",("test-fixture",))


def cfg(home, **kwargs):
    return Config(home=home,open_ended=True,enable_coding=False,interval_seconds=0,
                  max_experiments=None,daily_experiment_limit=5000,**kwargs)


def work(space="graph", rank=13, fence=1):
    candidate=SearchSpace(space).candidate(rank)
    return WorkSlice(1,candidate,Checkpoint.initial(candidate),fence,"fair")


def records(store, kind):
    return [json.loads(r[0]) for r in store.db.execute("SELECT data_json FROM events WHERE type=? ORDER BY seq",(kind,))]


def openssl(*args):
    subprocess.run(["openssl",*map(str,args)],check=True,stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL,timeout=20)


def pin(path):
    return sha256(ssl.PEM_cert_to_DER_cert(Path(path).read_text())).hexdigest()


def credentials(root):
    root.mkdir()
    openssl("req","-x509","-newkey","rsa:2048","-nodes","-days","2","-subj","/CN=S test CA",
            "-addext","basicConstraints=critical,CA:TRUE,pathlen:0",
            "-addext","keyUsage=critical,keyCertSign,cRLSign",
            "-addext","subjectKeyIdentifier=hash",
            "-keyout",root/"ca.key","-out",root/"ca.pem")
    for name,purpose in (("coordinator","clientAuth"),("worker","serverAuth"),("intruder","clientAuth")):
        openssl("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN="+name,
                "-keyout",root/(name+".key"),"-out",root/(name+".csr"))
        ext=root/(name+".ext")
        ext.write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
                       "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\nextendedKeyUsage="+purpose+"\nsubjectAltName=IP:127.0.0.1\n")
        openssl("x509","-req","-in",root/(name+".csr"),"-CA",root/"ca.pem","-CAkey",root/"ca.key",
                "-CAcreateserial","-days","2","-extfile",ext,"-out",root/(name+".pem"))
    return root


@contextmanager
def worker_server(root, creds, *, policy=None, worker_type=Worker):
    stop=threading.Event()
    with socket.create_server(("127.0.0.1",0),backlog=4) as listener:
        endpoint=p.Endpoint("node-a","127.0.0.1",listener.getsockname()[1],pin(creds/"worker.pem"),policy is not None)
        context=p.server_context(creds/"ca.pem",creds/"worker.pem",creds/"worker.key")
        worker=worker_type(endpoint.worker,root,policy)
        thread=threading.Thread(target=serve,args=(listener,worker,context,pin(creds/"coordinator.pem")),
                                kwargs={"stop":stop},daemon=True)
        thread.start()
        try:
            yield endpoint
        finally:
            stop.set();thread.join(8)
            if thread.is_alive():raise RuntimeError("test worker did not drain")


class ProtocolTests(unittest.TestCase):
    def test_strict_wire_and_reordering(self):
        w=work(); req=p.request("node-a",w)
        self.assertEqual(p.validate_request(p.decode(p.encode(req)),"node-a"),w)
        cp,done=advance(w)
        result={"checkpoint":asdict(cp),"done":done}
        reply=p.response(req,result)
        self.assertEqual(p.result_from(w,p.unwrap(req,reply)),(cp,done))
        for bad in (dict(req,release="2.6.0"),dict(req,worker="other"),dict(req,version=True),
                    dict(req,work=dict(req["work"],path="/tmp/anything")),
                    dict(req,work=dict(req["work"],fuel=True)),
                    dict(req,policy={"shell":"not permitted"})):
            with self.assertRaises((ValueError,TypeError)):
                p.validate_request(bad,"node-a")
        for bad in (dict(reply,request="0"*64),dict(reply,worker="other"),dict(reply,release="2.6.0")):
            with self.assertRaises(ValueError):p.unwrap(req,bad)
        with self.assertRaises(ValueError):p.unwrap(p.request("node-a",work(fence=2)),reply)
        for raw in (b'{"x":1,"x":1}',b'{"x":NaN}',b' '* (p.MAX_FRAME+1),b'{"x": 1}'):
            with self.assertRaises((ValueError,UnicodeError)):p.decode(raw)
        for bad in (True,0,9):
            with self.assertRaises(ValueError):Config(home=Path("unused"),open_ended=True,distributed_workers=bad)
        with self.assertRaises(ValueError):Config(home=Path("unused"),distributed_workers=2)
        with self.assertRaises(ValueError):Config(home=Path("unused"),open_ended=True,distributed_config=Path("unused/secret.json"))
        with self.assertRaises(ValueError):p.Endpoint("node-a","example.org",443,"0"*64)
        with self.assertRaises(ValueError):p.Endpoint("local-forged","127.0.0.1",443,"0"*64)

    def test_bounded_frame_timeout_and_truncation(self):
        a,b=socket.socketpair()
        with a,b:
            b.sendall((p.MAX_FRAME+1).to_bytes(4,"big"))
            with self.assertRaises(ValueError):p.receive(a,time.monotonic()+1)
        a,b=socket.socketpair()
        with a,b:
            b.sendall((20).to_bytes(4,"big")+b"{}")
            b.shutdown(socket.SHUT_WR)
            with self.assertRaises(EOFError):p.receive(a,time.monotonic()+1)
        a,b=socket.socketpair()
        with a,b:
            with self.assertRaises(TimeoutError):p.receive(a,time.monotonic()+.05)

    def test_hardware_permissions_and_fair_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)/"habitat"
            device=profile(gpu=True).nvidia_devices[0].uuid
            e=Autogenesis(cfg(home,distributed_workers=2,hardware_adaptive=True,backend_policy="cuda",
                               allow_cuda=True,cuda_device=device,cuda_image="sha256:"+"a"*64))
            try:
                co=e.distributed;pol=e.frontier.hardware_controller.policy
                no_gpu=p.Endpoint("cpu","127.0.0.1",1234,"1"*64,True)
                gpu=p.Endpoint("gpu","127.0.0.1",1235,"2"*64,True)
                unapproved=replace(gpu,worker="unapproved",hardware=False,pin="3"*64)
                slots=[("cpu",no_gpu,profile(),pol,1),("gpu",gpu,profile(gpu=True),pol,2),
                       ("unapproved",unapproved,profile(gpu=True),pol,1)]
                self.assertEqual(co.choose(work("o_modular"),slots,set())[0],"gpu")
                self.assertIsNone(co.choose(work("o_modular"),[slots[0],slots[2]],set()))
                self.assertIsNone(co.choose(work("o_modular"),[("gpu",gpu,profile(gpu=True),Policy(),1)],set()))
                seen={co.choose(work(),slots,set())[0] for _ in range(12)}
                self.assertEqual(seen,{"cpu","gpu","unapproved"})
                self.assertEqual(d.local_slots(profile(cpus=8,memory=192*MIB),8,128*MIB),2)
                self.assertEqual(d.local_slots(profile(cpus=1),8,128*MIB),1)
                self.assertEqual(d.local_slots(profile(memory=32*MIB),8,128*MIB),0)
            finally:e.close()


class PersistenceTests(unittest.TestCase):
    def test_actual_coordinator_two_processes_oracle_and_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);home=root/"habitat"
            e=Autogenesis(cfg(home,distributed_workers=2))
            try:
                # A declared two-slot hardware fixture; the subprocesses themselves are real.
                with patch("autogenesis.distributed.inspect",return_value=profile()):
                    states=e.distributed.batch()
                    self.assertEqual(len(states),2)
                    for _ in range(8):e.distributed.batch()
                returns=records(e.store,d.RETURN)
                self.assertGreaterEqual(len(returns),16)
                self.assertEqual(len({r["local_pid"] for r in returns[:2]}),2)
                self.assertTrue(all(r["local_pid"] and r["local_pid"]!=os.getpid() for r in returns))
                for r in e.store.db.execute("SELECT payload FROM m_receipts"):
                    body=json.loads(r[0]);w=p.work_from(body["work"])
                    self.assertIsNone(body["failure"])
                    self.assertTrue(check(w,Checkpoint(**body["checkpoint"]),body["done"]))
                self.assertTrue(e.store.audit()[0],e.store.audit())
                before=len(returns)
                set_pause(home,True)
                self.assertEqual(e.distributed.batch(),[])
                set_pause(home,False)
            finally:e.close()
            snapshot=archive_habitat(home,root/"snap")
            self.assertTrue(verify_snapshot(snapshot)[0])
            restored=restore_snapshot(snapshot,root/"restored")
            with closing(Store(restored/"state.sqlite3")) as store:
                self.assertTrue(store.audit()[0],store.audit())
                self.assertEqual(d.status(store)["returns"],before)
                self.assertEqual(d.status(store,limit=1)["records"][0]["type"],d.DISPATCH)

    def test_duplicate_wrong_worker_corruption_and_expiration(self):
        with tempfile.TemporaryDirectory() as temp:
            e=Autogenesis(cfg(Path(temp)/"habitat",distributed_workers=2))
            try:
                co=e.distributed
                now=[1000.0];e.frontier.clock=lambda:now[0]
                slot=("local-0",None,profile(),None,0)
                with e.store.atomic():
                    w=e.frontier.claim();co.dispatch(w,slot)
                with self.assertRaises(RuntimeError):
                    co.commit(w,("local-1",None,profile(),None,0),advance(w),1)
                result=advance(w)
                self.assertIn(co.commit(w,slot,result,1),("ready","verified"))
                self.assertEqual(co.commit(w,slot,result,2),"duplicate")
                with self.assertRaises(RuntimeError):co.commit(w,slot,"unknown",1)
                with e.store.atomic():
                    w=e.frontier.claim();co.dispatch(w,slot)
                cp,done=advance(w)
                bad=replace(cp,value=cp.value+1)
                self.assertEqual(co.commit(w,slot,(bad,done),1),"refuted")
                with e.store.atomic():
                    w=e.frontier.claim();co.dispatch(w,slot)
                now[0]+=31
                self.assertEqual(co.commit(w,slot,advance(w),1),"interrupted")
                self.assertIsNone(e.store.db.execute("SELECT 1 FROM m_receipts WHERE fence=?",(w.fence,)).fetchone())
                self.assertEqual(records(e.store,d.RETURN)[-1]["reason"],"stale-or-expired")
                self.assertTrue(e.store.audit()[0],e.store.audit())
                # A correctly hash-chained but detached event still fails semantic audit.
                e.store.event(e.store.latest_tick()+1,d.RETURN,{"fence":999999})
                self.assertFalse(e.store.audit()[0])
            finally:e.close()

    @unittest.skipUnless(os.name=="posix","POSIX signal test")
    def test_actual_killed_worker(self):
        killed=[]
        def kill(pid):
            killed.append(pid);os.kill(pid,signal.SIGKILL)
        self.assertEqual(execute_bounded(work(),observer=kill),"unknown")
        self.assertEqual(len(killed),1)

    def test_central_quota_race(self):
        with tempfile.TemporaryDirectory() as temp:
            db=Path(temp)/"state.sqlite3"
            with closing(Store(db)):pass
            barrier=threading.Barrier(6)
            def reserve(_):
                with closing(Store(db)) as store:
                    barrier.wait(timeout=10)
                    return store.reserve_inference(provider="gemini",model="test-only",now=1700000000,
                        day_bucket="2023-11-14",reserved_tokens=1,day_limit=2,minute_limit=2,
                        day_token_limit=2,minute_token_limit=2)
            with ThreadPoolExecutor(max_workers=6) as pool:
                results=list(pool.map(reserve,range(6)))
            self.assertEqual(sum(r[0] is not None for r in results),2)
            with closing(Store(db)) as store:
                self.assertEqual(store.db.execute("SELECT COUNT(*) FROM inference_attempts").fetchone()[0],2)


@unittest.skipUnless(shutil.which("openssl"),"OpenSSL required for the TLS fixture")
class TLSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.temp.name)
        cls.creds=credentials(cls.root/"tls")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def context(self,name="coordinator"):
        return p.client_context(self.creds/"ca.pem",self.creds/(name+".pem"),self.creds/(name+".key"))

    def test_real_mutual_tls_worker_and_coordinator_routing(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            with worker_server(root,self.creds) as node:
                context=self.context()
                w=work()
                req=p.request(node.worker,w)
                result=p.result_from(w,p.rpc(context,node,req,15))
                self.assertTrue(check(w,*result))
                with self.assertRaises((OSError,EOFError,ValueError)):
                    p.rpc(context,replace(node,pin="0"*64),req,5)
                with self.assertRaises((OSError,EOFError,ValueError)):
                    p.rpc(self.context("intruder"),node,req,5)
                with self.assertRaises((OSError,EOFError,ValueError)):
                    p.rpc(context,node,dict(req,release="2.6.0"),5)
                config=root/"workers.json"
                config.write_text(json.dumps({"version":1,"ca":str(self.creds/"ca.pem"),
                    "cert":str(self.creds/"coordinator.pem"),"key":str(self.creds/"coordinator.key"),
                    "workers":[asdict(node)]}))
                e=Autogenesis(cfg(root/"habitat",distributed_workers=2,distributed_config=config))
                try:
                    with patch("autogenesis.distributed.inspect",return_value=profile()):
                        for _ in range(4):e.distributed.batch()
                        self.assertTrue(any(x["transport"]=="mtls" for x in records(e.store,d.DISPATCH)))
                        self.assertTrue(e.store.audit()[0],e.store.audit())
                        count=sum(x["transport"]=="mtls" for x in records(e.store,d.DISPATCH))
                        # Revocation by atomically replacing operator inventory.
                        obj=json.loads(config.read_text());obj["workers"]=[];config.write_text(json.dumps(obj))
                        e.distributed.batch()
                        self.assertEqual(sum(x["transport"]=="mtls" for x in records(e.store,d.DISPATCH)),count)
                finally:e.close()

    def test_remote_hardware_cpu_and_partition(self):
        class Disconnect(Worker):
            def handle(self,request):
                if request["kind"]=="work":raise OSError("fixture connection lost")
                return super().handle(request)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);pol=Policy(mode="cpu",max_workers=1)
            with worker_server(root,self.creds,policy=pol) as node:
                w=work("o_modular",0)
                result=d.run_remote(self.context(),node,w,asdict(pol))
                self.assertIsInstance(result,dict)
                self.assertTrue(verify_record(result,task_for(0)))
                self.assertEqual(result["state"],"verified")
                self.assertEqual(result["attempts"][0]["outputs"],oracle(task_for(0)))
                self.assertEqual(d.run_remote(self.context(),node,w,asdict(Policy(mode="cpu",max_workers=2))),
                                 "capability-unavailable")
            with worker_server(root,self.creds,worker_type=Disconnect) as node:
                self.assertEqual(d.run_remote(self.context(),node,work(),None),"unknown")


if __name__=="__main__":
    unittest.main()
