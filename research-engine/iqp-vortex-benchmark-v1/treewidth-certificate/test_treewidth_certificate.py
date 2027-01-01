import unittest
from treewidth_certificate import SCHEMA, verify_grid_minor, min_fill_upper_bound


def grid_graph(n):
    vertices = list(range(n*n))
    edges = []
    for r in range(n):
        for c in range(n):
            u = r*n+c
            if c+1 < n: edges.append([u, u+1])
            if r+1 < n: edges.append([u, u+n])
    adj = {v:set() for v in vertices}
    for u,v in edges:
        adj[u].add(v); adj[v].add(u)
    return vertices, adj


class GridMinorCertificateTests(unittest.TestCase):
    def test_valid_small_grid_minor_abstains_below_threshold(self):
        vertices, adj = grid_graph(3)
        cert = {"schema": SCHEMA, "side": 3,
                "branch_sets": [[i] for i in range(9)]}
        result = verify_grid_minor(vertices, adj, cert)
        self.assertEqual(result["verdict"], "ABSTAIN")
        self.assertTrue(result["proof_valid"])
        self.assertEqual(result["lower_bound"], 3)
        self.assertEqual(result["required_lower_bound"], 25)


    def test_25x25_grid_certificate_passes(self):
        vertices, adj = grid_graph(25)
        cert = {"schema": SCHEMA, "side": 25,
                "branch_sets": [[i] for i in range(625)]}
        result = verify_grid_minor(vertices, adj, cert)
        self.assertEqual(result["verdict"], "PASS")
        self.assertTrue(result["proof_valid"])
        self.assertEqual(result["lower_bound"], 25)

    def test_missing_grid_edge_abstains(self):
        vertices, adj = grid_graph(3)
        adj[1].remove(2); adj[2].remove(1)
        cert = {"schema": SCHEMA, "side": 3,
                "branch_sets": [[i] for i in range(9)]}
        self.assertEqual(verify_grid_minor(vertices, adj, cert)["verdict"], "ABSTAIN")

    def test_disconnected_branch_set_abstains(self):
        vertices, adj = grid_graph(3)
        cert = {"schema": SCHEMA, "side": 3,
                "branch_sets": [[0, 8]] + [[i] for i in range(1,9)]}
        self.assertEqual(verify_grid_minor(vertices, adj, cert)["verdict"], "ABSTAIN")

    def test_overlapping_branch_sets_abstain(self):
        vertices, adj = grid_graph(3)
        cert = {"schema": SCHEMA, "side": 3,
                "branch_sets": [[0,1]] + [[i] for i in range(1,9)]}
        self.assertEqual(verify_grid_minor(vertices, adj, cert)["verdict"], "ABSTAIN")

    def test_unknown_vertex_abstains(self):
        vertices, adj = grid_graph(3)
        cert = {"schema": SCHEMA, "side": 3,
                "branch_sets": [[99]] + [[i] for i in range(1,9)]}
        self.assertEqual(verify_grid_minor(vertices, adj, cert)["verdict"], "ABSTAIN")

    def test_bad_schema_abstains(self):
        vertices, adj = grid_graph(2)
        cert = {"schema": "wrong", "side": 2,
                "branch_sets": [[i] for i in range(4)]}
        self.assertEqual(verify_grid_minor(vertices, adj, cert)["verdict"], "ABSTAIN")

    def test_heuristic_is_explicitly_not_a_certificate(self):
        vertices, adj = grid_graph(3)
        result = min_fill_upper_bound(vertices, adj)
        self.assertFalse(result["certified"])
        self.assertFalse(result["is_lower_bound"])
        self.assertGreaterEqual(result["upper_bound"], 3)


if __name__ == "__main__":
    unittest.main()
