# Security audit — 2027-01-02

## Scope and provenance

- Repository: `HeavenzFire/HeavenzFire-Swarm-Engine`
- Audit base: `2bd8ff4466c5f6c88f5c27af965f32add80d6907`
- Working branch: `fix/security-audit-20270102`
- Branch-only changes; no main write, merge, PR, paid API call, or quota bypass.
- Reviewed the swarm continuous workflow, reusable Ollama shard workflow, 10k caller workflow, Ollama provisioning/inference endpoint handling, and code-search results for workflow permissions, secret references, and dangerous triggers.

## Fixed in this branch

1. **Ollama endpoint trust boundary.** `Engine` now rejects non-loopback hosts, HTTPS/non-HTTP schemes, URL credentials, paths, queries, fragments, and invalid ports at construction time. The provisioning script applies the same loopback-only policy to `OLLAMA_HOST`. This closes the prior path where a configured remote host could receive prompts or model-pull requests.
2. **Reusable-workflow input validation.** The shard workflow now validates logical run IDs, resume IDs, wave values, shard counts, and shard indexes before using values in filesystem paths or Git refs.
3. **Least-privilege workflow permissions.** The 10k caller workflow now defaults to `contents: read`; write access is scoped to the shard-publisher calls and the evidence-publishing job instead of every job.
4. **Checkout credential persistence.** The continuous swarm workflow disables persisted checkout credentials in both jobs.
5. **Shell/bootstrap hardening.** Replaced direct `curl | sh` execution in the reviewed Ollama workflows with HTTPS/TLS 1.2 download-to-file, non-empty-file check, explicit execution, and cleanup; added strict Bash mode and bounded Ollama readiness checking.
6. **Regression coverage.** Added tests for endpoint allow/deny cases, provisioner endpoint restrictions, worker bounds, workflow permission/trigger/secret contracts, reusable-workflow input validation, and installer invocation shape. Corrected the pre-existing inference test to pass its endpoint in the endpoint field rather than the priority field.

## Findings still open / limitations

- **Unpinned Ollama installer:** the reviewed workflows still execute the installer fetched from `https://ollama.com/install.sh`. Transport is constrained to HTTPS/TLS and the script is staged before execution, but content is not pinned by a verified digest or signature. This remains a supply-chain residual; a trusted, independently verified installer digest or a pinned and verified runtime image is needed to close it.
- **Mutable action tags:** several workflows still reference version tags such as `actions/checkout@v4` and `actions/upload-artifact@v4`. Some other workflows already use commit-pinned actions. This lane did not mass-rewrite unrelated workflow action versions without independently checking each upstream SHA.
- **Repository-wide coverage is not exhaustive:** GitHub code search is useful for targeted patterns but is not a substitute for a complete checkout-based static scan or GitHub's secret-scanning service. No secret values were retrieved or reproduced. Search results did not find `pull_request_target`, `packages: write`, or `id-token: write`; three workflows declare contents write, and the 10k caller's broad grant was narrowed here.
- **Gemini workflows:** secret references remain in separate live-inference workflows. Their dispatch path has explicit approval/free-tier/quota/budget gates; this branch did not dispatch them or access any credential.

## Validation status

The branch CI run is the execution authority for tests. Until its exact-head result is fetched, test execution and CI status are **PENDING / UNKNOWN**, not passed. No local test execution is claimed in this report.
