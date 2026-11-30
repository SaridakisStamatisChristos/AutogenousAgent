"""Stable, bounded evidence encodings for Campaign H.

Only registered trusted kernels call these helpers. Integer units keep sealed
records JSON-compatible and keep numeric context distinct from model prose.
"""
from fractions import Fraction
from hashlib import sha256
from math import isqrt, comb
from .graph_lab import same

SCALE=1_000_000
METHODS=('exact_finite','numerical_approximation','stochastic_estimate','simulation','structural_source_check')
RECALL_KINDS=('finite_observation','finite_test','numerical_approximation','stochastic_estimate','simulation')


def scaled(x,scale=SCALE):
    return round(x*scale)


def ratio(num,den):
    return scaled(Fraction(num,den))


def ceil_sqrt_ratio(num,den):
    x=isqrt(num//den)
    return x if x*x*den==num else x+1


def trial_seed(family,seed,phase,replicate):
    if phase not in ('discovery','holdout'):
        raise ValueError('invalid phase')
    raw=f'ag-h1|{family}|{seed}|{phase}|{replicate}'.encode('ascii')
    return int.from_bytes(sha256(raw).digest()[:16],'big')


def draws(family,seed,phase,replicate,count,bound):
    """Fixed SHA-256 counter stream with rejection, independent of Python PRNG versions.

    Domains are disjoint by encoded family, phase, replicate and seed. This
    is deterministic pseudorandomness, not a physical random sample.
    """
    if not 1<=bound<=256 or not 0<=count<=32768:
        raise ValueError('draw bound')
    prefix=trial_seed(family,seed,phase,replicate).to_bytes(16,'big')
    limit=256-256%bound
    out=[]; block=0
    while len(out)<count:
        if block>=8192: raise RuntimeError('bounded stream exhausted')
        for b in sha256(prefix+block.to_bytes(4,'big')).digest():
            if b<limit:
                out.append(b%bound)
                if len(out)==count: break
        block+=1
    return out


def binomial_weights(n,a,b):
    return [comb(n,k)*a**k*(b-a)**(n-k) for k in range(n+1)]


def evidence(method,assumptions,units,uncertainty):
    if method not in METHODS: raise ValueError('unknown method')
    return {'method_class':method,'assumptions':assumptions,'units':units,
            'uncertainty':uncertainty,'empirical_validation':False}


def check_record(obs,expected):
    return same(obs,expected)
