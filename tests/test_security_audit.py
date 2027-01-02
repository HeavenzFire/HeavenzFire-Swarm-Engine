import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from inference_swarm import Engine, Swarm

PROVISION_PATH = ROOT / "scripts" / "provision-ollama-model.py"
spec = importlib.util.spec_from_file_location("provision_ollama_model", PROVISION_PATH)
provision = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provision)


class SecurityAuditTests(unittest.TestCase):
    def test_engine_accepts_only_loopback_http(self):
        for endpoint in (
            "http://127.0.0.1:11434",
            "http://localhost:11434",
            "http://[::1]:11434",
        ):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(Engine("test", "model", 1, endpoint).endpoint, endpoint)

    def test_engine_rejects_remote_or_ambiguous_endpoints(self):
        for endpoint in (
            "https://127.0.0.1:11434",
            "http://8.8.8.8:11434",
            "http://localhost.evil.example:11434",
            "http://user:pass@127.0.0.1:11434",
            "http://127.0.0.1:11434/path",
            "http://127.0.0.1:11434/?next=evil",
            "http://127.0.0.1:11434/#fragment",
        ):
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ValueError):
                    Engine("test", "model", 1, endpoint)

    def test_provisioner_rejects_remote_hosts(self):
        for endpoint in (
            "https://localhost:11434",
            "http://10.0.0.2:11434",
            "http://user@localhost:11434",
            "http://localhost:11434/x",
        ):
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ValueError):
                    provision.validate_loopback_base(endpoint)

    def test_provisioner_accepts_loopback(self):
        self.assertEqual(
            provision.validate_loopback_base("http://127.0.0.1:11434/"),
            "http://127.0.0.1:11434",
        )

    def test_swarm_bounds_workers_and_empty_engines(self):
        swarm = Swarm(transport=lambda engine, prompt: "ok")
        for workers in (0, 65, -1):
            with self.subTest(workers=workers):
                with self.assertRaises(ValueError):
                    swarm.parallel_shards(["x"], max_workers=workers)
        with self.assertRaises(ValueError):
            Swarm(engines=[], transport=lambda engine, prompt: "ok")

    def test_workflow_security_contract(self):
        workflow = (ROOT / ".github" / "workflows" / "swarm-continuous.yml").read_text()
        self.assertIn("permissions:\\n  contents: read", workflow.replace("\\n", "\n"))
        self.assertNotIn("pull_request_target:", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertNotIn("curl -fsSL $host.com/install.sh | sh", workflow)
        self.assertIn("curl --proto '=https' --tlsv1.2 -fsSLo", workflow)
        self.assertEqual(workflow.count("persist-credentials: false"), 2)
        self.assertIn("fix/security-audit-20270102", workflow)

    def test_reusable_shard_workflow_validates_inputs_and_bootstrap(self):
        workflow = (ROOT / ".github" / "workflows" / "ollama-swarm-shard.yml").read_text()
        self.assertIn('[[ "$HF_LOGICAL_RUN_ID" =~ ^run-[0-9]{1,20}$ ]]', workflow)
        self.assertIn('[[ "$HF_WAVE" =~ ^(144|1000|10000)$ ]]', workflow)
        self.assertNotIn("curl -fsSL https://ollama.com/install.sh | sh", workflow)
        self.assertIn("curl --proto '=https' --tlsv1.2 -fsSLo", workflow)

    def test_large_swarm_workflow_scopes_write_permission(self):
        workflow = (ROOT / ".github" / "workflows" / "ollama-10k-swarm.yml").read_text()
        self.assertIn("permissions:\n  contents: read", workflow)
        self.assertNotIn("permissions:\n  contents: write", workflow)
        self.assertIn("  wave144:\n    permissions:\n      contents: write", workflow)
        self.assertIn("  wave1000:\n    permissions:\n      contents: write", workflow)
        self.assertIn("  wave10000:\n    permissions:\n      contents: write", workflow)
        self.assertIn("  publish-network-evidence:\n    needs:", workflow)
        self.assertIn("resume_run_id_invalid", workflow)


if __name__ == "__main__":
    unittest.main()
