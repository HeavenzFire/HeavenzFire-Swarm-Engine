import hashlib, importlib.util, itertools, json, pathlib
root = pathlib.Path(__file__).parent
receipt = json.loads((root / 'track-b-regeneration-receipt.json').read_text())
assert [(e['n'], e['exact_treewidth']) for e in receipt['entries']] == [(29,28),(39,38),(49,48)]
spec = importlib.util.spec_from_file_location('cubic_generator', root / 'cubic-generator.py')
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)
out = []
for n in (29, 39, 49):
    triples = gen.triples_for(n, 2500)
    pairs = set()
    for a, b, c in triples:
        pairs.update(((a,b),(a,c),(b,c)))
    assert pairs == set(itertools.combinations(range(n), 2)), (n, len(pairs))
    terms = [{'support': list(t), 'phase': gen.phase_for(n, 2500, t)} for t in triples]
    payload = {'n': n, 'exact_treewidth': n - 1, 'density_ppm': 2500, 'terms': terms}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    out.append({'n': n, 'exact_treewidth': n - 1, 'terms': len(terms), 'primal_pairs': len(pairs), 'sha256': digest})
print('TRACK_B_REGENERATED_VALID', json.dumps(out, sort_keys=True))
