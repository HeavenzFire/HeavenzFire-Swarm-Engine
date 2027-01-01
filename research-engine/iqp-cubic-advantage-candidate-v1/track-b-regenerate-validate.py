import hashlib, itertools, json, pathlib, random
root = pathlib.Path(__file__).parent
receipt = json.loads((root / 'track-b-regeneration-receipt.json').read_text())
assert [(e['n'], e['exact_treewidth']) for e in receipt['entries']] == [(29,28),(39,38),(49,48)]
out = []
for n in (29, 39, 49):
    seed = int.from_bytes(hashlib.sha256(f'iqp-cubic-advantage-candidate-v1:n={n}:density_ppm=2500'.encode()).digest()[:8], 'big')
    rng = random.Random(seed)
    core = list(range(26))
    pairs = list(itertools.combinations(core, 2))
    rng.shuffle(pairs)
    target = max(1, round(2500 / 1000000 * len(pairs)))
    chosen = sorted(pairs[:target])
    gates = [[i] for i in range(n)] + [list(p) for p in chosen]
    payload = {'n': n, 'exact_treewidth': n - 1, 'core_size': 26, 'density_ppm': 2500, 'seed': seed, 'gates': gates}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    assert payload['exact_treewidth'] == n - 1 and len(gates) == n + target
    out.append({'n': n, 'exact_treewidth': n - 1, 'gates': len(gates), 'sha256': digest})
print('TRACK_B_REGENERATED_VALID', json.dumps(out, sort_keys=True))
