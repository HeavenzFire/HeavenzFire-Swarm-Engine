import importlib.util, itertools, json, pathlib
root = pathlib.Path(__file__).parent
receipt = json.loads((root / 'track-a-relabel-receipt.json').read_text())
assert receipt['track'] == 'A' and receipt['mode'] == 'relabel_only_no_regeneration'
assert [(e['n'], e['exact_treewidth']) for e in receipt['entries']] == [(30,29),(40,39),(50,49)]
spec = importlib.util.spec_from_file_location('cubic_generator', root / 'cubic-generator.py')
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)
for n in (30, 40, 50):
    pairs = set()
    for a, b, c in gen.triples_for(n, 2500):
        pairs.update(((a,b),(a,c),(b,c)))
    assert pairs == set(itertools.combinations(range(n), 2)), (n, len(pairs))
assert receipt['pr16']['touch'] is False
print('TRACK_A_VALID complete-primal treewidth=n-1', receipt['entries'])
