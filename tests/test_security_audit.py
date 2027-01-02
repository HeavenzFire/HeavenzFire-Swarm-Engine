import importlib.util
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from inference_swarm import Engine, Swarm

PROVISION_PATH = Path(__file__).resolve().parents[1] / "scripts" / "provision-ollama-model.py"
spec = importlib.util.spec_from_file_location("provision_ollama_model", PROVISION_PATH)
provision = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provision)


def test_engine_accepts_only_loopback_http():
    for endpoint in (
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "http://[::1]:11434",
    ):
        assert Engine("test", "model", 1, endpoint).endpoint == endpoint


def test_engine_rejects_remote_or_ambiguous_endpoints():
    for endpoint in (
        "https://127.0.0.1:11434",
        "http://8.8.8.8:11434",
        "http://localhost.evil.example:11434",
        "http://user:pass@127.0.0.1:11434",
        "http://127.0.0.1:11434/path",
        "http://127.0.0.1:11434/?next=evil",
        "http://127.0.0.1:11434/#fragment",
    ):
        try:
            Engine("test", "model", 1, endpoint)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe endpoint accepted: {endpoint}")


def test_provisioner_rejects_remote_hosts():
    for endpoint in ("https://localhost:11434", "http://10.0.0.2:11434",
                     "http://user@localhost:11434", "http://localhost:11434/x"):
        try:
            provision.validate_loopback_base(endpoint)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe provisioner endpoint accepted: {endpoint}")


def test_provisioner_accepts_loopback():
    assert provision.validate_loopback_base("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"


def test_swarm_bounds_workers_and_empty_engines():
    swarm = Swarm(transport=lambda engine, prompt: "ok")
    for workers in (0, 65, -1):
        try:
            swarm.parallel_shards(["x"], max_workers=workers)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe worker count accepted: {workers}")
    try:
        Swarm(engines=[], transport=lambda engine, prompt: "ok")
    except ValueError:
        pass
    else:
        raise AssertionError("empty engine list accepted")


def test_workflow_security_contract():
    workflow = (Path(__file__).resolve().parents[1] /
                ".github" / "workflows" / "swarm-continuous.yml").read_text()
    assert "permissions:\n  contents: read" in workflow
    assert "pull_request_target:" not in workflow
    assert "secrets." not in workflow
    assert "curl -fsSL $host.com/install.sh | sh" not in workflow
    assert "curl --proto '=https' --tlsv1.2 -fsSLo" in workflow
    assert workflow.count("persist-credentials: false") == 2
    assert "fix/security-audit-20270102" in workflow

def test_reusable_shard_workflow_validates_inputs_and_uses_minimal_shell_bootstrap():
    workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" /
                "ollama-swarm-shard.yml").read_text()
    assert '[[ "$HF_LOGICAL_RUN_ID" =~ ^run-[0-9]{1,20}$ ]]' in workflow
    assert '[[ "$HF_WAVE" =~ ^(144|1000|10000)$ ]]' in workflow
    assert "curl -fsSL https://ollama.com/install.sh | sh" not in workflow
    assert "curl --proto '=https' --tlsv1.2 -fsSLo" in workflow


def test_large_swarm_workflow_scopes_write_permission_to_publish_jobs():
    workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" /
                "ollama-10k-swarm.yml").read_text()
    assert "permissions:\n  contents: read" in workflow
    assert "permissions:\n  contents: write" not in workflow
    for job in ("wave144:", "wave1000:", "wave10000:", "publish-network-evidence:"):
        assert job in workflow
    assert "resume_run_id_invalid" in workflow
