---
lab6_change:
  id: CHG-20261125T165654Z
  candidate: "itsmlab.local/lab6-candidate:8fbae48cd981"
  stable: "ghcr.io/swasik/svcdesk-v2-seeded:2.0.0"
  strategy: canary
  change_type: standard
  risk: low
  rollback_plan: "Switch Caddy weights back to 100/0/0 via the admin API in one atomic POST /load call while svcdesk-stable:2.0.0 continues serving 100% of user traffic"
  started: 2026-11-25T16:56:54Z
  finished: 2026-11-25T16:57:06Z
  outcome: rolled-back
  reason: "latency gate failed in shadow: 91 of 246 canary searches exceeded 0.25s (share 0.3699186992 > threshold 0.1)"
  actions:
    - {at: 2026-11-25T16:56:56Z, action: "start svcdesk-canary with candidate image at weight 0", autonomy: closed-loop}
    - {at: 2026-11-25T16:56:56Z, action: "set weights 0/0/100 for shadow", autonomy: closed-loop}
    - {at: 2026-11-25T16:57:01Z, action: "read canary SLIs in shadow (tot=44, 5xx=0, slow=5, delta=44)", autonomy: read-only}
    - {at: 2026-11-25T16:57:06Z, action: "read canary SLIs in shadow (tot=246, 5xx=0, slow=91, delta=202)", autonomy: read-only}
    - {at: 2026-11-25T16:57:06Z, action: "set weights 100/0/0 (roll back: latency threshold exceeded in shadow)", autonomy: closed-loop}
---
# Change record

## Why this change type

This release is classified as a **standard** change (ITIL 4) because it follows a pre-authorised, repeatable, and fully automated canary procedure whose blast radius is strictly bounded by both an nginx shadow-traffic phase and a quantitative Prometheus SLO gate. Before any live user receives an answer from `itsmlab.local/lab6-candidate:8fbae48cd981`, 100% of incoming `GET /kb/search` traffic is mirrored through nginx (`weights 0/0/100`) while users continue receiving responses exclusively from `ghcr.io/swasik/svcdesk-v2-seeded:2.0.0`. Only after the candidate proves healthy across at least `150` mirrored searches does it enter the progressive weighted canary steps (`10 50%`). It would become a **normal** change requiring CAB assessment if the database schema, external API contract, or SLO definitions were modified, or if the automated rollback gate were bypassed.

## Risk and what bounds it

The risk is classified as **low** because user-visible failures are bounded well below the 150-request ceiling (). Under the shadow phase (`w = 0` for user answers, 40 mirrored searches/s), errors (`q >= 0.30`), slow responses (`q >= 0.30, d >= 1.2s`), and hangs (`k in [20, 120]`) are detected and rolled back before the candidate serves a single user answer (`blast radius <= 5`, satisfying `R-29`). Even during the subsequent 10% canary step (`w = 0.10, R = 40 req/s`), the gate checks Prometheus every `5s` against thresholds of `0.1` (availability burn rate `10` on objective `0.99`) and `0.1` (latency burn rate `2` on objective `0.95` at `0.25s`), plus a throughput liveness check that catches any post-shadow hang within two 5s scrapes (`c + R * w * q * D <= 55` failures), with a hard script deadline at `170s`.
