"""Unbiased collision-moment estimator for IID output samples."""
from collections import Counter
import math, random

def collision_estimate(samples, n, *, iid_attested=False):
    if not iid_attested:
        raise ValueError("IID provenance must be independently attested")
    if n < 1 or len(samples) < 2:
        raise ValueError("need n>=1 and at least two samples")
    if any(not isinstance(x,str) or len(x)!=n or set(x)-{"0","1"} for x in samples):
        raise ValueError("sample width/alphabet invalid")
    counts=Counter(samples)
    pairs=sum(v*(v-1)//2 for v in counts.values())
    return (2**n) * (2*pairs/(len(samples)*(len(samples)-1)))

def exact_collision_moment(probabilities, *, normalization_tolerance=1e-10):
    if not probabilities or any(not math.isfinite(p) or p < 0 for p in probabilities):
        raise ValueError("probabilities must be finite and nonnegative")
    if abs(sum(probabilities)-1.0)>normalization_tolerance:
        raise ValueError("probability vector is not normalized")
    return len(probabilities)*sum(p*p for p in probabilities)

def bootstrap_interval(samples,n,*,iid_attested=False,resamples=2000,seed=20270101):
    if not iid_attested: raise ValueError("IID provenance must be independently attested")
    if resamples<100: raise ValueError("at least 100 bootstrap resamples required")
    rng=random.Random(seed);N=len(samples)
    if N<2:raise ValueError("at least two samples required")
    estimates=[]
    for _ in range(resamples):
        draw=[samples[rng.randrange(N)] for _ in range(N)]
        estimates.append(collision_estimate(draw,n,iid_attested=True))
    estimates.sort()
    return collision_estimate(samples,n,iid_attested=True), estimates[int(.025*resamples)], estimates[min(resamples-1,int(.975*resamples))]
