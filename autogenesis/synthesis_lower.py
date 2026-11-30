"""N4: reviewed deterministic lowerings for the integer task subset.

The complete IR reference interpreter supports rationals and finite maps as
well. Backend compilation is explicitly restricted to the supported subset;
unsupported programs are not silently reinterpreted. Generated source is
data until an operator invokes the isolated compiler adapter.
"""
from . import synthesis_ir as ir

ABI="autogenesis.synthesis.lower.v1"
SUPPORTED=frozenset(("i","v","b","array","if","let","fold","recur",
    "add","sub","mul","div","mod","min","max","lt","le","gt","ge","eq","ne",
    "and","or","not","len","get","append","set","swap","pair","fst","snd",
    "order","edge","bit","pow2"))
FLAGS=("-std=c++17","-O2","-Wall","-Wextra","-Wno-unused-parameter","-Wno-unused-variable","-pedantic-errors")
# __int128 is intentionally avoided: checked operations use the 60-bit range
# and preconditions before multiplication, so standard C++17 is sufficient.
PY_RUNTIME='''import json
from pathlib import Path
LIMIT=(1<<60)-1
fuel=0
def tick():
    global fuel
    fuel-=1
    if fuel<0: raise ValueError("fuel")
def chk(x):
    if type(x) is not int or not -LIMIT<=x<=LIMIT: raise ValueError("integer")
    return x
def pos(a,i):
    if not 0<=i<len(a): raise ValueError("index")
    return i
def f_add(a,b): return chk(a+b)
def f_sub(a,b): return chk(a-b)
def f_mul(a,b): return chk(a*b)
def f_div(a,b):
    if b<=0: raise ValueError("divisor")
    return chk(a//b)
def f_mod(a,b):
    if b<=0: raise ValueError("divisor")
    return chk(a%b)
def f_min(a,b): return min(a,b)
def f_max(a,b): return max(a,b)
def f_lt(a,b): return a<b
def f_le(a,b): return a<=b
def f_gt(a,b): return a>b
def f_ge(a,b): return a>=b
def f_eq(a,b): return a==b
def f_ne(a,b): return a!=b
def f_and(a,b): return a and b
def f_or(a,b): return a or b
def f_not(a): return not a
def f_len(a): return chk(len(a))
def f_order(a): return chk(len(a))
def f_get(a,i): return a[pos(a,i)]
def f_append(a,x):
    if len(a)>=32: raise ValueError("items")
    return (*a,x)
def f_set(a,i,x):
    z=list(a); z[pos(z,i)]=x; return tuple(z)
def f_swap(a,i,j):
    z=list(a);i=pos(z,i);j=pos(z,j);z[i],z[j]=z[j],z[i];return tuple(z)
def f_pair(a,b): return (a,b)
def f_fst(a): return a[0]
def f_snd(a): return a[1]
def f_edge(g,i,j): return bool(g[pos(g,i)][pos(g,j)])
def f_bit(a,b):
    if a<0 or not 0<=b<60: raise ValueError("bit")
    return bool((a>>b)&1)
def f_pow2(a):
    if not 0<=a<60: raise ValueError("shift")
    return chk(1<<a)
def fold(n,acc,fn,recursive):
    if not 0<=n<=4096: raise ValueError("loop")
    if recursive:
        remaining=n
        while remaining:
            tick();acc=fn(n-remaining,acc);remaining-=1
    else:
        for i in range(n):
            tick();acc=fn(i,acc)
    return acc
'''

CPP_RUNTIME='''#include <algorithm>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <utility>
#include <vector>
#include <fstream>
using I=std::int64_t;
using A=std::vector<I>;
using G=std::vector<A>;
using P=std::pair<I,I>;
constexpr I LIM=(I(1)<<60)-1;
I fuel=0;
void tick(){if(--fuel<0)throw std::runtime_error("fuel");}
I chk(I x){if(x < -LIM || x > LIM)throw std::runtime_error("integer");return x;}
std::size_t pos(const A& a,I i){if(i<0 || static_cast<std::uint64_t>(i)>=a.size())throw std::runtime_error("index");return static_cast<std::size_t>(i);}
I f_add(I a,I b){return chk(a+b);} // sum of two 60-bit magnitudes fits int64
I f_sub(I a,I b){return chk(a-b);}
I f_mul(I a,I b){
    I x=a<0?-a:a,y=b<0?-b:b;
    if(y && x>LIM/y)throw std::runtime_error("multiply");
    return chk(a*b);
}
I f_div(I a,I b){if(b<=0)throw std::runtime_error("divisor");return chk(a/b-(a%b<0?1:0));}
I f_mod(I a,I b){if(b<=0)throw std::runtime_error("divisor");I r=a%b;return r<0?r+b:r;}
I f_min(I a,I b){return std::min(a,b);}
I f_max(I a,I b){return std::max(a,b);}
bool f_lt(I a,I b){return a<b;}
bool f_le(I a,I b){return a<=b;}
bool f_gt(I a,I b){return a>b;}
bool f_ge(I a,I b){return a>=b;}
bool f_eq(I a,I b){return a==b;}
bool f_ne(I a,I b){return a!=b;}
bool f_and(bool a,bool b){return a&&b;}
bool f_or(bool a,bool b){return a||b;}
bool f_not(bool a){return !a;}
I f_len(const A&a){return I(a.size());}
I f_order(const G&a){return I(a.size());}
I f_get(const A&a,I i){return a[pos(a,i)];}
A f_append(A a,I v){if(a.size()>=32)throw std::runtime_error("items");a.push_back(v);return a;}
A f_set(A a,I i,I v){a[pos(a,i)]=v;return a;}
A f_swap(A a,I i,I j){std::swap(a[pos(a,i)],a[pos(a,j)]);return a;}
P f_pair(I a,I b){return {a,b};}
I f_fst(P a){return a.first;}
I f_snd(P a){return a.second;}
bool f_edge(const G&g,I i,I j){if(i<0||static_cast<std::uint64_t>(i)>=g.size())throw std::runtime_error("vertex");return bool(g[static_cast<std::size_t>(i)][pos(g[static_cast<std::size_t>(i)],j)]);}
bool f_bit(I a,I b){if(a<0||b<0||b>=60)throw std::runtime_error("bit");return bool((a>>b)&1);}
I f_pow2(I a){if(a<0||a>=60)throw std::runtime_error("shift");return chk(I(1)<<a);}
template<class T,class F>T fold(I n,T acc,F fn,bool recursive){
    if(n<0||n>4096)throw std::runtime_error("loop");
    if(recursive){I remaining=n;while(remaining){tick();acc=fn(n-remaining,acc);--remaining;}}
    else{for(I i=0;i<n;++i){tick();acc=fn(i,acc);}}
    return acc;
}
I read_i(std::istream& s){I x;if(!(s>>x))throw std::runtime_error("input");return chk(x);}
A read_a(std::istream& s){I n=read_i(s);if(n<0||n>32)throw std::runtime_error("size");A a;for(I i=0;i<n;++i)a.push_back(read_i(s));return a;}
G read_g(std::istream& s){
    I n=read_i(s);if(n<0||n>32)throw std::runtime_error("size");
    G g;for(I i=0;i<n;++i){A row;for(I j=0;j<n;++j){I x=read_i(s);if(x<0||x>1||(i==j&&x))throw std::runtime_error("edge");row.push_back(x);}g.push_back(row);}return g;
}
void output(I x){std::cout<<x;}
void output(const A&a){std::cout<<"[";bool first=true;for(I x:a){if(!first)std::cout<<",";first=false;std::cout<<x;}std::cout<<"]";}
'''


def _emit(node,n,lang):
    op=node[0]
    if op not in SUPPORTED:raise ValueError("unsupported lowering operator: "+op)
    emit=lambda x:_emit(x,n,lang)
    cpp=lang=="cpp"
    if op=="v":raw=f"v{node[1]}"
    elif op=="i":raw=f"I({node[1]})" if cpp else str(node[1])
    elif op=="b":raw=("true" if node[1] else "false") if cpp else str(node[1])
    elif op=="array":
        values=",".join(emit(x) for x in node[1:])
        raw=("A{"+values+"}") if cpp else ("("+values+("," if len(node)>1 else "")+")")
    elif op=="if":
        c,a,b=map(emit,node[1:])
        raw=f"({c}?{a}:{b})" if cpp else f"({a} if {c} else {b})"
    elif op=="let":
        a=emit(node[1]);body=_emit(node[2],n+1,lang)
        raw=(f"([&](){{auto v{n}={a};return {body};}}())" if cpp else
             f"(lambda v{n}:{body})({a})")
    elif op in ("fold","recur"):
        count,acc=emit(node[1]),emit(node[2]);body=_emit(node[3],n+2,lang)
        if cpp:
            raw=f"fold({count},{acc},[&](I v{n},auto v{n+1}){{return {body};}},{str(op=='recur').lower()})"
        else:
            raw=f"fold({count},{acc},lambda v{n},v{n+1}:{body},{op=='recur'})"
    else:
        raw="f_"+op+"("+",".join(emit(x) for x in node[1:])+")"
    # Every evaluated node consumes one unit, including literals and variable
    # references. Lazy branches retain identical fuel semantics.
    return "(tick(),"+raw+")" if cpp else "(tick(),"+raw+")[1]"


def lower(program,lang):
    ir.validate(program)
    if lang not in ("python","cpp"):raise ValueError("unknown backend")
    domain=program["domain"];types,out=ir.DOMAINS[domain]
    code=_emit(program["body"],len(types),lang)
    if lang=="python":
        lines=["def solve(case):","    global fuel","    fuel=500000"]
        for i,t in enumerate(types):
            val=f"case[{i}]"
            if t=="a":val=f"tuple({val})"
            if t=="g":val=f"tuple(tuple(r) for r in {val})"
            lines.append(f"    v{i}={val}")
        lines.extend(["    return "+code,"","def main():",
            "    inputs=json.loads(Path('/work/cases.json').read_text(encoding='utf-8'))",
            "    out=[]","    for case in inputs:","        try: out.append(solve(case))",
            "        except (ValueError,ArithmeticError,IndexError): out.append(None)",
            "    print(json.dumps(out,separators=(',',':'),allow_nan=False))",
            "","if __name__=='__main__': main()"])
        return PY_RUNTIME+"\n"+"\n".join(lines)+"\n"
    type_map={"a":"A","i":"I","g":"G"}
    decl=",".join(type_map[t]+" v"+str(i) for i,t in enumerate(types))
    reads="".join(f"auto v{i}=read_{t}(input);" for i,t in enumerate(types))
    args=",".join(f"v{i}" for i in range(len(types)))
    return (CPP_RUNTIME+f"\n{type_map[out]} solve({decl}){{fuel=500000;return {code};}}\n"+
        "int main(){try{std::ifstream input(\"/work/cases.txt\");I n=read_i(input);if(n<0||n>64)throw std::runtime_error(\"cases\");std::cout<<\"[\";"
        "for(I i=0;i<n;++i){"+reads+"if(i)std::cout<<\",\";try{output(solve("+args+"));}"
        "catch(const std::exception&){std::cout<<\"null\";}}std::cout<<\"]\\n\";return 0;}"
        "catch(const std::exception&){return 2;}}\n")


def encode_inputs(domain,inputs):
    if type(inputs) is not list or not 1<=len(inputs)<=64:
        raise ValueError("backend batch bound")
    lines=[str(len(inputs))]
    for case in inputs:
        ir.case_values(domain,case)
        tokens=[]
        for t,x in zip(ir.DOMAINS[domain][0],case):
            if t=="i":tokens.append(x)
            elif t=="a":tokens.extend([len(x),*x])
            elif t=="g":tokens.extend([len(x),*(v for r in x for v in r)])
            else:raise ValueError("unsupported backend input type")
        lines.append(" ".join(map(str,tokens)))
    raw="\n".join(lines)+"\n"
    if len(raw)>60000:raise ValueError("input byte bound")
    return raw
