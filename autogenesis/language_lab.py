"""Finite language and information experiments on generated ASCII/UTF-8 fixtures."""
from collections import Counter, deque
from decimal import Decimal, localcontext
from itertools import product
from .science_common import draws, evidence, scaled, check_record

VOCAB=('alpha','beta','gamma','delta','epsilon','zeta','eta','theta')


def inputs(family,p):
    seed=p['seed'];n=p['length']
    if family=='edit_distance':
        return {'left':''.join('abc'[x] for x in draws(family,seed,'discovery',0,n,3)),
                'right':''.join('abc'[x] for x in draws(family,seed,'holdout',0,p['other_length'],3))}
    if family=='corpus_information':
        tokens=[VOCAB[i] for i in draws(family,seed,'discovery',0,n,p['alphabet'])]
        return {'text':' '.join(tokens),'encoding':'UTF-8','tokenizer':'ASCII whitespace; case sensitive'}
    strings=[]
    for i in range(8):
        word=''.join('ab'[v] for v in draws(family,seed,'discovery',i,n,2))
        strings.append(word)
    # Construct explicit positive and negative controls alongside generated inputs.
    strings+=['','ab','ba','aabb','abab','aaa','bbb']
    return {'strings':strings,'alphabet':'ab','encoding':'UTF-8','language':p['language']}


def dfa(word,lang):
    state=0
    for ch in word:
        if lang==0: state^=int(ch=='a')
        elif lang==1: state=(2*state+int(ch=='b'))%3
        else:
            state=((1 if ch=='a' else 0) if state!=2 else 2) if not (state==1 and ch=='b') else 2
    return state==0 if lang in (0,1) else state==2


def dfa_ref(word,lang):
    if lang==0: return word.count('a')%2==0
    if lang==1: return int(''.join('1' if c=='b' else '0' for c in word) or '0',2)%3==0
    return 'ab' in word


def grammar(word,lang):
    if lang==0:
        # S -> a S b | epsilon
        if not word: return True
        return len(word)>=2 and word[0]=='a' and word[-1]=='b' and grammar(word[1:-1],lang)
    if lang==1:
        # S -> a S b S | epsilon. Chart over substring boundaries.
        n=len(word);ok={(i,i) for i in range(n+1)}
        for width in range(2,n+1,2):
            for i in range(n-width+1):
                j=i+width
                if word[i]=='a' and any(word[k]=='b' and (i+1,k) in ok and (k+1,j) in ok for k in range(i+1,j,2)):
                    ok.add((i,j))
        return (0,n) in ok
    # S -> aSa | bSb | a | b | epsilon
    if len(word)<2: return True
    return word[0]==word[-1] and grammar(word[1:-1],lang)


def grammar_ref(word,lang):
    if lang==0: return len(word)%2==0 and word=='a'*(len(word)//2)+'b'*(len(word)//2)
    if lang==1:
        depth=0
        for c in word:
            depth+=1 if c=='a' else -1
            if depth<0: return False
        return depth==0
    return word==word[::-1]


def edit_distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):
            row.append(min(row[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
        prev=row
    return prev[-1]


def edit_ref(a,b):
    # Independent 0-1 shortest-path search on the edit alignment graph.
    q=deque([(0,0)]);dist={(0,0):0}
    while q:
        i,j=q.popleft()
        for u,v,cost in ((i+1,j,1),(i,j+1,1),(i+1,j+1,int(i<len(a) and j<len(b) and a[i]!=b[j]))):
            if u>len(a) or v>len(b): continue
            d=dist[(i,j)]+cost
            if d<dist.get((u,v),len(a)+len(b)+1):
                dist[(u,v)]=d
                (q.appendleft if cost==0 else q.append)((u,v))
    return dist[(len(a),len(b))]


def corpus(text,oracle=False):
    tokens=text.split();n=len(tokens)
    counts={t:tokens.count(t) for t in sorted(set(tokens))} if oracle else dict(sorted(Counter(tokens).items()))
    with localcontext() as ctx:
        ctx.prec=50
        log2=Decimal(2).ln()
        if not n: h=Decimal(0)
        elif oracle:
            h=(Decimal(n).ln()-sum(Decimal(c)*Decimal(c).ln() for c in counts.values())/n)/log2
        else:
            h=-sum((Decimal(c)/n)*(Decimal(c)/n).ln()/log2 for c in counts.values())
        entropy=round(h*1000000)
    return dict(token_count=n,vocabulary_size=len(counts),frequencies=counts,entropy_microbits=entropy)


def evaluate(family,p,oracle=False):
    d=inputs(family,p)
    if family in ('finite_automata','grammar_acceptance'):
        fn=(dfa_ref if oracle else dfa) if family=='finite_automata' else (grammar_ref if oracle else grammar)
        outcomes=[fn(w,p['language']) for w in d['strings']]
        return dict(evidence=evidence('exact_finite',
            'Generated binary-alphabet finite language fixtures and explicit controls; no external corpus.',
            {'encoding':'UTF-8 ASCII subset','tokenization':'one symbol per character'},
            'Exact acceptance for listed strings, not a claim about natural language.'),
            accepted=outcomes,accepted_count=sum(outcomes),case_count=len(outcomes))
    if family=='edit_distance':
        fn=edit_ref if oracle else edit_distance
        distance=fn(d['left'],d['right'])
        return dict(evidence=evidence('exact_finite',
            'Generated ASCII strings; unit insertion/deletion/substitution cost, matching costs zero.',
            {'encoding':'UTF-8 ASCII subset','distance':'integer edits'},
            'Exact finite shortest edit distance.'),distance=distance,
            reverse_distance=fn(d['right'],d['left']),left_length=len(d['left']),right_length=len(d['right']))
    return dict(evidence=evidence('numerical_approximation',
        'Generated fixed vocabulary; case-sensitive whitespace tokens; empirical token frequencies of fixture only.',
        {'encoding':'UTF-8','entropy':'microbits per token'},
        'Shannon entropy rounded to 10^-6 bits using 50-digit Decimal arithmetic; no population inference.'),
        **corpus(d['text'],oracle))


def execute(family,p): return evaluate(family,p)


def verify(family,p,obs): return check_record(obs,evaluate(family,p,True))
