"""Free own inference swarm: Gemma/Qwen/Llama via loopback Ollama-compatible endpoints.
No paid fallback, no API keys, fail closed. Routing by measured latency/throughput only.
Transport injectable for 100-gate tests; default urllib POST {base}/api/generate.
Receipts: model, shard, latency_s, chars, chars_per_s, ok. Speed claims = measured receipts only.
"""
import json, os, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from urllib.parse import urlparse

LOOPBACK={'localhost','127.0.0.1','::1'}
@dataclass(frozen=True)
class Engine:
    name:str; model:str; base:str='http://127.0.0.1:11434'
    def __post_init__(self):
        u=urlparse(self.base)
        if u.scheme not in ('http','https') or u.hostname not in LOOPBACK:
            raise ValueError(f'loopback only, no paid fallback: {self.base}')

def default_engines():
    # Model tags are caller-configured own installs; env overrides, never remote defaults.
    return [Engine('gemma',os.getenv('GEMMA_MODEL','gemma3')),Engine('qwen',os.getenv('QWEN_MODEL','qwen3')),Engine('llama',os.getenv('LLAMA_MODEL','llama3.1'))]

def ollama_transport(engine,prompt,timeout=120):
    req=urllib.request.Request(engine.base+'/api/generate',data=json.dumps({'model':engine.model,'prompt':prompt,'stream':False}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return json.loads(r.read())['response']

class Swarm:
    def __init__(self,engines=None,transport=ollama_transport):
        self.engines=engines or default_engines(); self.transport=transport; self.stats={e.name:{'n':0,'latency_s':0.0,'chars':0} for e in self.engines}
    def _run(self,engine,prompt,shard=0):
        t=time.perf_counter(); out=self.transport(engine,prompt); dt=max(time.perf_counter()-t,1e-9)
        s=self.stats[engine.name]; s['n']+=1; s['latency_s']+=dt; s['chars']+=len(out)
        return {'engine':engine.name,'model':engine.model,'shard':shard,'ok':True,'latency_s':dt,'chars':len(out),'chars_per_s':len(out)/dt,'paid':0,'output':out}
    def route(self):
        # Fastest measured chars/s; unmeasured engines first (explore), deterministic name tiebreak.
        def key(e):
            s=self.stats[e.name]
            return (0,0,e.name) if s['n']==0 else (1,-(s['chars']/max(s['latency_s'],1e-9)),e.name)
        return sorted(self.engines,key=key)[0]
    def ask(self,prompt): return self._run(self.route(),prompt)
    def parallel_shards(self,prompts,max_workers=None):
        # Round-robin shards across engines in parallel; preserve input order in receipts.
        jobs=[(self.engines[i%len(self.engines)],p,i) for i,p in enumerate(prompts)]
        out=[None]*len(jobs)
        with ThreadPoolExecutor(max_workers=max_workers or len(self.engines)) as ex:
            futs={ex.submit(self._run,e,p,i):i for e,p,i in jobs}
            for f in as_completed(futs): out[futs[f]]=f.result()  # failure propagates: stop/fix, no paid fallback
        return out
    def receipts(self):
        return {k:{**v,'mean_latency_s':(v['latency_s']/v['n'] if v['n'] else None),'chars_per_s':(v['chars']/v['latency_s'] if v['latency_s'] else None)} for k,v in self.stats.items()}

def selftest_100():
    # Deterministic fake transport: verifies wiring/routing/shards, NOT real model speed.
    def fake(engine,prompt): return f'{engine.name}:{prompt}'
    sw=Swarm(transport=fake); receipts=sw.parallel_shards([f'seed-{i}' for i in range(100)])
    assert len(receipts)==100 and all(r['ok'] and r['paid']==0 for r in receipts)
    assert [r['shard'] for r in receipts]==list(range(100))
    print(json.dumps({'summary':'INFERENCE_100_GATE_PERFECT','engines':[e.name for e in sw.engines],'paid':0,'receipts':sw.receipts()},sort_keys=True))
    return 0
if __name__=='__main__': raise SystemExit(selftest_100())
