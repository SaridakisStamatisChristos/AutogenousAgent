"""O3/O4: reviewed exact modular predicate batch, ABI v1.

For every i in [start,start+n), count ((a*i+b) mod 65521) < threshold
in consecutive blocks of 1024. Inputs and outputs are bounded unsigned
integers. No candidate source, external code, or floating arithmetic.
"""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ABI="autogenesis.modular_blocks.v1"
MOD=65521
BLOCK=1024
MAX_N=262144
MAX_START=2**32-1


@dataclass(frozen=True)
class Task:
    start: int
    n: int
    a: int
    b: int
    threshold: int
    def __post_init__(self):
        if any(type(x) is not int for x in asdict(self).values()):raise ValueError("integer task fields required")
        if not (0<=self.start<=MAX_START and 1<=self.n<=MAX_N and self.start+self.n<=2**32
                and 0<=self.a<MOD and 0<=self.b<MOD and 0<=self.threshold<=MOD):
            raise ValueError("modular task outside reviewed bounds")


def task_for(rank):
    if type(rank) is not int or not 0<=rank<=2**63-3:raise ValueError("invalid rank")
    h=sha256(str(rank).encode("ascii")).digest()
    n=BLOCK << (rank%9)
    start=int.from_bytes(h[:4],"big")%(2**32-n+1)
    return Task(start,n,int.from_bytes(h[4:8],"big")%MOD,
                int.from_bytes(h[8:12],"big")%MOD,int.from_bytes(h[12:16],"big")%(MOD+1))


def oracle(t):
    # Independent direct integer formula, rather than the CPU recurrence.
    return [sum((t.a*i+t.b)%MOD<t.threshold
                for i in range(t.start+j,t.start+min(t.n,j+BLOCK)))
            for j in range(0,t.n,BLOCK)]


def scalar(t):
    v=(t.a*t.start+t.b)%MOD;out=[];count=0
    for i in range(t.n):
        count+=v<t.threshold
        v+=t.a
        if v>=MOD:v-=MOD
        if (i+1)%BLOCK==0 or i+1==t.n:
            out.append(count);count=0
    return out


def valid_output(t,out):
    return (type(out) is list and len(out)==(t.n+BLOCK-1)//BLOCK and
            all(type(x) is int and 0<=x<=min(BLOCK,t.n-i*BLOCK) for i,x in enumerate(out)))


def split(t,blocks):
    if type(blocks) is not int or not 1<=blocks<=MAX_N//BLOCK:raise ValueError("tile bound")
    size=blocks*BLOCK
    return [Task(t.start+i,min(size,t.n-i),t.a,t.b,t.threshold) for i in range(0,t.n,size)]


def _stdio():
    try:
        raw=sys.stdin.buffer.read(1025)
        if len(raw)>1024:raise ValueError("task input bound")
        t=Task(**json.loads(raw))
        print(json.dumps(scalar(t),separators=(",",":")))
    except (ValueError,TypeError,KeyError):raise SystemExit(2)


def _process(t):
    code="import sys; sys.path.insert(0,sys.argv[1]); from autogenesis.hardware_kernels import _stdio; _stdio()"
    env={"PATH":os.defpath}
    if os.name=="nt" and "SYSTEMROOT" in os.environ:env["SYSTEMROOT"]=os.environ["SYSTEMROOT"]
    p=subprocess.run([sys.executable,"-I","-c",code,str(Path(__file__).resolve().parent.parent)],
        input=json.dumps(asdict(t)).encode("ascii"),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
        timeout=8,env=env,check=False)
    if p.returncode or len(p.stdout)>8192:raise RuntimeError("trusted CPU worker failed")
    out=json.loads(p.stdout)
    if not valid_output(t,out):raise RuntimeError("trusted CPU worker malformed")
    return out


def cpu(t,workers=1,tile_blocks=256):
    if type(workers) is not int or not 1<=workers<=4:raise ValueError("worker count")
    tiles=split(t,tile_blocks)
    if workers==1:return [x for tile in tiles for x in scalar(tile)]
    # Threads supervise a bounded fan-out of independent trusted subprocesses.
    # The generated-program sandbox is not involved and is never bypassed.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return [x for out in pool.map(_process,tiles) for x in out]


CPP_SOURCE=r'''#include <cstdint>
#include <fstream>
#include <iostream>
int main(){
  std::ifstream in("/work/task.txt");
  uint64_t start,n,a,b,threshold;
  if(!(in>>start>>n>>a>>b>>threshold)||n<1||n>262144||start>4294967295ULL||
     n>4294967296ULL-start||a>=65521||b>=65521||threshold>65521)return 2;
  uint64_t v=(a*start+b)%65521,count=0;
  std::cout<<"[";
  for(uint64_t j=0;j<n;++j){
    count+=(v<threshold);v+=a;if(v>=65521)v-=65521;
    if((j+1)%1024==0||j+1==n){if(j>=1024)std::cout<<",";std::cout<<count;count=0;}
  }
  std::cout<<"]\n";
}
'''

CUDA_SOURCE=r'''#include <cuda_runtime.h>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#define CHECK(x) do {cudaError_t e=(x);if(e!=cudaSuccess){std::cerr<<cudaGetErrorString(e)<<"\n";return 3;}}while(0)
struct Params {uint64_t start,n,a,b,threshold;};
__global__ void blocks(const Params* p,unsigned* out){
  __shared__ unsigned local[256];
  unsigned tid=threadIdx.x, count=0;
  uint64_t base=uint64_t(blockIdx.x)*1024;
  for(unsigned k=tid;k<1024;k+=256){
    uint64_t j=base+k;
    if(j<p->n)count+=((p->a*(p->start+j)+p->b)%65521)<p->threshold;
  }
  local[tid]=count;__syncthreads();
  for(unsigned stride=128;stride;stride/=2){
    if(tid<stride)local[tid]+=local[tid+stride];__syncthreads();
  }
  if(tid==0)out[blockIdx.x]=local[0];
}
int main(){
  Params p;std::ifstream in("/work/task.txt");
  if(!(in>>p.start>>p.n>>p.a>>p.b>>p.threshold)||p.n<1||p.n>262144||
     p.start>4294967295ULL||p.n>4294967296ULL-p.start||p.a>=65521||p.b>=65521||p.threshold>65521)return 2;
  int devices=0,driver=0,runtime=0;size_t free_mem=0,total_mem=0;
  CHECK(cudaGetDeviceCount(&devices));if(devices!=1)return 4;
  CHECK(cudaSetDevice(0));CHECK(cudaDriverGetVersion(&driver));CHECK(cudaRuntimeGetVersion(&runtime));
  cudaDeviceProp prop;CHECK(cudaGetDeviceProperties(&prop,0));
  const char* hex="0123456789abcdef";std::string uuid="GPU-";
  for(int i=0;i<16;++i){if(i==4||i==6||i==8||i==10)uuid+='-';unsigned c=static_cast<unsigned char>(prop.uuid.bytes[i]);uuid+=hex[c>>4];uuid+=hex[c&15];}
  CHECK(cudaMemGetInfo(&free_mem,&total_mem));
  unsigned nblocks=(p.n+1023)/1024;size_t bytes=nblocks*sizeof(unsigned);
  if(free_mem<64ULL*1024*1024+bytes+sizeof(Params))return 5;
  Params* dp=nullptr;unsigned* dout=nullptr;
  CHECK(cudaMalloc((void**)&dp,sizeof(Params)));CHECK(cudaMalloc((void**)&dout,bytes));
  cudaEvent_t a,b;CHECK(cudaEventCreate(&a));CHECK(cudaEventCreate(&b));
  float h2d=0,kernel=0,d2h=0;
  CHECK(cudaEventRecord(a));CHECK(cudaMemcpy(dp,&p,sizeof(Params),cudaMemcpyHostToDevice));
  CHECK(cudaEventRecord(b));CHECK(cudaEventSynchronize(b));CHECK(cudaEventElapsedTime(&h2d,a,b));
  CHECK(cudaEventRecord(a));blocks<<<nblocks,256>>>(dp,dout);CHECK(cudaGetLastError());
  CHECK(cudaEventRecord(b));CHECK(cudaEventSynchronize(b));CHECK(cudaEventElapsedTime(&kernel,a,b));
  std::vector<unsigned> out(nblocks);
  CHECK(cudaEventRecord(a));CHECK(cudaMemcpy(out.data(),dout,bytes,cudaMemcpyDeviceToHost));
  CHECK(cudaEventRecord(b));CHECK(cudaEventSynchronize(b));CHECK(cudaEventElapsedTime(&d2h,a,b));
  CHECK(cudaEventDestroy(a));CHECK(cudaEventDestroy(b));CHECK(cudaFree(dp));CHECK(cudaFree(dout));
  std::cout<<"{\"outputs\":[";
  for(unsigned i=0;i<nblocks;++i){if(i)std::cout<<",";std::cout<<out[i];}
  std::cout<<"],\"uuid\":\""<<uuid<<"\",\"driver\":"<<driver<<",\"runtime\":"<<runtime<<",\"free_bytes\":"<<free_mem
           <<",\"total_bytes\":"<<total_mem<<",\"allocated_bytes\":"<<(bytes+sizeof(Params))
           <<",\"h2d_ms\":"<<h2d<<",\"kernel_ms\":"<<kernel<<",\"d2h_ms\":"<<d2h<<"}\n";
}
'''
