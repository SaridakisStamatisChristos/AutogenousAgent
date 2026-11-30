"""Deterministic, bounded experiment tools. No shell, network, or arbitrary code."""
from __future__ import annotations
from dataclasses import dataclass
from math import gcd, isfinite
from statistics import median
from time import perf_counter_ns
import random
from .registry import REGISTRY, SCIENCE_FAMILIES


class InvalidExperiment(ValueError):
    pass


@dataclass(frozen=True)
class Outcome:
    observations: dict
    hypothesis_supported: bool | None
    details: str

    def as_dict(self) -> dict:
        return {'observations': self.observations, 'hypothesis_supported': self.hypothesis_supported,
                'details': self.details}


def validate(family: str, p: dict) -> None:
    try:
        if not isinstance(family,str) or family not in REGISTRY:
            raise ValueError('unknown laboratory family')
        REGISTRY[family].validate(p)
    except ValueError as exc:
        raise InvalidExperiment(str(exc)) from exc


def insertion_sort(values: list[int]) -> list[int]:
    a = values[:]
    for i in range(1, len(a)):
        item = a[i]
        j = i - 1
        while j >= 0 and a[j] > item:
            a[j+1] = a[j]
            j -= 1
        a[j+1] = item
    return a


def merge_sort(values: list[int]) -> list[int]:
    if len(values) < 2:
        return values[:]
    mid = len(values)//2
    a, b = merge_sort(values[:mid]), merge_sort(values[mid:])
    out = []
    i = j = 0
    while i < len(a) and j < len(b):
        if a[i] <= b[j]:
            out.append(a[i]); i += 1
        else:
            out.append(b[j]); j += 1
    return out + a[i:] + b[j:]


def data_pattern(length: int, seed: int, pattern: int) -> list[int]:
    r = random.Random(seed)
    a = [r.randrange(-10000, 10001) for _ in range(length)]
    if pattern == 1:
        a.sort()
    elif pattern == 2:
        a.sort(reverse=True)
    elif pattern == 3:
        a.sort()
        for _ in range(max(1,length//20)):
            i, j = r.randrange(length), r.randrange(length)
            a[i], a[j] = a[j], a[i]
    return a


def trial_prime(x: int) -> bool:
    if x < 2: return False
    for divisor in range(2, int(x**0.5)+1):
        if x%divisor == 0: return False
    return True


def sieve(limit: int) -> list[int]:
    flags = bytearray([1])*(limit+1)
    flags[:2] = b'\x00\x00'
    for i in range(2, int(limit**0.5)+1):
        if flags[i]:
            flags[i*i:limit+1:i] = b'\x00'*len(range(i*i,limit+1,i))
    return [i for i in range(2,limit+1) if flags[i]]


def affine_orbit(m: int, a: int, c: int) -> tuple[int, int]:
    visited = {}
    x = 0
    t = 0
    while x not in visited:
        visited[x] = t
        x = (a*x+c)%m
        t += 1
    return visited[x], t - visited[x] # tail, cycle


def affine_floyd(m: int, a: int, c: int) -> tuple[int,int]:
    f = lambda x: (a*x+c)%m
    tortoise, hare = f(0), f(f(0))
    while tortoise != hare:
        tortoise, hare = f(tortoise), f(f(hare))
    mu = 0
    tortoise = 0
    while tortoise != hare:
        tortoise, hare = f(tortoise), f(hare)
        mu += 1
    lam = 1
    hare = f(tortoise)
    while tortoise != hare:
        hare = f(hare)
        lam += 1
    return mu, lam


def run(family: str, p: dict) -> Outcome:
    validate(family,p)
    if family in SCIENCE_FAMILIES:
        lab=REGISTRY[family]
        return Outcome(lab.execute(p),None,f'{lab.method_class}: bounded synthetic computation; not empirical validation')
    if REGISTRY[family].version:
        return Outcome(REGISTRY[family].execute(p), None, 'Versioned bounded finite experiment; not a scientific novelty claim')
    if family == 'algorithm_invention':
        from .invention import discover
        return Outcome(discover(p), None, 'Bounded comparator-network discovery; exact operation count')
    if family == 'affine_period':
        m,a,c = p['modulus'],p['multiplier'],p['increment']
        tail, length = affine_orbit(m,a,c)
        return Outcome({'tail_length': tail, 'cycle_length': length, 'full_period': tail==0 and length==m},
                       tail==0 and length==m, 'Exact exhaustive orbit from zero')
    if family == 'modular_permutation':
        m,k = p['modulus'],p['factor']
        vals = {(k*x)%m for x in range(m)}
        return Outcome({'unique_outputs':len(vals),'is_permutation':len(vals)==m,
                        'gcd_factor_modulus':gcd(m,k)}, len(vals)==m,
                       'Enumerated all inputs on Z/mZ')
    if family == 'prime_gaps':
        primes = sieve(p['limit'])
        gaps = [(primes[i+1]-primes[i],primes[i],primes[i+1]) for i in range(len(primes)-1)]
        gap = max(gaps)
        return Outcome({'number_of_primes':len(primes),'max_gap':gap[0],
                        'between':[gap[1],gap[2]]}, None,
                       'Finite-range exhaustive prime enumeration; no novelty claim')
    if family == 'sort_benchmark':
        values = data_pattern(p['length'],p['seed'],p['pattern'])
        expected = sorted(values)
        measurements = {}
        for name, fn in [('insertion',insertion_sort),('merge',merge_sort)]:
            assert fn(values) == expected
            samples = []
            for _ in range(5):
                start = perf_counter_ns()
                result = fn(values)
                samples.append(max(0,perf_counter_ns()-start))
                if result != expected:
                    raise RuntimeError('sorting failed correctness check')
            measurements[name] = median(samples)
        return Outcome({'correct':True,'median_ns':measurements,'pattern':p['pattern'],
                        'length':p['length']}, None,
                       'Exploratory single-host microbenchmark; NOT a statistically reliable speed claim')
    raise InvalidExperiment('not recognized')


def independently_verify(family: str, p: dict, observation: dict) -> tuple[bool,str]:
    validate(family,p)
    if family in SCIENCE_FAMILIES:
        lab=REGISTRY[family]
        return lab.verify(p,observation), f'Independent {lab.method_class} reference/replay; {lab.uncertainty_kind}; no empirical validation'
    if family=='software_invention':
        return False,'isolated software replication requires the engine verification stage'
    if REGISTRY[family].version:
        return REGISTRY[family].verify(p,observation), 'Independent bounded reference or certificate check (schema v1)'
    if family == 'algorithm_invention':
        from .invention import verify
        return verify(p,observation)
    if not isinstance(observation,dict):
        return False,'observation must be an object'
    expected_types = {
        'affine_period':{'tail_length':int,'cycle_length':int,'full_period':bool},
        'modular_permutation':{'is_permutation':bool,'unique_outputs':int,'gcd_factor_modulus':int},
        'prime_gaps':{'number_of_primes':int,'max_gap':int,'between':list},
        'sort_benchmark':{'correct':bool,'length':int,'pattern':int,'median_ns':dict},
    }
    if any(type(observation.get(k)) is not t for k,t in expected_types.get(family,{}).items()):
        return False,'observation type mismatch'
    if family=='prime_gaps' and any(type(x) is not int for x in observation['between']):
        return False,'prime gap endpoint type mismatch'
    if family == 'affine_period':
        mu,lam = affine_floyd(p['modulus'],p['multiplier'],p['increment'])
        valid = observation['tail_length']==mu and observation['cycle_length']==lam and \
                observation['full_period']==(mu==0 and lam==p['modulus'])
        return valid, 'Floyd cycle detection agrees with visited-map enumeration'
    if family == 'modular_permutation':
        m,k = p['modulus'],p['factor']
        expected = gcd(m,k)==1
        valid = observation['is_permutation']==expected and \
                observation['unique_outputs']==m//gcd(m,k) and \
                observation['gcd_factor_modulus']==gcd(m,k)
        return valid, 'Independent number-theoretic gcd characterization agrees'
    if family == 'prime_gaps':
        primes = [i for i in range(p['limit']+1) if trial_prime(i)]
        gaps = [(primes[i+1]-primes[i],primes[i],primes[i+1]) for i in range(len(primes)-1)]
        max_gap = max(gaps)
        valid = observation['number_of_primes']==len(primes) and \
                observation['max_gap']==max_gap[0] and observation['between']==[max_gap[1],max_gap[2]]
        return valid, 'Independent trial-division primality enumeration agrees'
    if family == 'sort_benchmark':
        vals = data_pattern(p['length'],p['seed'],p['pattern'])
        valid = insertion_sort(vals)==sorted(vals) and merge_sort(vals)==sorted(vals) and \
                observation['correct'] is True and observation['length']==p['length'] and \
                observation['pattern']==p['pattern'] and \
                set(observation['median_ns'])=={'insertion','merge'} and \
                all((type(x) is int or (type(x) is float and isfinite(x))) and x>=0 for x in observation['median_ns'].values())
        return valid, 'Independently rechecked output correctness; timing not independently validated'
    return False, 'unknown family'
