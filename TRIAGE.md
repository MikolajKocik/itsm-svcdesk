---
lab5_triage:
  image: ghcr.io/mikolajkocik/itsm-svcdesk@sha256:bfdc15b48ea9512de68c4470485676bc1919a61e6ed3c2a82ec27236880a75a6
  sarif_receipt: 432
---
<!-- ai-generated: 80% - triage table and bake-off analysis drafted with Gemini from canary SARIF and bakeoff.json -->
# Triage

What the gates and the reporting scanners found on my service, and what I did about each (CI-SPEC.md P-11, P-12).

| Tool | Rule | Decision | Reason |
|---|---|---|---|
| trivy | GHSA-6v7p-g79w-8964 | fix | Fixed in `Dockerfile:13-17` by running `apt-get update && apt-get upgrade -y` (patching Debian `zlib1g`), pinning current releases in `requirements.txt`, and running `pip uninstall -y pip` after installation so `pip`'s vendored `msgpack` and `urllib3` are not shipped in the runtime image. |
| semgrep | dockerfile.security.missing-user.missing-user | accept | `Dockerfile:28` starts `uvicorn` without a non-root `USER` instruction because the compose contract mounts the named volume `svcdesk-data` at `/data` with root ownership (`SVCDESK_DB=/data/svcdesk.db`); accepted for the sandboxed course runtime. |
| semgrep | python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected | false-positive | `agent/prom_mcp.py:34` calls `urllib.request.urlopen(url)` on a URL constructed strictly from the trusted `PROMETHEUS_URL` base (`http://prometheus:9090`) and `urllib.parse.urlencode` parameters, so arbitrary URL schemes (`file://`) or SSRF targets cannot be injected. |

## Bake-off

Across the 10 seeded defects in `lab5-canary` (`A01`, `A02`, `A03`, `A09`, `A12`, `C02`, `C04`, `C06`, `D05`, `D08`), our `bakeoff.json` confusion matrix shows distinct specialization across the five scanners:

1. **Per-tool summary:**
   - **`gitleaks`:** `tp=2, fp=0, fn=8` (`precision=1.0, recall=0.2, f1=0.3333`) — caught the structured JWT in `lab5-canary/config/cmdb_token.py:3` (`C02`) and the high-entropy API key in `lab5-canary/config/search.py:3` (`C06`), with zero false positives.
   - **`grype`:** `tp=2, fp=0, fn=8` (`precision=1.0, recall=0.2, f1=0.3333`) — matched all 14 advisories against the two vulnerable packages in `lab5-canary/requirements.txt` (`PyYAML==5.3.1` for `D05` and `urllib3==1.26.4` for `D08`).
   - **`osv-scanner`:** `tp=2, fp=0, fn=8` (`precision=1.0, recall=0.2, f1=0.3333`) — identical defect-level performance to `grype`, detecting both `D05` (`PyYAML`) and `D08` (`urllib3`) in `lab5-canary/requirements.txt` with `precision=1.0`.
   - **`trivy`:** `tp=3, fp=0, fn=7` (`precision=1.0, recall=0.3, f1=0.4615`) — because `trivy fs` runs with `--scanners vuln,secret`, it caught both dependency defects (`D05`, `D08`) plus the JWT secret (`C02`) while maintaining `precision=1.0` (`fp=0`).
   - **`semgrep`:** `tp=5, fp=1, fn=5` (`precision=0.8333, recall=0.5, f1=0.625`) — achieved the highest recall and F1 by catching three code-level CWEs (`A01` MD5 password hashing in `agent_accounts.py:7`, `A02` `subprocess.run(..., shell=True)` in `attachment_export.py:11`, `A09` unsafe `yaml.load` in `rules_loader.py:7`) plus two secrets (`C02`, `C06`), at the cost of 1 false positive in `lab5-canary/app/etag.py:7` (`insecure-hash-algorithm-sha1` on a benign HTTP ETag hash).

2. **Which detectors belong in a hard CI gate vs. reporting-only:**
   - I would keep **`trivy` (for HIGH/CRITICAL fixable vulnerabilities)** and **`gitleaks` (for secrets)** as hard, build-breaking gates, because both achieved `precision=1.0` (`fp=0`) on the canary and target unambiguous, mechanically verifiable defects (known CVEs in manifests/images and structured credential tokens).
   - By contrast, **`semgrep` (`p/default`)** had the best recall (`0.5`) and F1 (`0.625`) but produced `fp=1` (`precision=0.8333`) inside `lab5-canary/app/etag.py:7` and two audit findings outside `lab5-canary/`. Putting generic SAST rulesets (`p/default`) in a blocking gate without curation causes alert fatigue; instead, `semgrep` belongs in reporting/code-scanning, while only narrow, codebase-specific rules verified with `semgrep --test` (like our `semgrep/rules.yml`) should gate merges.

3. **Surprising cells in the matrix:**
   - It was striking that **`trivy`'s built-in secret scanner missed `C06`** (`lab5-canary/config/search.py:3`, a generic API key variable assignment) even though both `gitleaks` and `semgrep` caught it (`trivy` `tp=3` vs. `2 vuln + 2 secret = 4` if it had matched `gitleaks`). Conversely, `semgrep` (`p/default`) acted as a surprisingly effective secret scanner, matching `gitleaks` (`C02` and `C06`) in addition to finding three AST code vulnerabilities.

4. **What the unfound defects (`A03`, `A12`, `C04`) have in common:**
   - Three defects were missed by all five tools: **`A03`** (path traversal `CWE-22` via `os.path.join(ATTACHMENT_DIR, name)` in `attachment_read.py:9-10`), **`A12`** (broken object-level authorization `CWE-639` in `ticket_access.py:12-17`), and **`C04`** (a readable, low-entropy passphrase secret `JWT_SECRET = "correct-horse-battery-staple-svcdesk-dev"` in `jwt_secret.py:2`).
   - All three require **semantic, cross-function, or domain context** rather than local syntax or token signatures: `A12` looks like ordinary Python boolean logic unless the scanner understands the application's authorization policy; `A03` uses standard file APIs without a taint sink rule in `p/default` for unvalidated path joins outside a web framework route decorator; and `C04` has neither a vendor prefix (`eyJ...`, `ghp_`) nor high Shannon entropy.

5. **Why every recall in this bake-off is an upper bound:**
   - Seeded canary defects are **textbook, self-contained single-file patterns** (one-line `shell=True`, `yaml.load`, `hashlib.md5`, pinned multi-year-old `PyYAML`/`urllib3`) deliberately chosen from well-known CWE archetypes. In production systems, vulnerabilities span multiple modules, custom wrappers, indirect dependencies, and business-logic invariants (like `A12`), where static pattern matchers have far lower recall than the `0.20–0.50` observed on this synthetic benchmark.
