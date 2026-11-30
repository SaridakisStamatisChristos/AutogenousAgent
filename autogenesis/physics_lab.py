"""Dimensioned, bounded numerical experiments with analytic error references.

One second horizon, unit mass, SI-like synthetic units. Harmonic oscillator
uses explicit Euler and velocity Verlet; ballistic motion uses the same
two methods under a fixed conservative acceleration. Integer nano-units
are serialized, never a nonfinite float.
"""
from fractions import Fraction as F
from decimal import Decimal, localcontext
from functools import lru_cache
from .science_common import evidence, scaled, check_record
from .graph_lab import same

NANO=10**9


def inputs(family,p):
    return dict(model=family,initial_position=p['position'],initial_velocity=p['velocity'],
                coefficient=p['coefficient'],coarse_steps=p['steps'],horizon_seconds=1,
                mass_kg=1,methods=['explicit_euler','velocity_verlet'])


def parameters(family,p):
    if family not in ('harmonic_oscillator','conservative_fall'):
        raise ValueError('unknown physics model')
    if (type(p.get('steps')) is not int or not 8<=p['steps']<=32 or
        type(p.get('coefficient')) is not int or not 1<=p['coefficient']<=4):
        raise ValueError('invalid or unstable integration parameters')
    return p['position'],p['velocity'],p['coefficient']


def acceleration(family,x,k):
    return -k*k*x if family=='harmonic_oscillator' else -k


def energy(family,x,v,k):
    return (v*v+k*k*x*x)/2 if family=='harmonic_oscillator' else v*v/2+k*x


@lru_cache(maxsize=2048)
def trig(k,t):
    # Fixed Decimal Taylor sums; |k*t| <= 4. 40 terms at 60 digits
    # give far more accuracy than the nano-unit serialization.
    with localcontext() as ctx:
        ctx.prec=60
        z=Decimal(k)*Decimal(t.numerator)/Decimal(t.denominator)
        zz=z*z
        st=ss=z;ct=cs=Decimal(1)
        for i in range(1,40):
            st=-st*zz/((2*i)*(2*i+1)); ss+=st
            ct=-ct*zz/((2*i-1)*(2*i)); cs+=ct
        return ss,cs


def dec(x):
    x=F(x)
    return Decimal(x.numerator)/Decimal(x.denominator)


def analytic(family,x,v,k,t):
    t=F(t)
    with localcontext() as ctx:
        ctx.prec=60
        if family=='harmonic_oscillator':
            s,c=trig(k,t)
            return Decimal(x)*c+Decimal(v)*s/k,-Decimal(x)*k*s+Decimal(v)*c
        return dec(x+v*t-k*t*t/2),dec(v-k*t)


def integrate(family,x,v,k,n,method):
    # Rational updates avoid platform-dependent roundoff in the integrator.
    h=F(1,n); x,v=F(x),F(v); trajectory=[(x,v)]
    for _ in range(n):
        a=acceleration(family,x,k)
        if method=='explicit_euler':
            x,v=x+h*v,v+h*a
        else:
            x1=x+h*v+h*h*a/2
            v=v+h*(a+acceleration(family,x1,k))/2
            x=x1
        trajectory.append((x,v))
    return trajectory


def metrics(family,x,v,k,n,trajectory):
    e0=energy(family,F(x),F(v),k)
    qerr=[];verr=[];drift=[]
    with localcontext() as ctx:
        ctx.prec=60
        for i,(q,w) in enumerate(trajectory):
            a,b=analytic(family,x,v,k,F(i,n))
            qerr.append(abs(dec(q)-a));verr.append(abs(dec(w)-b))
            drift.append(abs(energy(family,q,w,k)-e0))
        q,w=trajectory[-1]
        return dict(steps=n,endpoint=[scaled(q,NANO),scaled(w,NANO)],
                    endpoint_error_nano=scaled(max(qerr[-1],verr[-1]),NANO),
                    max_state_error_nano=scaled(max(max(qerr),max(verr)),NANO),
                    endpoint_position_error_nano=scaled(qerr[-1],NANO),
                    endpoint_velocity_error_nano=scaled(verr[-1],NANO),
                    max_position_error_nano=scaled(max(qerr),NANO),
                    max_velocity_error_nano=scaled(max(verr),NANO),
                    max_energy_drift_nano=scaled(max(drift),NANO))


def metadata(family):
    return evidence('numerical_approximation',
        'Synthetic unit-mass conservative model, one second horizon; exact rational integrator updates, analytic reference.',
        {'position':'m','velocity':'m/s','energy':'J','scaled_metrics':'10^-9 of stated units; max state error is normalized by 1 m and 1 m/s before componentwise maximum'},
        'Analytic reference error and energy drift at three step refinements; 60-digit Decimal Taylor reference and rounding to nano-units.')


def execute(family,p):
    x,v,k=parameters(family,p)
    rows={}
    for method in ('explicit_euler','velocity_verlet'):
        rows[method]=[metrics(family,x,v,k,n,integrate(family,x,v,k,n,method))
                      for n in (p['steps'],2*p['steps'],4*p['steps'])]
    return dict(evidence=metadata(family),integrators=rows,
                euler_error_nano=rows['explicit_euler'][-1]['endpoint_error_nano'],
                verlet_error_nano=rows['velocity_verlet'][-1]['endpoint_error_nano'],
                verlet_drift_nano=rows['velocity_verlet'][-1]['max_energy_drift_nano'])


def matrix_trajectory(family,x,v,k,n,method):
    # Independent affine transition matrix: [q, velocity, 1].
    h=F(1,n); a=F(-k*k) if family=='harmonic_oscillator' else F(0)
    b=F(0) if family=='harmonic_oscillator' else F(-k)
    if method=='explicit_euler':
        m=((1,h,0),(h*a,1,h*b),(0,0,1))
    else:
        z=1+h*h*a/2
        m=((z,h,h*h*b/2),(h*a*(1+z)/2,z,h*b+h**3*a*b/4),(0,0,1))
    state=(F(x),F(v),F(1)); out=[state[:2]]
    for _ in range(n):
        state=tuple(sum(a*b for a,b in zip(row,state)) for row in m)
        out.append(state[:2])
    return out


def verify(family,p,obs):
    x,v,k=parameters(family,p)
    # Verify both discrete dynamics and their error to the analytic solution.
    # Shared error definition is a contract; independent affine transition
    # supplies the reference trajectory, not the producer integrator.
    rows={m:[metrics(family,x,v,k,n,matrix_trajectory(family,x,v,k,n,m))
             for n in (p['steps'],2*p['steps'],4*p['steps'])]
          for m in ('explicit_euler','velocity_verlet')}
    expected=dict(evidence=metadata(family),integrators=rows,
                  euler_error_nano=rows['explicit_euler'][-1]['endpoint_error_nano'],
                  verlet_error_nano=rows['velocity_verlet'][-1]['endpoint_error_nano'],
                  verlet_drift_nano=rows['velocity_verlet'][-1]['max_energy_drift_nano'])
    return check_record(obs,expected)
