import json, math, pathlib, statistics
root = pathlib.Path(__file__).parent
r = json.loads((root / 'a2-track-b-preregistration.json').read_text())
assert r['track'] == 'B' and r['pr16']['touch'] is False
assert [(e['n'], e['exact_treewidth']) for e in r['entries']] == [(29,28),(39,38),(49,48)]
h = r['hypotheses']
assert (h['H0_A2'], h['H1_A2'], h['alpha_one_sided'], h['power']) == (1, 3, 0.05, 0.8)
assert 'iid_attested=True' in r['estimator_source'] and 'no samples claimed' in r['sample_source_exact']
z = statistics.NormalDist().inv_cdf
factor = ((z(0.95) * math.sqrt(1) + z(0.80) * math.sqrt(3)) / 2) ** 2
out = []
for e in r['entries']:
    n = e['n']
    pairs = math.ceil(factor * 2 ** n)
    m = math.ceil((1 + math.sqrt(1 + 8 * pairs)) / 2)
    assert m * (m - 1) // 2 >= pairs
    out.append({'n': n, 'treewidth': e['exact_treewidth'], 'required_pairs': pairs, 'required_samples_m': m, 'expected_collisions_H1': pairs * 3 / 2 ** n})
print('A2_TRACK_B_POWER_VALID', json.dumps(out, sort_keys=True))
