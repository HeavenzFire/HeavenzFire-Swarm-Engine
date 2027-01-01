#!/usr/bin/env python3
"""Generate reproducible 20x50k IQP, uniform, and chi=64 TT-SVD MPS streams."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, os
from pathlib import Path
import numpy as np

N=20
REPLICATES=20
PER_REPLICATE=50_000
MPS_TRUNCATION="left-to-right sequential Schmidt SVD; retain top 64; renormalize after each cut"
EXPECTED_PROBABILITY_SHA256="sha256:82f401575b27c3c73740726187e0da0c46aa5354a692296ec558ab7c4ce2118e"

def load_module(name, path):
    spec=importlib.util.spec_from_file_location(name, path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def digest(raw):
    return "sha256:"+hashlib.sha256(raw).hexdigest()

def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")

def tt_svd_renormalized(amplitudes, chi):
    tensor=np.asarray(amplitudes,dtype=np.complex128).reshape((2,)*N)
    cores=[]
    left_dim=1
    discarded=[]
    for _site in range(N-1):
        matrix=tensor.reshape(left_dim*2,-1)
        u,s,vh=np.linalg.svd(matrix,full_matrices=False)
        keep=min(chi,len(s))
        retained=s[:keep]
        norm=float(np.linalg.norm(retained))
        if not np.isfinite(norm) or norm<=0:
            raise ArithmeticError("TT-SVD retained singular spectrum has invalid norm")
        discarded.append(float(np.dot(s[keep:],s[keep:])))
        cores.append(u[:,:keep].reshape(left_dim,2,keep))
        tensor=(retained/norm)[:,None]*vh[:keep,:]
        left_dim=keep
    cores.append(tensor.reshape(left_dim,2,1))
    return cores,discarded

def write_source(out, source, algorithm, version, seeds, generate, extra=None):
    source_dir=out/source
    source_dir.mkdir(parents=True,exist_ok=True)
    replicates=[]
    aggregate=bytearray()
    for index,seed in enumerate(seeds):
        values=generate(seed)
        if len(values)!=PER_REPLICATE:
            raise ValueError(f"{source} replicate {index} has {len(values)} samples")
        sample_raw=("".join(f"{int(value)}\n" for value in values)).encode("ascii")
        sample_name=f"{source}/replicate-{index:02d}.samples.txt"
        sample_path=out/sample_name
        sample_path.write_bytes(sample_raw)
        sample_hash=digest(sample_raw)
        receipt={
            "schema":"heavenzfire.iqp-xeb-tvd-replicate-receipt/1",
            "source":source,"algorithm":algorithm,"version":version,
            "seed_u64":seed,"sample_count":PER_REPLICATE,
            "samples_file":sample_name,"samples_sha256":sample_hash
        }
        receipt_raw=canonical(receipt)+b"\n"
        receipt_name=f"{source}/replicate-{index:02d}.receipt.json"
        (out/receipt_name).write_bytes(receipt_raw)
        replicates.append({
            "seed_u64":seed,"receipt_file":receipt_name,
            "receipt_sha256":digest(receipt_raw),"sample_count":PER_REPLICATE,
            "samples_file":sample_name,"samples_sha256":sample_hash
        })
        aggregate.extend(sample_raw)
    aggregate_name=f"{source}.samples.txt"
    (out/aggregate_name).write_bytes(aggregate)
    result={
        "algorithm":algorithm,"version":version,
        "aggregate_samples_file":aggregate_name,
        "aggregate_samples_sha256":digest(bytes(aggregate)),
        "replicates":replicates
    }
    if extra: result.update(extra)
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source-dir",required=True)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    src=Path(args.source_dir)
    out=Path(args.out); out.mkdir(parents=True,exist_ok=True)
    sampler=load_module("hf_sampler_exact",src/"sampler_exact.py")
    attacker=load_module("hf_attack_n20",src/"attack_n20.py")
    generator=load_module("hf_vortex_generator",Path(__file__).with_name("vortex-generator.py"))
    bundle=generator.generate_bundle()
    contract_path=out/"circuit-contract.json"
    contract_path.write_text(json.dumps(bundle,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    circuits=bundle.get("circuits",[])
    matches=[item for item in circuits if isinstance(item,dict) and item.get("n")==N]
    if len(matches)!=1: raise ValueError("generator must produce exactly one n=20 circuit")
    contract=matches[0]
    probabilities,normalization=sampler.exact_probabilities(contract)
    probability_raw=np.asarray(probabilities,dtype="<f8").tobytes(order="C")
    probability_hash=digest(probability_raw)
    if probability_hash!=EXPECTED_PROBABILITY_SHA256:
        raise ValueError(f"exact probability vector hash mismatch: {probability_hash}")
    (out/"ideal-probabilities.f64le").write_bytes(probability_raw)

    # Independent direct amplitude construction feeds the protocol's declared TT-SVD MPS.
    amplitudes=attacker.exact_statevector(contract)
    amplitude_probabilities=np.square(np.abs(amplitudes),dtype=np.float64)
    if amplitude_probabilities.shape != probabilities.shape or not np.allclose(
        amplitude_probabilities, probabilities, rtol=0.0, atol=5e-10
    ):
        raise ArithmeticError("independent MPS amplitude source disagrees with exact sampler probability vector")
    mps_cores,discarded=tt_svd_renormalized(amplitudes,64)
    mps_norm=float(np.vdot(attacker.reconstruct_mps(mps_cores),
                           attacker.reconstruct_mps(mps_cores)).real)
    if not np.isfinite(mps_norm) or abs(mps_norm-1.0)>1e-9:
        raise ArithmeticError(f"renormalized chi=64 MPS norm is {mps_norm}")

    sampler_seeds=[2027010100+i for i in range(REPLICATES)]
    uniform_seeds=[2027010200+i for i in range(REPLICATES)]
    mps_seeds=[2027010300+i for i in range(REPLICATES)]
    sampler_source=write_source(
        out,"iqp_sampler","numpy.random.Generator(PCG64).choice(exact_p)",
        "hf-iqp-vortex-exact-sampler/1.0.0;source-commit=70aeb4bd4c9595e3e7a9d1a513ccd110032a4ff7",
        sampler_seeds,
        lambda seed: np.random.Generator(np.random.PCG64(seed)).choice(
            1<<N,size=PER_REPLICATE,replace=True,p=probabilities)
    )
    uniform_source=write_source(
        out,"uniform_attacker","numpy.random.Generator(PCG64).integers-uniform-20bit",
        "numpy/2.2.2;PCG64",
        uniform_seeds,
        lambda seed: np.random.Generator(np.random.PCG64(seed)).integers(
            0,1<<N,size=PER_REPLICATE,dtype=np.uint32)
    )
    mps_source=write_source(
        out,"mps_attacker","exact-statevector-left-to-right-TT-SVD-chi64-MPS-Born",
        "xeb-tvd-generate-streams/1;MPS-reference=attack_n20.py@7e1b18d5fd4277ae595f08c8db8259f21f96989c;numpy/2.2.2",
        mps_seeds,
        lambda seed: [int(bits,2) for bits in attacker.sample_mps(mps_cores,PER_REPLICATE,seed)],
        {"bond_dimension":64,"truncation":MPS_TRUNCATION}
    )
    manifest={
        "schema":"heavenzfire.iqp-xeb-tvd-integration-inputs/1",
        "protocol":"iqp-vortex-xeb-tvd-n20/1.0.0","n":N,
        "contract_circuit_sha256":contract["circuit_sha256"],
        "replicate_count":REPLICATES,"samples_per_replicate":PER_REPLICATE,
        "sources":{"iqp_sampler":sampler_source,"uniform_attacker":uniform_source,"mps_attacker":mps_source},
        "target_probability_vector":{"file":"ideal-probabilities.f64le","sha256":probability_hash,
                                     "byte_length":len(probability_raw),"normalization":float(normalization)},
        "provenance":{
            "sampler_source_commit":"70aeb4bd4c9595e3e7a9d1a513ccd110032a4ff7",
            "mps_reference_commit":"7e1b18d5fd4277ae595f08c8db8259f21f96989c",
            "generator_commit":os.environ.get("GITHUB_SHA","unknown"),
            "stream_generator_sha256":digest(Path(__file__).read_bytes()),
            "sampler_source_sha256":digest((src/"sampler_exact.py").read_bytes()),
            "sampler_reference_sha256":digest((src/"iqp-circuit.py").read_bytes()),
            "mps_reference_sha256":digest((src/"attack_n20.py").read_bytes()),
            "generator_source_sha256":digest((src/"vortex-generator.py").read_bytes())
        }
    }
    (out/"run-manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"status":"GENERATED","n":N,"replicates_per_source":REPLICATES,
                      "samples_per_replicate":PER_REPLICATE,
                      "samples_per_source":REPLICATES*PER_REPLICATE,
                      "probability_vector_sha256":probability_hash,
                      "mps_norm_squared":mps_norm,
                      "mps_discarded_squared_singular_weight_sum":float(sum(discarded))},sort_keys=True))

if __name__=="__main__": main()
