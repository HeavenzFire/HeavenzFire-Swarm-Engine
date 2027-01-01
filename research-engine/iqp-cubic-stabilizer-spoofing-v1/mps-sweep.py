#!/usr/bin/env python3
"""Deterministic MPS truncation sweep for diagonal cubic IQP candidates.

Applies exp(i*2*pi*k/9 Z_i Z_j Z_k) by parity compute/phase/uncompute
using routed nearest-neighbour CNOTs, truncating every two-site update by SVD.
The final H^n is applied before computational-basis sampling (standard IQP readout).
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, platform, time, unicodedata, tempfile
try:
    import resource
except ImportError:
    resource=None
from pathlib import Path
import numpy as np

CHIS=(16,32,64,128,256,512,1024,2048,4096)
WALL_CAP_SECONDS=3600
MEMORY_CAP_BYTES=32*1024**3
FLOP_PREFLIGHT_CAP=5_000_000_000_000
TOTAL_FLOP_CAP=1_200_000_000_000
SWEEP_WALL_CAP_SECONDS=3300
SAMPLE_COUNT=10000
SEED_DOMAIN="HF-IQP-MPS-CHI-SWEEP-V1"

def canonical_bytes(v):
    def check(x):
        if isinstance(x,float):
            if not math.isfinite(x): raise ValueError("nonfinite float")
        elif isinstance(x,str):
            if unicodedata.normalize("NFC",x)!=x or any(0xD800<=ord(c)<=0xDFFF for c in x): raise ValueError("noncanonical string")
        elif isinstance(x,dict):
            for k,z in x.items():
                if not isinstance(k,str): raise TypeError("non-string key")
                check(k);check(z)
        elif isinstance(x,(list,tuple)):
            for z in x:check(z)
        elif isinstance(x,int) and not isinstance(x,bool):
            if abs(x)>(1<<53)-1:raise ValueError("unsafe integer")
        elif x is not None and not isinstance(x,bool):raise TypeError("unsupported value")
    check(v)
    def emit(x):
        if isinstance(x,dict):return "{"+",".join(json.dumps(k,ensure_ascii=False)+":"+emit(x[k]) for k in sorted(x,key=lambda s:s.encode("utf-16-be")))+"}"
        if isinstance(x,(list,tuple)):return "["+",".join(emit(z) for z in x)+"]"
        return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    return emit(v).encode()
def digest_bytes(b):return hashlib.sha256(b).hexdigest()
def digest(v):return digest_bytes(canonical_bytes(v))
def atomic_write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    except BaseException:
        try:os.unlink(tmp)
        except OSError:pass
        raise

CNOT=np.array([[1,0,0,0],[0,1,0,0],[0,0,0,1],[0,0,1,0]],dtype=np.complex128)
SWAP=np.array([[1,0,0,0],[0,0,1,0],[0,1,0,0],[0,0,0,1]],dtype=np.complex128)
H=np.array([[1,1],[1,-1]],dtype=np.complex128)/math.sqrt(2)

class MPS:
    def __init__(self,n,chi):
        self.n=n;self.chi=chi
        s=1/math.sqrt(2)
        self.a=[np.array([s,s],dtype=np.complex128).reshape(1,2,1) for _ in range(n)]
        self.discarded=[];self.center=0
    def canonicalize_bond(self,i):
        # Move the orthogonality centre only as far as needed. This keeps the
        # active two-site block globally Schmidt-canonical without O(n) sweeps
        # for every routed gate.
        while self.center<i:
            p=self.center;A=self.a[p];dl,phys,dr=A.shape
            q,r=np.linalg.qr(A.reshape(dl*phys,dr),mode="reduced")
            rank=q.shape[1];self.a[p]=q.reshape(dl,phys,rank)
            self.a[p+1]=np.einsum("ab,bsd->asd",r,self.a[p+1],optimize=True)
            self.center+=1
        while self.center>i+1:
            p=self.center;A=self.a[p];dl,phys,dr=A.shape
            q,r=np.linalg.qr(A.reshape(dl,phys*dr).T,mode="reduced")
            rank=q.shape[1];self.a[p]=q.T.reshape(rank,phys,dr)
            self.a[p-1]=np.einsum("asb,bc->asc",self.a[p-1],r.T,optimize=True)
            self.center-=1
    def two(self,i,U):
        self.canonicalize_bond(i)
        A,B=self.a[i],self.a[i+1]
        theta=np.einsum("asb,btc->astc",A,B,optimize=True)
        theta=np.einsum("pqst,astc->apqc",U.reshape(2,2,2,2),theta,optimize=True)
        dl,_,_,dr=theta.shape
        mat=theta.reshape(dl*2,2*dr)
        if not np.isfinite(mat).all():raise FloatingPointError("nonfinite two-site tensor before SVD")
        scale=float(np.max(np.abs(mat)))
        if scale==0:raise ValueError("zero two-site tensor before SVD")
        try:u,s,vh=np.linalg.svd(mat/scale,full_matrices=False)
        except np.linalg.LinAlgError as exc:
            raise RuntimeError(f"two-site SVD did not converge at bond {i}; matrix={mat.shape}, scale={scale:.6e}") from exc
        keep=min(self.chi,len(s))
        total=float(np.dot(s,s));discarded=float(np.dot(s[keep:],s[keep:]))/total if total else 0.0
        self.discarded.append(discarded)
        u=u[:,:keep];s=s[:keep];vh=vh[:keep,:]
        norm=float(np.linalg.norm(s))
        if norm==0:raise ValueError("zero MPS norm after truncation")
        s=s/norm
        self.a[i]=u.reshape(dl,2,keep)
        self.a[i+1]=(s[:,None]*vh).reshape(keep,2,dr)
        self.center=i+1
    def nonlocal_two(self,i,j,U):
        if i>j:raise ValueError("gate sites must be ordered")
        for p in range(j-1,i,-1):self.two(p,SWAP)
        self.two(i,U)
        for p in range(i+1,j):self.two(p,SWAP)
    def one_z_phase(self,i,theta):
        self.a[i][:,0,:]*=np.exp(1j*theta)
        self.a[i][:,1,:]*=np.exp(-1j*theta)
    def one_site_gate(self,i,U):
        self.a[i]=np.einsum("ps,asb->apb",U,self.a[i],optimize=True)
    def cubic(self,i,j,k,phase_k):
        if phase_k==0:return
        theta=2*math.pi*phase_k/9
        self.nonlocal_two(i,k,CNOT)
        self.nonlocal_two(j,k,CNOT)
        self.one_z_phase(k,theta)
        self.nonlocal_two(j,k,CNOT)
        self.nonlocal_two(i,k,CNOT)
    def final_hadamards(self):
        for i in range(self.n):self.one_site_gate(i,H)
    def right_canonical(self):
        for i in range(self.n-1,0,-1):
            A=self.a[i];dl,phys,dr=A.shape
            q,r=np.linalg.qr(A.reshape(dl,phys*dr).T,mode="reduced")
            rank=q.shape[1]
            self.a[i]=q.T.reshape(rank,phys,dr)
            self.a[i-1]=np.einsum("asb,bc->asc",self.a[i-1],r.T,optimize=True)
        self.center=0
    def sample(self,count,seed_material):
        self.right_canonical()
        rng=np.random.default_rng(int.from_bytes(hashlib.sha256(seed_material).digest()[:8],"big"))
        out=[]
        for _ in range(count):
            v=np.ones(1,dtype=np.complex128);bits=[]
            for A in self.a:
                branches=[v@A[:,b,:] for b in (0,1)]
                probs=np.array([float(np.vdot(x,x).real) for x in branches])
                total=float(probs.sum())
                if total<=0 or not math.isfinite(total):raise ValueError("invalid MPS sampling norm")
                probs/=total
                b=int(rng.choice(2,p=probs));p=float(probs[b])
                bits.append(str(b));v=branches[b]/math.sqrt(p)
            out.append("".join(bits))
        return out
    def max_bond(self):return max((int(x.shape[2]) for x in self.a[:-1]),default=1)
    def fidelity(self,reference):
        vec=np.ones((1,1),dtype=np.complex128)
        for A in self.a:
            vec=np.einsum("xa,asb->xsb",vec,A,optimize=True).reshape(vec.shape[0]*2,A.shape[2])
        vec=vec.reshape(-1);norm=np.linalg.norm(vec)
        if norm==0:return 0.0
        return float(abs(np.vdot(reference,vec/norm))**2)

def exact_state(circuit):
    n=circuit["n"]
    if n>12:raise ValueError("exact statevector reference limited to n<=12")
    state=np.ones(1<<n,dtype=np.complex128)/math.sqrt(1<<n)
    idx=np.arange(1<<n,dtype=np.uint64)
    for term in circuit["cubic_terms"]:
        k=term["phase_k"]
        if not k:continue
        z=np.ones(len(idx),dtype=np.int8)
        for q in term["vertices"]:z*=1-2*((idx>>(n-1-q))&1).astype(np.int8)
        state*=np.exp(1j*(2*math.pi*k/9)*z)
    for q in range(n):
        step=1<<(n-1-q)
        for start in range(0,1<<n,2*step):
            a=state[start:start+step].copy();b=state[start+step:start+2*step].copy()
            state[start:start+step]=(a+b)/math.sqrt(2)
            state[start+step:start+2*step]=(a-b)/math.sqrt(2)
    return state

def gate_count(circuit):
    count=0
    for t in circuit["cubic_terms"]:
        i,j,k=t["vertices"]
        if t["phase_k"]:count+=2*((2*(k-i-1)+1)+(2*(k-j-1)+1))
    return count
def preflight(n,gates,chi):
    # Conservative cubic upper bound for complex SVD work on a (2chi)x(2chi) matrix.
    return int(gates*20*(2*chi)**3),int(256*chi*chi)

def peak_rss_bytes():
    if resource is None:raise RuntimeError("peak RSS measurement is supported only on POSIX/Linux runners")
    value=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value if platform.system()=="Darwin" else value*1024)

def run_chi(circuit,chi,*,samples=SAMPLE_COUNT,out_dir="/tmp/mps-output"):
    n=circuit["n"];gates=gate_count(circuit);flops,mem=preflight(n,gates,chi)
    if flops>FLOP_PREFLIGHT_CAP or mem>MEMORY_CAP_BYTES//4:
        return {"chi":chi,"status":"ABSTAIN","reason":"deterministic preflight exceeds declared compute/memory budget",
                "estimated_svd_flops":flops,"estimated_workspace_bytes":mem}
    Path(out_dir).mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();m=MPS(n,chi)
    for term in circuit["cubic_terms"]:
        if time.perf_counter()-start>=WALL_CAP_SECONDS:raise RuntimeError("per-attempt wall budget exhausted")
        i,j,k=term["vertices"];m.cubic(i,j,k,term["phase_k"])
    m.final_hadamards()
    seed=(SEED_DOMAIN+"|"+circuit["circuit_sha256"]+"|"+str(chi)).encode()
    samples_out=m.sample(samples,seed)
    raw=("\n".join(samples_out)+"\n").encode()
    sample_name=f"mps-n{n}-circuit{circuit['circuit_sha256'][:16]}-chi{chi}.samples.txt"
    atomic_write(Path(out_dir)/sample_name,raw)
    elapsed=time.perf_counter()-start
    discarded=m.discarded
    retained_product=1.0
    for x in discarded:retained_product*=max(0.0,1.0-x)
    return {"chi":chi,"status":"EXECUTED","samples":len(samples_out),"samples_sha256":digest_bytes(raw),
        "sample_bits":n,"sample_seed_sha256":digest_bytes(seed),"max_bond_dimension":m.max_bond(),
        "discarded_weight_max":max(discarded,default=0.0),"discarded_weight_sum":sum(discarded),
        "retained_norm_product_diagnostic_not_a_fidelity_bound":retained_product,
        "two_site_svd_count":len(discarded),"estimated_svd_flops":flops,"estimated_workspace_bytes":mem,
        "wall_seconds":elapsed,"process_peak_rss_bytes":int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024),
        "sample_file":sample_name}

def build_receipt(bundle,head_sha=None,run_id=None,*,sizes=(30,40,50),density_bp=2500,out_dir="/tmp/mps-output",samples=SAMPLE_COUNT):
    circuits=[c for c in bundle["circuits"] if c["n"] in sizes and c["density_target_basis_points"]==density_bp]
    rows=[]
    total_flops_used=0;sweep_start=time.monotonic()
    for c in sorted(circuits,key=lambda x:x["n"]):
        attempts=[]
        for chi in CHIS:
            flops,mem=preflight(c["n"],gate_count(c),chi)
            if flops>FLOP_PREFLIGHT_CAP or mem>MEMORY_CAP_BYTES//4:
                attempt={"chi":chi,"status":"ABSTAIN","reason":"deterministic preflight exceeds declared compute/memory budget",
                    "estimated_svd_flops":flops,"estimated_workspace_bytes":mem}
            elif total_flops_used+flops>TOTAL_FLOP_CAP:
                attempt={"chi":chi,"status":"ABSTAIN","reason":"deterministic preflight exceeds remaining sweep compute budget",
                    "estimated_svd_flops":flops,"estimated_workspace_bytes":mem}
            elif time.monotonic()-sweep_start>=SWEEP_WALL_CAP_SECONDS:
                attempt={"chi":chi,"status":"ABSTAIN","reason":"sweep-wide wall budget exhausted",
                    "estimated_svd_flops":flops,"estimated_workspace_bytes":mem}
            else:
                try:attempt=run_chi(c,chi,samples=samples,out_dir=out_dir)
                except (np.linalg.LinAlgError,RuntimeError,FloatingPointError,ValueError) as exc:
                    attempt={"chi":chi,"status":"ABSTAIN","reason":"numerical execution failed: "+type(exc).__name__,
                        "error_detail":str(exc)[:240],"estimated_svd_flops":flops,"estimated_workspace_bytes":mem}
                if attempt["status"]=="EXECUTED":total_flops_used+=flops
            for field in ("estimated_svd_flops","estimated_workspace_bytes"):
                if field in attempt:attempt[field]=str(attempt[field])
            attempts.append(attempt)
        rows.append({"n":c["n"],"density_target_basis_points":density_bp,"circuit_sha256":c["circuit_sha256"],
            "status":"PASS" if any(x["status"]=="EXECUTED" for x in attempts) else "ABSTAIN","attempts":attempts,
            "reference_comparison":"ABSTAIN","reference_reason":"complete exact 2^n probability/statevector reference is not budgeted for n>12"})
    receipt={"schema":"heavenzfire.iqp-cubic-mps-sweep/1","engine":"numpy-complex128-routed-two-site-SVD/1",
        "numpy_version":np.__version__,"python_version":platform.python_version(),"branch_head":head_sha,"workflow_run_id":run_id,
        "resource_caps":{"wall_seconds":WALL_CAP_SECONDS,"sweep_wall_seconds":SWEEP_WALL_CAP_SECONDS,"host_ram_bytes":MEMORY_CAP_BYTES,"flop_preflight_cap":FLOP_PREFLIGHT_CAP,"total_svd_flop_budget":TOTAL_FLOP_CAP},
        "sweep_wall_seconds_elapsed":time.monotonic()-sweep_start,
        "chi_values":list(CHIS),"sample_count":samples,"circuits":rows,"benchmark_verdict":"ABSTAIN",
        "xeb_tvd":{"status":"UNAVAILABLE","reason":"no independently attested exact probabilities for n=30/40/50"},
        "receipt_sha256":None}
    receipt["receipt_sha256"]=digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})
    return receipt

def main():
    p=argparse.ArgumentParser();p.add_argument("--contracts",required=True);p.add_argument("--out",required=True)
    p.add_argument("--sizes",default="30,40,50");p.add_argument("--density-bp",type=int,default=2500)
    p.add_argument("--head-sha",default=os.environ.get("GITHUB_SHA"));p.add_argument("--run-id",default=os.environ.get("GITHUB_RUN_ID"))
    p.add_argument("--samples",type=int,default=SAMPLE_COUNT);p.add_argument("--out-dir",default="/tmp/mps-output")
    a=p.parse_args()
    if tuple(int(x) for x in a.sizes.split(","))!=(30,40,50) or a.density_bp!=2500 or a.samples!=SAMPLE_COUNT:
        p.error("this verified CI profile supports only sizes 30,40,50; density-bp 2500; samples 10000")
    bundle=json.loads(Path(a.contracts).read_text(encoding="utf-8"))
    receipt=build_receipt(bundle,a.head_sha,a.run_id,sizes=tuple(int(x) for x in a.sizes.split(",")),
        density_bp=a.density_bp,out_dir=a.out_dir,samples=a.samples)
    atomic_write(a.out,canonical_bytes(receipt))
    print(json.dumps({"circuits":len(receipt["circuits"]),"benchmark_verdict":"ABSTAIN","receipt_sha256":receipt["receipt_sha256"]}))
if __name__=="__main__":main()
