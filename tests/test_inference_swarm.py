import sys
sys.path.insert(0,'tools')
from inference_swarm import Engine, Swarm, selftest_100

def test_loopback_only_no_paid():
    for bad in ['https://api.openai.com','http://8.8.8.8:11434']:
        try: Engine('x','m',1,bad); assert False
        except ValueError: pass
def test_100_shards(): assert selftest_100()==0
def test_routing_measured():
    sw=Swarm(transport=lambda e,p:'x'*len(e.name))
    sw.parallel_shards(['a']*3); r=sw.receipts()
    assert set(r)=={'gemma','qwen','llama'} and all(v['n']==1 for v in r.values())
