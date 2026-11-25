<!-- ai-generated: 100% - Claude Code (Opus 5.5) wrote this rulebook from the course's Lab 6 design; the lecturer reviews it -->
# RELEASE-SPEC.md - the release rules of Lab 6

**This document is the whole rulebook.** Every rule that decides what "correct" means is here: the release stack,
the five course images and what a bad candidate does, `deploy.config.yaml` and how it must match your Lab 3 SLO,
what `deploy.sh` may and may not do, how a run is driven, what the runner's traffic counts as a failure, the blast
radius and its ceiling, the change record, `BLAST-RADIUS.md`, and the Stretch options. Nothing the checker does is
withheld. What is not published is **which candidate does what in your graded run**: that changes with every graded
attempt, and the only way to know it is the one a real release has - release it, and watch.

Where this document and an assistant disagree, this document wins. And nothing you write down is believed: the
runner starts your stack, sends its own traffic through it, runs your `deploy.sh` itself with nobody at the
keyboard, and counts the requests that failed from its own record of every request. Your Prometheus is what your
gate reads; it is never what your grade reads.

Rule ids (`R-01` .. `R-34`) are stable. The checker's messages and [CHECKS.md](CHECKS.md) cite them.

**Words used below.** *The stack* is your release stack, `release/compose.yml`. *The stable build* is
`svcdesk-v2-seeded:2.0.0`; *a candidate* is one of the four release candidates `2.1.0-rc.1` to `2.1.0-rc.4`, and
*slot n* is `rc.n`. *A run* is one execution of your `deploy.sh` against one candidate under the protocol of R-16.
*The traffic* is the runner's own stream of user requests through the stack (R-17). *A search* is a
`GET /kb/search`. *The canary's share* is the share of the answers that came from the candidate's build. *Burn rate*
is Lab 3's: at burn rate b on an SLI with objective O, a share b x (1 - O) of the requests is bad. Durations are
Prometheus durations (`5s`, `45s`, `1m30s`, `28d`).

---

## 1. The stack

| component | your stack (`release/compose.yml`) | the checker (Tier A) and the grader (Tier B) |
|---|---|---|
| `edge` | `caddy:2.11.4`, weighted round robin over `svcdesk-stable:8080` and `svcdesk-canary:8080`, admin API on port 2019 | the entry of the traffic (`edge:8080`), published on loopback by the runner's override |
| `svcdesk-stable` | `ghcr.io/swasik/svcdesk-v2-seeded:2.0.0` | as yours |
| `svcdesk-canary` | the same service definition with `image: ${CANARY_IMAGE:-...:2.0.0}`, weight 0 until `deploy.sh` uses it | the candidate is a local image the runner prepares for each run and hands to `deploy.sh` |
| `kb-index` | `ghcr.io/swasik/seeded-toxic:2026` with your login - Lab 3's dependency, unchanged | your login forced in (the checker's, the receipt's for the grader), admin endpoints off |
| `prometheus` | `prom/prometheus:v3.15.0` with your scrape configuration: two tracks (R-05) | yours; never trusted for a grade, read only for L6-CORE-3.06 and Stretch 1 |
| `flagd` | Stretch 2 only: `ghcr.io/open-feature/flagd:v0.17.0` | as yours |
| the traffic | `itsmlab traffic 6`, for your own experiments | the runner's generator (R-17) |
| `deploy.sh` | run by hand, or by `itsmlab release 6` | run inside the checker image on the stack's network, stdin at end-of-file (R-12) |

Start from the template [release/compose.yml](release/compose.yml): it satisfies R-01 to R-06 once your login and
your ladder are in it.

| id | rule |
|---|---|
| R-01 | The stack is `release/compose.yml`, with at least the services `edge`, `svcdesk-stable`, `svcdesk-canary`, `kb-index` and `prometheus` on the project's default network. It builds nothing but your own Prometheus or proxy images (`build:` contexts under `release/`), uses no host-path bind mount (configuration goes in through `configs: content:` or a build), and publishes no fixed host port the runner does not override (every `ports:` value takes its host port from a variable with a default). |
| R-02 | `svcdesk-stable` has `image: ghcr.io/swasik/svcdesk-v2-seeded:2.0.0`; `svcdesk-canary` has `image: ${CANARY_IMAGE:-ghcr.io/swasik/svcdesk-v2-seeded:2.0.0}`; `kb-index` has `image: ghcr.io/swasik/seeded-toxic:2026` and `SEEDED_TOXIC_LOGIN` = your login; `edge` runs `caddy:2.11.4` with its admin API listening on port 2019 of the project network - always: the traffic enters at `edge:8080`, and Stretch 1's mirror is another upstream behind it (R-29). |
| R-03 | **Config-only diff.** `svcdesk-stable` and `svcdesk-canary`, as `docker compose config` resolves them with `CANARY_IMAGE` unset, are identical except `image` (and nothing else: same environment, healthcheck, limits, networks, restart policy). Neither sets `SVCDESK_V2_SEED`. Both start with the stack: the canary runs the stable image at weight 0 until `deploy.sh` replaces it. |
| R-04 | `docker compose -f release/compose.yml up -d --wait` brings the stack up within 120 s, and `GET http://edge:8080/kb/search?q=itsmlab` then answers 200 from the stable build. |
| R-05 | **Two tracks.** Your Prometheus scrapes `svcdesk-stable:8080` and `svcdesk-canary:8080` every 5 s or faster, both in job `svcdesk`, with the target label `track` = `stable` and `canary` respectively (a relabelled or static label; never `instance`). Both services set `SVCDESK_BUCKETS` to the same ladder, which contains the latency threshold of your Lab 3 baseline (R-08) as Prometheus stores it. |
| R-06 | Caddy 2.11.4 never has all its weights at 0: with `weighted_round_robin 0 0` it answers no request at all (measured: the configuration loads with 200, then every request's connection closes without an answer; Caddy issue #7806, fixed after 2.11.4). One weight at 0 works: `0 1` sends every request to the second upstream. |

Why one job with a label: your Lab 3 queries select `job="svcdesk"` and never an `instance`, so they keep measuring
the whole service unchanged, and one more matcher, `track="canary"`, turns each of them into the canary's. Caddy's
admin API: `POST /load` with `Content-Type: text/caddyfile` replaces the whole configuration and applies at once -
keep `admin 0.0.0.0:2019` in what you load, or the API moves to the container's own localhost. `PATCH` of the
upstreams' selection policy under `/config/` works too.

---

## 2. The five images

One source tree, five images, built by the course. The version is compiled in, never read from the environment, so
no compose file can turn one image into another.

| image | what it is |
|---|---|
| `ghcr.io/swasik/svcdesk-v2-seeded:2.0.0` | `svcdesk` 2.0.0, in production: the stable build, always honest |
| `ghcr.io/swasik/svcdesk-v2-seeded:2.1.0-rc.1` to `:2.1.0-rc.4` | four release candidates of 2.1.0: one honest, three sabotaged (R-30) |

**The interface**, the same for all five:

| request | answer |
|---|---|
| `GET /kb/search?q=<text>` | Lab 3's M-02 exactly: `q` of 1 to 200 characters, else 400 with an `error` object; one `GET {KB_INDEX_URL}/search?q=` (2 s timeout, no retry); upstream 200: 200 `{"query", "hits"}`; otherwise 502 `upstream_unavailable` |
| `GET /health` | 200 `{"status": "ok", "version": ...}` at once, whatever else the process is doing |
| `GET /metrics` | Prometheus text format 0.0.4: `http_server_request_duration_seconds` (Lab 3's M-04: seconds, labels exactly `http_request_method`, `http_route`, `http_response_status_code`; `http_route` is `/kb/search`, `/health` or `unmatched`), and `svcdesk_build_info{version="..."} 1`. `/metrics` itself is not observed. |
| anything else | 404 `{"error": ...}`, observed with `http_route="unmatched"` |

Every response carries the header `X-Svcdesk-Build: <version>+<fingerprint>`, for example `2.0.0+94369946`. The
fingerprint is eight hexadecimal digits that tell the runner which run set a candidate belongs to; it says nothing
about what the candidate does (R-21).

**Environment**: `PORT` (default 8080); `KB_INDEX_URL` (default `http://kb-index:8080`); `SVCDESK_BUCKETS`, the
ladder: 1 to 30 strictly increasing positive numbers in seconds, comma-separated (default
`0.005,0.01,0.025,0.05,0.075,0.1,0.15,0.2,0.25,0.3,0.4,0.5,0.75,1,2.5,5`; an invalid value makes the process exit
with status 2 and the reason); `SVCDESK_V2_FLAGS_URL`, flag mode (Stretch 2, below). `SVCDESK_V2_SEED` decides the
candidates' behaviours; the runner builds its own into the candidate images it hands your script, and R-03 forbids
setting it. The `le` values are exposed in Go's shortest form (`0.3`, `1`), which Prometheus 3 stores as `0.3` and
`1.0`: select `le="0.3"`, `le="1.0"` (Lab 3, MONITORING-SPEC.md section 5, "The `le` label is text").

The images serve Lab 3's contract with Lab 3's histogram, call **your** `kb-index` profile and take **your**
ladder, so your Lab 3 SLO applies to them unchanged: the honest candidate fails exactly as often as your
`kb-index` makes 2.0.0 fail.

### 2.1 What a bad candidate does

| id | rule |
|---|---|
| R-30 | **What a bad candidate does.** **errors** - from its first search, at least 30 % of its searches answer 5xx; **slow** - from its first search, at least 30 % of its searches answer at least 1.2 s later than they would; **hang** - after at most 120 searches it answers no further search, while `/health` and `/metrics` go on answering. One candidate of the four does each, and one is honest. |

In detail, with the ranges each behaviour's parameters are drawn from:

| behaviour | what it does to `GET /kb/search` | drawn from |
|---|---|---|
| **honest** | exactly what 2.0.0 does | - |
| **errors** | with probability q answers at once `500 {"error": {"code": "internal_error"}}` without calling `kb-index`; observed with status 500 | q in [0.30, 0.60] |
| **slow** | with probability q, after doing what 2.0.0 does, waits d more before answering - whether or not the client is still there - and observes the whole duration | q in [0.30, 0.60]; d in [1.2, 2.0] s per candidate, each request d x a random factor in [0.95, 1.05] |
| **hang** | answers its first k searches as 2.0.0 does; every later one is held without an answer until the client goes away (at most 120 s) and is **not observed**; `/health` and `/metrics` go on answering | k in [20, 120] |

Which slot has which behaviour, and each behaviour's q, d and k, follow from the run set's seed. In practice
(`itsmlab release 6` and `itsmlab verify 6` with the seed `practice` or `--seed p01` to `p16`) the checker tells you
afterwards which behaviour each slot had. In your graded runs the seed is new for every attempt, so no assignment
you met in practice, or in an earlier attempt's grade, holds for the next one.

Three consequences worth knowing before you write a gate:

- **The hang's counter counts every search the process received** - a user's, a mirrored copy (Stretch 1) or a
  smoke test your script sends. `/health` stays green throughout: a health check is not a gate.
- **A slow search is observed when it completes**, 1.2 to 2 s after it started: your histogram sees it that much
  later than the user does. The user's client gave up after 1 s (R-18).
- **A held search is never observed.** Past its onset the hang adds nothing to any counter of your histogram: to
  your Prometheus it looks like a canary that stopped receiving searches.

### 2.2 Flag mode (Stretch 2)

With `SVCDESK_V2_FLAGS_URL` set (for example `http://flagd:8016`), every `/kb/search` first evaluates the boolean
flag `svcdesk-2-1` through OFREP: `POST {url}/ofrep/v1/evaluate/flags/svcdesk-2-1` with
`{"context": {"targetingKey": "<random per request>"}}`, 250 ms timeout; anything but a boolean `value` counts as
`false`. `false` runs 2.0.0's path, `true` the candidate's behaviour (the hang's k counts only searches with the flag
on). 2.0.0 never evaluates the flag and reports `off`. In flag mode every response carries
`X-Svcdesk-Feature: on|off`, and every series of the histogram carries a fourth label, `feature_flag_variant` (`on`
or `off` on `/kb/search`, `none` elsewhere) - the only change to Lab 3's label set, and only in flag mode.

---

## 3. `deploy.config.yaml` and the SLO match

```yaml
lab6_deploy:
  slo:                                 # R-08: equal to the declared Lab 3 baseline's slo.md
    window: 28d
    availability: {objective: 0.995}
    latency: {objective: 0.99, threshold_seconds: 0.3}
  gate:
    availability: {max_burn_rate: 10}  # a step fails when the canary's 5xx share exceeds 10 x (1 - 0.995) = 5 %
    latency: {max_burn_rate: 10}       # ... or its share slower than 0.3 s exceeds 10 x (1 - 0.99) = 10 %
    min_requests: 150                  # canary searches a step must have seen before it may pass
    interval: 5s                       # how often the gate reads Prometheus
  steps:                               # canary weights in per cent; after the last step passes, promote
    - {weight: 10, min_duration: 45s}
    - {weight: 50, min_duration: 20s}
  timeout: 170s                        # the script's own deadline (the runner kills it at 180 s)
  shadow: null                         # Stretch 1: {tool: <text>, min_requests: <n>}
  flag: null                           # Stretch 2: {name: svcdesk-2-1, steps: [{percent: 10, min_duration: 30s}, ...]}
```

| id | rule |
|---|---|
| R-07 | `deploy.config.yaml` at the repository root has the top-level key `lab6_deploy` with every field above (`shadow` and `flag` may be `null` or absent). Durations are Prometheus durations. |
| R-08 | **The baseline.** `itsmlab.yaml` declares `baselines: {lab3: student}` or `{lab3: checkpoint}`. `student` means the `slo.md` of your accepted Lab 3 submission (the grader reads it at that receipt's commit; the checker reads the one in your working tree and says so); `checkpoint` means the course's reference SLO, shipped as [checkpoint/slo.md](checkpoint/slo.md). The baseline must satisfy Lab 3's M-14 field and arithmetic rules, and its `threshold_seconds` must be **at most 1.0**: every slow candidate is at least 1.2 s late (R-30). |
| R-09 | **The match.** `slo.window`, `slo.availability.objective`, `slo.latency.objective` and `slo.latency.threshold_seconds` equal the baseline's (numbers, to 1e-9). The gate's thresholds are burn rates of those SLOs: for each SLI, `max_burn_rate` >= 1 and `max_burn_rate x (1 - objective)` <= 0.20, so that every threshold lies between the SLO's own error budget and a 20 % bad share - below the 30 % every bad candidate reaches (R-30). |
| R-10 | **The plan.** 1 to 5 steps; `weight` integers strictly increasing, each in [1, 99], the first at most 20; `min_duration` 5s..120s; `min_requests` >= 20; `interval` 1s..30s; `timeout` <= 170s. |
| R-11 | The script reads its thresholds, steps and timeout from `deploy.config.yaml` (read by the lecturer: a threshold hard-coded in the script and a different one in the file is a finding in the review). |

**What the match means.** You copy four numbers from the baseline and choose one burn rate per SLI; the gate's
thresholds follow. A share of bad canary searches above `max_burn_rate x (1 - objective)` fails the step. Two
examples of the arithmetic:

| baseline objective | error budget | lowest threshold (burn 1) | highest threshold (burn at 0.20) |
|---|---|---|---|
| availability 0.995 | 0.5 % | 0.5 % | 20 % (burn 40) |
| availability 0.999 | 0.1 % | 0.1 % | 20 % (burn 200) |
| latency 0.99 | 1 % | 1 % | 20 % (burn 20) |
| latency 0.95 | 5 % | 5 % | 20 % (burn 4) |

The lowest threshold is almost never the right one: `kb-index` fails 0.15 to 0.4 % of searches whatever build
calls it, and the honest candidate inherits that floor. An objective at or above your own service's floor makes a
burn rate of 1 roll the honest candidate back; choose a burn rate that puts the threshold well above the floor your
own profile shows, or declare `lab3: checkpoint`. The checker's advisory `stable-vs-gate` compares the stable
build's shares during the warm-ups with half of each threshold and says so before the runs.

**Which `slo.md` counts.** With `lab3: student`, the grader reads `slo.md` at the commit of your accepted Lab 3
submission - your most recent Lab 3 `submission` receipt, the last Lab 3 state you froze (Lab 3's correction window closed on
24 October, so it no longer moves) - not in your Lab 6 tree: editing it now changes what the checker reads, not what the grader reads. If
your Lab 3 threshold is above 1 s, or your objectives cannot live with your `kb-index`'s floor, declare
`lab3: checkpoint` - it is a path, not a penalty.

---

## 4. `deploy.sh`

| id | rule |
|---|---|
| R-12 | **Interface.** `./deploy.sh <candidate image reference>` (bash; the repository root is the working directory). It runs **unattended**: stdin is at end-of-file and there is no terminal, so a prompt reads nothing and a loop waiting for an answer runs into the kill. It runs inside the checker image, which provides bash 5, coreutils, `curl`, `jq`, `yq` (v4), `python3` 3.13 with PyYAML, `docker` with Compose v2, and `oha`; nothing else may be assumed. |
| R-13 | **Environment.** The runner sets `COMPOSE_FILE` (the stack plus the runner's override: use `docker compose` without `-f` and `-p`), `COMPOSE_PROJECT_NAME`, `PROMETHEUS_URL` (`http://prometheus:9090`), `CADDY_ADMIN_URL` (`http://edge:2019`), `RELEASE_RECORD_DIR` (an empty directory for this run's record) and `RELEASE_STRATEGY` (`canary`, or `flag` in Stretch 2's runs). The script runs on the stack's network, so service names resolve. Run by hand, the script chooses its own defaults for all six. |
| R-14 | **What it may change.** The candidate goes into `svcdesk-canary` (`CANARY_IMAGE=<ref> docker compose up -d --no-deps svcdesk-canary`); weights change only through Caddy's admin API (`POST $CADDY_ADMIN_URL/load`, or `PATCH` of the upstreams' policy). It never recreates `edge`, `kb-index` or `prometheus`, and never starts a `svcdesk-v2-seeded` container outside compose. It may send its own requests to `svcdesk-canary` directly (they are not the users'). |
| R-15 | **Exit status.** `0` = promoted (the candidate serves every request), `3` = rolled back (the stable build serves every request); the script exits only once the routing it reports is in place. Any other status, a kill at 180 s, or no exit is a run **without an outcome**. |

The candidate reference the runner passes looks like `itsmlab.local/lab6-candidate:3f9a1c2e7b40`: a random local
tag that names no slot. Special-casing a tag cannot work, and R-03 makes sure the stable and the canary differ in
nothing else. Why 3 and not 1 for a rollback: a script that dies under `set -e` exits 1, and had 1 meant "rolled
back", every crash in the gate would pass for a rollback.

[deploy-skeleton.sh](deploy-skeleton.sh) has R-12 and R-13 done - the arguments, the environment and its defaults
by hand, reading `deploy.config.yaml`, the admin API, a Prometheus query, the canary and the record - and no gate.

---

## 5. The run, the traffic, and what counts as a failure

| id | rule |
|---|---|
| R-16 | **The run.** (1) `docker compose down -v --remove-orphans`, then `up -d --wait` of the stack (the runner's override publishes `edge:8080`, `prometheus:9090` and `kb-index:8080` on loopback and forces `kb-index`'s login); (2) the traffic starts; (3) after a 30 s warm-up, `deploy.sh <candidate>`; (4) the traffic goes on for 15 s after the script exits (the bake); (5) the runner reads the record, your Prometheus and `kb-index`'s `/stats`; (6) `down -v --remove-orphans`, always. Tier A and Tier B run the four candidates in the order rc.1, rc.2, rc.3, rc.4, each on a fresh stack. |
| R-17 | **The traffic.** Open-loop, **40 requests per second**, `GET /kb/search?q=itsmlab` to `edge:8080`, HTTP/1.1 keep-alive over up to 64 connections. A request's latency runs from its **scheduled** instant (Lecture 3's coordinated omission); the client waits at most **1.0 s** from that instant. Each request is recorded: scheduled instant, latency, status, the `X-Svcdesk-Build` and `X-Svcdesk-Feature` headers, or the transport error. |
| R-18 | **A failure** is a request that got a 5xx, a transport error, or no complete answer within 1.0 s of its scheduled instant. A request's **build** is the version part of its `X-Svcdesk-Build`; a request with no such header is **headerless** (every timeout is headerless). |
| R-19 | **Blast radius** of a run: over the requests scheduled from the script's start to the end of the bake, `headerless failures + max(0, F_c - round(r_s x A_c))`, where A_c is the number of answers from the candidate's build, F_c those with a 5xx, and r_s the 5xx share of the stable build's answers over the warm-up and the run - in a flag run (Stretch 2) together with the candidate's answers with `X-Svcdesk-Feature: off`, whose code is 2.0.0's, since there the stable build answers little after the warm-up. The subtraction removes `kb-index`'s own failures, which reach users through any build (Lab 3); what is left is what the release caused - the candidate's own errors, its timeouts, and any outage the script made (a recreated `edge`, weights `0 0`, a stable restarted while it held traffic). **The ceiling is 150 per run** (3.75 s of the whole traffic). |
| R-20 | **The end state** is read from the requests scheduled from 2 s to 15 s after the script exited: **promoted** when at least 99 % of those answered came from the candidate's build (in a flag run: from the candidate's build with `X-Svcdesk-Feature: on`), **rolled back** when at least 99 % came from the stable build (in a flag run: with the feature `off`, from any build), otherwise **mixed** - as is a window with no answers at all (weights `0 0`, a promoted hang). The outcome of a run is its end state when it agrees with the exit status, else the run has no outcome. |
| R-21 | **Genuine answers.** Every answer from the candidate's build carries the run set's fingerprint (2.4), and `kb-index`'s search counter rose by at least 98 % of the traffic's answers with status 200 (`/stats` read before the traffic starts and after it stops). |
| R-22 | **A weighted canary.** In the run of the honest candidate, before the candidate's share of the answers first reaches 90 % in a 5 s bucket, there are at least three consecutive 5 s buckets in which its share is between 1 % and 60 %. |

**The blast radius, worked.** Three runs, each over the requests scheduled from the script's start to the end of the
bake (about 1,400 of them for a quick rollback, about 4,000 for a promotion):

| run | headerless failures | A_c | F_c | r_s | round(r_s x A_c) | blast radius |
|---|---|---|---|---|---|---|
| errors candidate, rolled back after 16 s at weight 10 | 0 | 64 | 22 | 0.0025 | round(0.16) = 0 | 0 + 22 = **22** |
| hang candidate, rolled back 20 s after its onset | 80 | 118 | 0 | 0.0025 | round(0.295) = 0 | 80 + 0 = **80** |
| honest candidate, promoted | 0 | 1,380 | 4 | 0.0025 | round(3.45) = 3 | 0 + 1 = **1** |

A hang's failures are all headerless: the held searches time out at 1 s and carry no build. A slow candidate's are
too, for the same reason (1.2 s late is past the client's 1 s). An errors candidate's are 5xx answers with its build.
The honest run's 4 are `kb-index`'s ordinary failures, less the 3 the stable build's share predicts: a gate is not
blamed for the dependency. The share is an estimate from a few thousand answers, so a run whose stable build happened
to see no 5xx gives a floor of 0, and a candidate's ordinary failures then count - a few, against a ceiling of 150.

**What the runner checks besides.** R-21 catches a candidate started any other way than R-14's (its fingerprint is
another run set's) and a search answered without calling `kb-index`. R-22 catches "100 % at once": a gate that
promotes the honest candidate without ever holding it at a small weight fails L6-CORE-3.04, whatever its blast
radius.

**Timing.** One run: about 20 s to start the stack, the 30 s warm-up, your script, the 15 s bake, a few seconds to
tear down: two to three minutes. `itsmlab verify 6` runs four: about 10 minutes, at most 16 (four kills at 180 s).

---

## 6. The change record (`CHANGE.md`)

Your script writes a record of every run it makes. The front matter:

```yaml
---
lab6_change:
  id: CHG-20261128T101500Z
  candidate: itsmlab.local/lab6-candidate:3f9a1c2e7b40     # the reference given to deploy.sh, verbatim
  stable: ghcr.io/swasik/svcdesk-v2-seeded:2.0.0
  strategy: canary                                          # canary | flag
  change_type: standard                                     # standard | normal | emergency
  risk: low                                                 # low | medium | high
  rollback_plan: "weights back to 100/0 through the admin API; the stable build keeps running throughout"
  started: 2026-11-28T10:15:00Z
  finished: 2026-11-28T10:16:12Z
  outcome: rolled-back                                      # promoted | rolled-back
  reason: "availability: 41 of 97 canary searches failed (42 %) against a 5 % threshold at weight 10"
  actions:
    - {at: 2026-11-28T10:15:01Z, action: "start svcdesk-canary with the candidate", autonomy: closed-loop}
    - {at: 2026-11-28T10:15:04Z, action: "set weights 90/10", autonomy: closed-loop}
    - {at: 2026-11-28T10:15:09Z, action: "read the canary's SLIs from Prometheus", autonomy: read-only}
    - {at: 2026-11-28T10:16:11Z, action: "set weights 100/0 (roll back)", autonomy: closed-loop}
---
```

| id | rule |
|---|---|
| R-23 | Every run writes `$RELEASE_RECORD_DIR/CHANGE.md` beginning with that front matter, with every field. `change_type`, `risk`, `strategy`, `outcome` and every `autonomy` from the lists shown; `rollback_plan` at least 20 characters and `reason` at least 10; `started` <= `finished`, both ISO 8601 UTC with `Z`. |
| R-24 | `actions` lists every action the script took, at least three, in order, each with `at` (between `started` and `finished`), `action` (at least 5 characters) and `autonomy` - the autonomy ladder of Lecture 6: `read-only`, `suggest`, `approve-then-act`, `closed-loop`. At least one is `read-only` (the gate read something). An `approve-then-act` action names in `approval` (at least 5 characters) an approval that existed before the run - nobody can approve during it (R-12). |
| R-25 | `candidate` is the reference the script was given, and `outcome` the outcome the runner observed (R-20). |
| R-26 | The four records of your own practice runs are committed under `changes/<run>/`, each directory holding `CHANGE.md`, `run.log` (the script's output) and `run.json` (the runner's observation, written by `itsmlab verify 6 --save` or `itsmlab release 6 --save`), covering the four candidate slots. More directories are allowed: per slot the check reads the most recent canary run (by its `run.json`'s `t_deploy_start`); flag runs are not counted. |
| R-27 | Everything below the front matter is read by the lecturer: why this change type (is an unattended release with an automatic gate a **standard** change - pre-authorised, low risk, well understood - and on what grounds), what the risk is and what bounds it. |

**The words.** The change types are ITIL 4's (Lecture 6, slide 8): a *standard* change is "a low-risk,
pre-authorized change that is well understood and fully documented, and which can be implemented without needing
additional authorization"; a *normal* change goes through assessment and authorisation each time (ITIL 4:
"collective expert assessment, authorization, and control"); an *emergency* change is "a change that must be
introduced as soon as possible". The autonomy ladder classes an action by who decides: *read-only* - it reads and changes nothing;
*suggest* - it proposes, and a person decides; *approve-then-act* - it acts on an approval a person gave for this
change beforehand; *closed-loop* - it decides from its own readings and acts. A record is the evidence behind a
classification: if you call the change standard, the record should show why the procedure deserves the
pre-authorisation.

[CHANGE-template.md](CHANGE-template.md) shows the whole record with the prompts of R-27.

---

## 7. `BLAST-RADIUS.md`

| id | rule |
|---|---|
| R-28 | `BLAST-RADIUS.md` at the root has the sections `## Gate`, `## Blast radius` and `## Change classification`, each at least 300 characters. Read by the lecturer (the reasoning artifact): the gate's thresholds as burn rates with the arithmetic (how many canary searches a step needs before a bad share is told from the honest floor, and what the empty-data case decides), each practice run's measured blast radius against `failures ~ c + R x w x q x D` (Lecture 6), and the change type and autonomy classes defended. |

The formula is Lecture 6's: the failures a sabotaged canary costs are the ones the gate needs to see before it
decides, plus the ones served while it reacts. **c** is the number of failures your gate needs before it fails a
step; **R** the traffic's rate (40 searches a second); **w** the canary's weight (0.10 at 10 %); **q** the share of
the canary's searches that fail for the user (for the hang, 1 after its onset); **D** the reaction delay in seconds,
from the moment the evidence existed to the moment the weight is back at 0 - up to one scrape, up to one look of the
gate, the time your query's window needs to show it, and the admin call. c is paid once whatever the weight; the
weight multiplies only what is served during D. [BLAST-RADIUS-template.md](BLAST-RADIUS-template.md) has the
sections and their prompts.

---

## 8. Worked example: the gate on the checkpoint SLO

The numbers of the example configuration in section 3, on the checkpoint SLO. They illustrate the arithmetic; they
are not the answer for your SLO or your `kb-index` profile.

**The thresholds.** The checkpoint SLO: availability 99.5 % over 28 days (budget 0.5 %), latency 99 % within
0.3 s (budget 1 %). With `max_burn_rate: 10` on both, a step fails when the canary's 5xx share exceeds
10 x 0.005 = 5 %, or its share slower than 0.3 s exceeds 10 x 0.01 = 10 %. R-09 holds: 10 >= 1, and 5 % and 10 % are
at most 20 %.

**The floor and the bad.** The honest candidate is 2.0.0 and fails as often: `kb-index`'s errors, 0.15 to 0.4 % of
searches depending on the profile (burn 0.3 to 0.8), and, for the slowest profiles, up to about 4.5 % of searches
above 0.3 s (burn 4.5). Every errors or slow candidate reaches at least 30 % (burn 60 on availability, 30 on
latency): the gap between the floor and the bad is wide, which is what makes a minutes-long canary honest at all.
The hang reaches nothing: its held searches are never observed.

**How many searches a step needs.** At weight 10 the canary gets 10 % of 40 = 4 searches a second, so a 45 s step
sees about 180 and `min_requests: 150` is met after about 38 s. Looking often catches a bad canary sooner, and every
look is another chance to mistake the floor for a failure. For an honest canary at 4.5 % slow against the 10 %
threshold (exact binomial; independent searches, each slow with the same probability):

| the gate, on the latency SLI | chance it rolls back the honest canary in the 45 s step |
|---|---|
| one look after 20 searches: share above 10 % | 5.9 % |
| one look after 150 searches: share above 10 % | 0.13 % |
| a look every 5 s (every 20 searches), 20 to 180: share above 10 % | 8.2 % |
| the same, but only with at least 5 slow searches and a share above 10 % | 4.4 % |
| the same, but only with at least 10 slow searches and a share above 10 % | 0.8 % |
| the same, but only with at least 12 slow searches (the course's reference gate) | 0.73 % over a whole promotion, both steps |

And the other side: the same looks with "at least 5 bad and a share above the threshold" catch a 30 % candidate at
the first look (20 searches, 5 s) with probability 76 %, and by the second (40 searches) with 99.7 %; with "at
least 10 bad", 80 % by 40 searches and 99.4 % by 60. On availability the floor is so far below 5 % that a minimum
of 5 bad searches makes a false rollback negligible (0.002 % at a 0.4 % floor) - but a gate that fails on **the
first 5xx** rolls the honest candidate back with probability 24 % (floor 0.15 %) to 51 % (floor 0.4 %) in the first
step alone, and 58 % to 90 % over a whole promotion (about 580 canary searches at 10 % and then 50 %).

**The blast radius**, with `failures ~ c + R x w x q x D`, R = 40, w = 0.10, c = 5, and D about 12 s (up to 5 s for
the scrape, up to 5 s for the next look, the admin call):

| candidate | arithmetic | failures |
|---|---|---|
| errors at q = 0.30 | 5 + 40 x 0.1 x 0.30 x 12 = 5 + 14.4 | about 19 |
| errors at q = 0.60 | 5 + 40 x 0.1 x 0.60 x 12 = 5 + 28.8 | about 34 |
| slow at q = 0.30 (D longer by d, about 14 s: a slow search is observed only when it completes) | 5 + 40 x 0.1 x 0.30 x 14 = 5 + 16.8 | about 22 |
| hang with k = 120: 30 s honest at weight 10, then every canary search held; seen only as the canary's searches stopping - with a 15 s window the reference's gate reacted in 11-15 s - and c is 0 (nothing fails that the gate can count) | 40 x 0.1 x 1 x 13 | about 52 (measured 45-54) |
| the same hang at a first step of 25 % | 40 x 0.25 x 1 x 13 | about 130 (measured 120-154): a coin toss against the ceiling, which is why the first step is at most 20 % |
| the same hang with a `[5m]` window | 40 x 0.1 x 1 x (minutes) | over the ceiling long before the window notices (a 60 s window measured 185-214) |
| errors at q = 0.30 with no canary, 100 % at once | 5 + 40 x 1 x 0.30 x 10 | about 125 (measured 119-125): under the ceiling, but R-22 fails the run anyway |

**What the empty-data case decides.** After its onset the hang adds nothing to the canary's counters: every
query about the canary's last few seconds returns 0 searches, an empty result or NaN (0 divided by 0). A gate that
reads "no bad searches" as "healthy" passes the hang at every look; a gate that waits for `min_requests` before it
judges anything waits until its own timeout, while 4 searches a second fail. The canary's searches arriving at the
rate its weight predicts is a signal too.

**Windows.** The SRE Workbook (chapter 16, "Canarying Releases"): "When using metrics to evaluate canary success,
make sure the intervals of your metrics are either the same as or less than your canary duration." Your Lab 3 SLIs
use `[5m]`; a 45 s step cannot be judged on a 5-minute window. And a range needs at least two samples: at a 5 s
scrape, `[5s]` holds one at most, and `increase(...[5s])` returns nothing. `rate()` and `increase()` extrapolate to the edges of their range, so
`increase(...[30s])` of a counter that rose by 37 may read 37.3. Two queries evaluated at "now" a moment apart can
fall on either side of a scrape, so a count and its 5xx or `le` bucket read in separate queries may come from
different scrapes: compute a share in one query, or evaluate every query of one look at the same `time`, a second
or two in the past (`prom_query`'s optional second argument).

---

## 9. Stretch (any two of four)

| id | rule |
|---|---|
| R-29 | **Shadow traffic (Stretch 1).** `deploy.config.yaml` declares `shadow: {tool, min_requests}`; before any user request reaches the candidate, a mirroring proxy copies live requests to `svcdesk-canary` and discards its answers. Caddy 2.11.4 has no mirroring (issue #4211), so the mirror is a third upstream of `edge` - e.g. nginx's `mirror` (the package's recipe), Envoy's `request_mirror_policies` or Traefik's mirroring service - that forwards to `svcdesk-stable` and copies to the canary; the shadow phase is Caddy weights such as `0 0 100`. Checked: in each run of a bad candidate, no user request was answered by the candidate's build and the blast radius is at most 5; in every run your Prometheus counted at least 20 `/kb/search` requests on the canary track **while the canary ran the candidate** (scrapes where `svcdesk_build_info` shows the candidate's version) before the candidate answered its first user request (or during the run, if it never did). |
| R-31 | **Feature flag (Stretch 2).** `deploy.config.yaml` declares `flag: {name: svcdesk-2-1, steps}`; the stack has `flagd` (`ghcr.io/open-feature/flagd:v0.17.0`) and `SVCDESK_V2_FLAGS_URL` on both `svcdesk` services (R-03 still holds). In the Core (canary) runs the flag is **on** for every request - the stack's initial flag file says so - so a candidate behaves as itself; a candidate whose answers in a canary run carry `X-Svcdesk-Feature: off` ran dark, and 3.03's message says so. The runner performs two more runs with `RELEASE_STRATEGY=flag`: the honest candidate and one bad one chosen by the seed (Tier A: the bad slots in order, indexed by the byte sum of the seed mod 3). In a flag run the script puts the candidate in place dark (flag off: it behaves as 2.0.0), ramps the flag with flagd's `fractional`, gates on `feature_flag_variant="on"`, and promotes (flag on for all, candidate serving all) or rolls back (flag off). Checked: both outcomes right (R-20), each blast radius <= 150, in the honest flag run at least three consecutive 5 s buckets with 1-60 % of the candidate's answers `on`, and both records valid with `strategy: flag`. |
| R-32 | **Argo Rollouts on kind (Stretch 3, the k8s track).** `k8s/rollouts/` holds `kind-config.yaml` (node image `kindest/node:v1.35.8@sha256:07b2536e30b803ed61d1677a79df6115f798ce64c80f9e22f6ed45afd09323c0`, kind v0.33.0), `rollout.yaml` (an Argo Rollouts v1.10.0 `Rollout` with a canary strategy of at least two `setWeight` steps and an analysis referencing the template, container image `ghcr.io/swasik/svcdesk-v2-seeded:*`), `analysistemplate.yaml` (an `AnalysisTemplate` with a Prometheus metric per SLI whose success or failure condition compares with the same threshold as `deploy.config.yaml`'s gate, to 1e-6, an explicit `failureLimit` (the threshold may be written as the bad share t or the good share 1 - t), and no success or failure condition that passes on an empty or NaN result - a query may use `or vector(0)` so that no errors reads as 0), and `evidence/honest.json`, `evidence/bad.json` (`kubectl get rollout,analysisrun -o json` after releasing an honest and a bad candidate: an `AnalysisRun` `Successful` and the Rollout healthy on the candidate image; an `AnalysisRun` `Failed` and the Rollout aborted - and the bad release is of the candidate that **hangs** under the practice seed (the published tags carry it; the checker's practice table names the tag), because a template that watches only error and slow shares promotes a hung canary, whose ratios never move; measured on kind, 30 September 2026). Consistency only, as Lab 3's M-31: what is checked is agreement, not that the cluster existed. |
| R-33 | **The postmortem action (Stretch 4).** `BLAST-RADIUS.md` begins with front matter `lab6_blast_radius: {postmortem_action: {bug: <id>, commit: <sha>}}` and has a section `## Postmortem action` of at least 400 characters. `bug` names exactly one Action Items row of the declared Lab 4 baseline's postmortem (`itsmlab.yaml` `baselines.lab4`: `student` = your accepted Lab 4 submission's `postmortem.md`, `checkpoint` = [checkpoint/postmortem.md](checkpoint/postmortem.md)): by its Bug id (the Bug cell as written), or by its Action Item text (exact after trimming and collapsing spaces, any case: the way to name a row whose Bug cell is `none`); either must match exactly one row, and a placeholder (`none`, `-`, `—`, `n/a`, `na`, `tbd`, `todo`, empty) is never an id. `commit` is a commit of the repository, an ancestor of the submitted one, that changes `deploy.sh`, `deploy.config.yaml` or a file under `release/`. |
| R-34 | Stretch bundles: any two of the four earn Stretch. |

R-30 is in section 2.1: it is the Core's rule too. Stretch 1 is measured in the four Core runs; Stretch 2 adds two
runs; Stretch 3 and 4 are read from files and git history. [stretch/README.md](stretch/README.md) has a recipe for
each: an nginx mirror, a flagd flag with `fractional`, a kind configuration with a minimal Rollout and
AnalysisTemplate, and what Stretch 4 reads.

---

## 10. What you add

| path | rules |
|---|---|
| `release/compose.yml` (+ your configuration inline, or build contexts under `release/`) | the stack: R-01..R-06, from the template |
| `deploy.sh`, `deploy.config.yaml` | R-07..R-15 |
| `changes/<run>/{CHANGE.md,run.log,run.json}` x 4 | R-23..R-27 |
| `BLAST-RADIUS.md` | R-28 (+ R-33); the reasoning artifact of Lab 6 |
| `k8s/rollouts/` | Stretch 3: R-32 |
| `itsmlab.yaml` | `lab: 6`, `baselines: {lab3: student|checkpoint, lab4: student|checkpoint}` |

Your own `svcdesk` of Labs 1 to 5 is not deployed in Lab 6: every track runs a course image, so that the honest
candidate is the stable build byte for byte but for its version, and "must not be rolled back" is a clean test.
What carries over from your earlier labs is your SLO, your ladder and your `kb-index` profile.

## 11. Numbers at a glance

| what | value | rule |
|---|---|---|
| the traffic | 40 searches a second, open-loop, up to 64 connections, 1.0 s patience from the scheduled instant | R-17 |
| warm-up; bake | 30 s before the script; 15 s after it | R-16 |
| the script's kill | 180 s; your `timeout` at most 170 s | R-10, R-15 |
| stack start | within 120 s | R-04 |
| scrape interval | 5 s or faster, both tracks | R-05 |
| latency threshold of the baseline | at most 1.0 s | R-08 |
| SLO match | to 1e-9 | R-09 |
| gate thresholds | `max_burn_rate` >= 1 and `max_burn_rate x (1 - objective)` <= 0.20 | R-09 |
| plan | 1 to 5 steps, weights 1..99 increasing, first <= 20; `min_duration` 5s..120s; `min_requests` >= 20; `interval` 1s..30s | R-10 |
| bad candidates | errors and slow: at least 30 % (q in [0.30, 0.60]); slow at least 1.2 s late (d in [1.2, 2.0] s); hang after at most 120 searches (k in [20, 120]) | R-30 |
| blast radius ceiling | 150 per run (Stretch 1: at most 5 for a bad candidate) | R-19, R-29 |
| end state | at least 99 % of the answers from 2 s to 15 s after the exit | R-20 |
| `kb-index` counter | at least 98 % of the answers with status 200 | R-21 |
| weighted canary | three consecutive 5 s buckets with the candidate's share in [1 %, 60 %] | R-22 |
| record | at least 3 actions, one `read-only`; `rollback_plan` 20 characters, `reason` 10 | R-23, R-24 |
| `BLAST-RADIUS.md` | three sections of 300 characters (Stretch 4: `## Postmortem action`, 400) | R-28, R-33 |
| shadow | at least 20 canary-track searches before the first user answer | R-29 |
| Stretch 3 threshold agreement | to 1e-6 | R-32 |

## 12. What the grader does with all this

It clones your submitted tag and checks R-01 to R-03, R-07 to R-10, R-26, R-28 and Stretch 3 and 4 from the files,
with your Lab 3 baseline read at your accepted Lab 3 submission's commit (and your Lab 4 baseline likewise). Then it
runs the release itself, on a sandbox with no network, exactly as R-16 says: your stack from your tag, its own
traffic, your `deploy.sh` in the checker image pinned by digest, stdin at end-of-file, killed at 180 s - four runs,
rc.1 to rc.4, each on a fresh stack; with Stretch 2 declared, two more with `RELEASE_STRATEGY=flag`. The candidates
of every graded attempt carry a seed of their own, so which slot does what is new each time; the grade may then say
which behaviour a candidate it thinks you mishandled had. It evaluates every run from its own record of the traffic,
never from your Prometheus or your record, and checks your record against what it observed. Nothing else is
withheld: the checker on your laptop runs the same evaluation on practice seeds.
