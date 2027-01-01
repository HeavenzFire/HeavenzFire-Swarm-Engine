import json, pathlib
root = pathlib.Path(__file__).parent
receipt = json.loads((root / 'track-a-relabel-receipt.json').read_text())
gen = (root / 'cubic-generator.py').read_text()
assert receipt['track'] == 'A'
assert receipt['mode'] == 'relabel_only_no_regeneration'
assert [(e['n'], e['exact_treewidth']) for e in receipt['entries']] == [(30,29),(40,39),(50,49)]
assert all(e['exact_treewidth'] == e['n'] - 1 for e in receipt['entries'])
assert 'SIZES = (30, 40, 50)' in gen
assert '"exact_treewidth": n - 1' in gen
assert receipt['pr16']['touch'] is False
print('TRACK_A_VALID', receipt['entries'])
