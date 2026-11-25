---
lab6_change:
  id: CHG-20261125T165442Z
  candidate: "itsmlab.local/lab6-candidate:d98676193c9b"
  stable: "ghcr.io/swasik/svcdesk-v2-seeded:2.0.0"
  strategy: canary
  change_type: standard
  risk: low
  rollback_plan: "Switch Caddy weights back to 100/0/0 via the admin API in one atomic POST /load call while svcdesk-stable:2.0.0 continues serving 100% of user traffic"
  started: 2026-11-25T16:54:42Z
  finished: 2026-11-25T16:55:55Z
  outcome: promoted
  reason: "candidate passed nginx shadow phase and all weighted canary steps (10 50%) within SLO burn-rate thresholds"
  actions:
    - {at: 2026-11-25T16:54:43Z, action: "start svcdesk-canary with candidate image at weight 0", autonomy: closed-loop}
    - {at: 2026-11-25T16:54:43Z, action: "set weights 0/0/100 for shadow", autonomy: closed-loop}
    - {at: 2026-11-25T16:54:49Z, action: "read canary SLIs in shadow (tot=98, 5xx=0, slow=0, delta=98)", autonomy: read-only}
    - {at: 2026-11-25T16:54:54Z, action: "read canary SLIs in shadow (tot=298, 5xx=1, slow=0, delta=200)", autonomy: read-only}
    - {at: 2026-11-25T16:54:54Z, action: "set weights 90/10/0 for step-1-10pct", autonomy: closed-loop}
    - {at: 2026-11-25T16:54:59Z, action: "read canary SLIs in step-1-10pct (tot=116, 5xx=1, slow=0, delta=116)", autonomy: read-only}
    - {at: 2026-11-25T16:55:04Z, action: "read canary SLIs in step-1-10pct (tot=136, 5xx=1, slow=0, delta=20)", autonomy: read-only}
    - {at: 2026-11-25T16:55:09Z, action: "read canary SLIs in step-1-10pct (tot=156, 5xx=1, slow=0, delta=20)", autonomy: read-only}
    - {at: 2026-11-25T16:55:14Z, action: "read canary SLIs in step-1-10pct (tot=176, 5xx=1, slow=0, delta=20)", autonomy: read-only}
    - {at: 2026-11-25T16:55:19Z, action: "read canary SLIs in step-1-10pct (tot=196, 5xx=1, slow=0, delta=20)", autonomy: read-only}
    - {at: 2026-11-25T16:55:25Z, action: "read canary SLIs in step-1-10pct (tot=216, 5xx=1, slow=0, delta=20)", autonomy: read-only}
    - {at: 2026-11-25T16:55:30Z, action: "read canary SLIs in step-1-10pct (tot=236, 5xx=1, slow=0, delta=20)", autonomy: read-only}
    - {at: 2026-11-25T16:55:35Z, action: "read canary SLIs in step-1-10pct (tot=256, 5xx=1, slow=0, delta=20)", autonomy: read-only}
    - {at: 2026-11-25T16:55:35Z, action: "set weights 50/50/0 for step-2-50pct", autonomy: closed-loop}
    - {at: 2026-11-25T16:55:40Z, action: "read canary SLIs in step-2-50pct (tot=20, 5xx=0, slow=0, delta=20)", autonomy: read-only}
    - {at: 2026-11-25T16:55:45Z, action: "read canary SLIs in step-2-50pct (tot=120, 5xx=1, slow=0, delta=100)", autonomy: read-only}
    - {at: 2026-11-25T16:55:50Z, action: "read canary SLIs in step-2-50pct (tot=220, 5xx=1, slow=0, delta=100)", autonomy: read-only}
    - {at: 2026-11-25T16:55:55Z, action: "read canary SLIs in step-2-50pct (tot=320, 5xx=1, slow=0, delta=100)", autonomy: read-only}
    - {at: 2026-11-25T16:55:55Z, action: "set weights 0/100/0 (promote candidate after passing shadow and all canary steps)", autonomy: closed-loop}
---
# Change record

## Why this change type

This release is classified as a **standard** change (ITIL 4) because it follows a pre-authorised, repeatable, and fully automated canary procedure whose blast radius is strictly bounded by both an nginx shadow-traffic phase and a quantitative Prometheus SLO gate. Before any live user receives an answer from `itsmlab.local/lab6-candidate:d98676193c9b`, 100% of incoming `GET /kb/search` traffic is mirrored through nginx (`weights 0/0/100`) while users continue receiving responses exclusively from `ghcr.io/swasik/svcdesk-v2-seeded:2.0.0`. Only after the candidate proves healthy across at least `150` mirrored searches does it enter the progressive weighted canary steps (`10 50%`). It would become a **normal** change requiring CAB assessment if the database schema, external API contract, or SLO definitions were modified, or if the automated rollback gate were bypassed.

## Risk and what bounds it

The risk is classified as **low** because user-visible failures are bounded well below the 150-request ceiling (). Under the shadow phase (`w = 0` for user answers, 40 mirrored searches/s), errors (`q >= 0.30`), slow responses (`q >= 0.30, d >= 1.2s`), and hangs (`k in [20, 120]`) are detected and rolled back before the candidate serves a single user answer (`blast radius <= 5`, satisfying `R-29`). Even during the subsequent 10% canary step (`w = 0.10, R = 40 req/s`), the gate checks Prometheus every `5s` against thresholds of `0.1` (availability burn rate `10` on objective `0.99`) and `0.1` (latency burn rate `2` on objective `0.95` at `0.25s`), plus a throughput liveness check that catches any post-shadow hang within two 5s scrapes (`c + R * w * q * D <= 55` failures), with a hard script deadline at `170s`.
