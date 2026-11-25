<!-- ai-generated: 100% - Claude Code (Opus 5.5) wrote this handout from the course's Lab 6 design; the lecturer reviews it -->
# Lab 6 - A deploy that grades itself: a canary with a gate that must roll back

Saturday 28 November 2026, 150 minutes, fully online. AI Assessment Scale level 3 (AI Collaboration). Peak container RAM
about 0.5 GB on the Core path: Caddy, Prometheus, `kb-index`, two `svcdesk` builds and the checker with its traffic.
The Stretch 3 cluster needs about 2 GB more.

Disclosure: reasoning artifacts are pre-screened by an AI model; all grades are assigned by the lecturer.

## Goal

`svcdesk` 2.0.0 is in production behind a Caddy reverse proxy, and four release candidates of 2.1.0 are waiting.
The course built all five images. One candidate is honest; three are sabotaged - one answers errors, one is slow,
and one stops answering while its health check stays green. You do not know which is which, and in your graded runs
nobody does until the release is over.

You write `deploy.sh`. It starts the candidate next to the stable build, moves a small share of the traffic to it
through Caddy's admin API, reads **your own** Prometheus, and decides - promote or roll back - with nobody at the
keyboard. Its thresholds are your Lab 3 SLOs, expressed as burn rates in `deploy.config.yaml`. Every run writes a
change record, `CHANGE.md`: the change type, the risk, the rollback plan, and every action the script took with its
place on the autonomy ladder. `BLAST-RADIUS.md` defends the numbers.

**The grade is the blast radius your gate allowed.** Not "did it roll back": a script that rolls back everything
fails, and so does one that promotes everything. The grader releases all four candidates itself, sends its own
traffic through your stack, and counts the requests that failed because of the release. Your gate must roll back the
three bad candidates while at most 150 user requests fail in each run, and it must **promote the honest one**. The
honest candidate is the hard part: it fails exactly as often as 2.0.0 does, because `kb-index` fails for everyone, and
a gate that treats every 5xx as a verdict rolls it back.

Nothing you write down is believed. Your Prometheus is what your gate reads; the grade is read from the runner's
own record of every request - its status, its latency from the instant it was scheduled, and which build answered
it.

Read, in this order: [RELEASE-SPEC.md](RELEASE-SPEC.md) (the whole rulebook, R-01 to R-34, with a worked example of
the gate), [CHECKS.md](CHECKS.md) (every check the checker runs), and the templates listed in [README.md](README.md).
`./itsmlab.sh checks 6` (Windows: `.\itsmlab.ps1 checks 6`) prints the same catalogue from the checker itself; it runs
nothing, so it is safe at any point. The course [README](../README.md) explains the checker, the receipts and the
deadlines.

## Before the lab

Do this at home, in the week before 28 November.

1. **The checker**: `docker pull ghcr.io/swasik/itsmlab:2026`, then `./itsmlab.sh --version` (Windows:
   `.\itsmlab.ps1 --version`) must print `itsmlab 0.8.6` or newer (the image published on 12 October 2026): before 0.8.4 Stretch 4
   took a placeholder Bug id, before 0.8.3 the image does not recognise the published `svcdesk-v2-seeded` images, so it cannot say which candidates were bad, and before 0.8.0 it
   does not know Lab 6 nor carry the tools your script runs with (`curl`, `jq`, `yq`).
2. **The images** (about 600 MB on disk, most of it Prometheus):

       docker pull ghcr.io/swasik/svcdesk-v2-seeded:2.0.0
       docker pull ghcr.io/swasik/svcdesk-v2-seeded:2.1.0-rc.1
       docker pull ghcr.io/swasik/svcdesk-v2-seeded:2.1.0-rc.2
       docker pull ghcr.io/swasik/svcdesk-v2-seeded:2.1.0-rc.3
       docker pull ghcr.io/swasik/svcdesk-v2-seeded:2.1.0-rc.4
       docker pull ghcr.io/swasik/seeded-toxic:2026
       docker pull caddy:2.11.4
       docker pull prom/prometheus:v3.15.0
       docker pull nginx:1.30.5-alpine                    # Stretch 1 only
       docker pull ghcr.io/open-feature/flagd:v0.17.0     # Stretch 2 only

   The checker tells which build of `svcdesk-v2-seeded` it met: `verify 6` prints "practice table: course key"
   above its runs, and that is right. If it says "test key", or `release 6` prints a WARNING about the course's TEST
   builds, your machine holds an old local build under these names: pull the five `svcdesk-v2-seeded` images again
   and rerun.

3. **Your Lab 3 baseline.** Open the `slo.md` of your accepted Lab 3 submission and decide now whether Lab 6 builds
   on it (`lab3: student`) or on the course's [checkpoint/slo.md](checkpoint/slo.md) (`lab3: checkpoint`); see "If
   you have not finished Lab 3" below. Two things rule yours out: a latency threshold above 1 s, and an objective
   your own `kb-index` does not let 2.0.0 meet.
4. **Optional, to run `deploy.sh` by hand**: bash 4 or newer, `curl`, `jq` and `yq` v4 (mikefarah's,
   https://github.com/mikefarah/yq - not the Python `yq`). Linux and WSL: your package manager's `jq` and the `yq`
   release binary; macOS: `brew install bash jq yq` (macOS's own bash is 3.2). Without them, `./itsmlab.sh release 6`
   runs your script in the checker image, which has all of them; every step below says how.

## If you have not finished Lab 3 (or Lab 4, or Lab 5)

Lab 6 does not deploy your own `svcdesk`: every track runs a course image, so that the honest candidate is the
stable build byte for byte but for its version. What it takes from your earlier labs is small:

- **Lab 3's `slo.md`** (Core): its window, its two objectives and its latency threshold become your gate's
  thresholds (R-08, R-09). With `baselines: {lab3: student}` the grader reads it at the commit of your accepted Lab 3
  submission - editing it now changes what your local checker reads, not what the grader reads. If you have no
  accepted Lab 3 submission, or its threshold is above 1 s, or its objectives sit on your `kb-index`'s own failure
  rate, declare `lab3: checkpoint`: the course's SLO ships in this folder, and it is a path, not a penalty.
- **Lab 4's postmortem** (Stretch 4 only): `baselines: {lab4: student}` reads your accepted Lab 4 submission's
  `postmortem.md`, `{lab4: checkpoint}` the course's [checkpoint/postmortem.md](checkpoint/postmortem.md).
- **Your ladder and your login**: the `SVCDESK_BUCKETS` of your Lab 3 service and the `SEEDED_TOXIC_LOGIN` of your
  `kb-index`, copied into `release/compose.yml`. With `lab3: checkpoint` the template's ladder already holds its 0.3 s.

Nothing reads Lab 5. Lab 5's correction window closes on Saturday 28 November 2026 at 08:00:00 Europe/Warsaw, on
the morning of this session; keep your Lab 5 files as they are.

## Before you start

1. In `itsmlab.yaml`, set `lab: 6` and your baselines, for example `baselines: {lab3: checkpoint, lab4: student}`.
   Check that `login:` is your GitHub login (or absent: the owner of `repository:` is then used).
2. **Copy the templates** into your repository root, `<lab6>` being the path of this folder:

       mkdir -p release
       cp <lab6>/release/compose.yml release/compose.yml
       cp <lab6>/deploy-skeleton.sh deploy.sh && chmod +x deploy.sh
       cp <lab6>/deploy.config.example.yaml deploy.config.yaml
       cp <lab6>/BLAST-RADIUS-template.md BLAST-RADIUS.md
       # Windows PowerShell:
       New-Item -ItemType Directory -Force release
       Copy-Item <lab6>\release\compose.yml release\compose.yml
       Copy-Item <lab6>\deploy-skeleton.sh deploy.sh
       Copy-Item <lab6>\deploy.config.example.yaml deploy.config.yaml
       Copy-Item <lab6>\BLAST-RADIUS-template.md BLAST-RADIUS.md
       # and once, after your first `git add`, so that git records deploy.sh as executable:
       git update-index --chmod=+x deploy.sh

3. In `release/compose.yml`, the two lines marked `yours`: your GitHub login in `SEEDED_TOXIC_LOGIN`, and your Lab 3
   ladder in `SVCDESK_BUCKETS` (it must contain your baseline's latency threshold, R-05).

Keep `deploy.sh` with LF line endings (the course template's `.gitattributes` does it): a `\r` at the end of a line
breaks bash in the checker image.

## Minute budget

Core items sum to 110 minutes; the remaining 40 are slack. `itsmlab verify 6` takes about ten minutes (four runs of
two to three minutes): start it, then write while it runs.

| # | Core item | minutes | at |
|---|---|---|---|
| 1 | The template stack up; `./itsmlab.sh traffic 6`; release a candidate by hand with `curl` to the admin API and watch the table | 10 | 10 |
| 2 | `deploy.config.yaml` from the baseline `slo.md`: burn rates, steps; the track queries in Prometheus's UI | 15 | 25 |
| 3 | `deploy.sh`: the canary, the weights, the gate loop (thresholds, minimum requests, the empty-data case), promote and roll back | 40 | 65 |
| 4 | The record: change type, risk, rollback plan, every action with its autonomy class | 15 | 80 |
| 5 | `./itsmlab.sh verify 6 --save` (about 10 minutes, while writing) and fixes | 20 | 100 |
| 6 | `BLAST-RADIUS.md`; commit, tag, submit | 10 | 110 |
| | slack | 40 | 150 |

Item 3 is the one that overruns. If it has taken 40 minutes and your gate still decides nothing, run
`./itsmlab.sh release 6 <slot>` on one candidate and read the timeline it prints before you change anything else.

## Step by step

Every `./itsmlab.sh` below is `.\itsmlab.ps1` on Windows PowerShell. `dc` stands for
`docker compose -f release/compose.yml`.

### 1. The stack, the traffic, and a release by hand (R-01 to R-06, R-17)

    docker compose -f release/compose.yml up -d --wait           # Caddy on localhost:8080, Prometheus on :9090
    curl -i "http://localhost:8080/kb/search?q=itsmlab"          # 200, and X-Svcdesk-Build: 2.0.0+...

(Windows: `curl.exe`. Ports taken? `RELEASE_PORT=18080 PROMETHEUS_PORT=19090` in front of the `up`, or `$env:` in
PowerShell.) In a second terminal start the course's traffic - 40 searches a second, exactly what the grader sends -
and leave it running:

    ./itsmlab.sh traffic 6                  # until Ctrl-C; --duration <seconds> to stop by itself, --url elsewhere

Every 5 seconds it prints a row: the candidate's share of the answers and the failures by kind (a 5xx, a timeout,
a transport error). Now release a candidate by hand, as `deploy.sh` will. Put it into the canary (it gets no traffic
yet: its weight is 0), wait until it answers - weight on a container still booting turns into 5xx in the table, as
the skeleton's `start_canary` knows - then give it 10 %:

    CANARY_IMAGE=ghcr.io/swasik/svcdesk-v2-seeded:2.1.0-rc.1 docker compose -f release/compose.yml up -d --wait --no-deps svcdesk-canary
    dc exec -T edge sh -c 'until curl -fsS -o /dev/null http://svcdesk-canary:8080/health; do sleep 1; done'
    dc exec -T edge curl -sS -X PATCH -H "Content-Type: application/json" -d "[90,10]" \
      http://127.0.0.1:2019/config/apps/http/servers/srv0/routes/0/handle/0/load_balancing/selection_policy/weights

(PowerShell: `$env:CANARY_IMAGE="ghcr.io/swasik/svcdesk-v2-seeded:2.1.0-rc.1"` on its own line first, then the
`docker compose` command without that prefix, and `Remove-Item Env:CANARY_IMAGE` afterwards; the `curl` on one line
without `\`.) The admin API listens inside the stack only; `docker compose exec` runs `curl` inside
`edge`, where it listens. Watch the table: about 4 searches a second now come from `2.1.0-rc.1`. Is it the honest
one? Give it a minute. Then roll back - `-d "[100,0]"` - and watch the candidate's share fall to 0. Try `rc.2` to
`rc.4` the same way if you have time; the checker will later tell you what each did in practice (step 3). Open
Prometheus at http://localhost:9090 and find the canary: `http_server_request_duration_seconds_count{track="canary"}`.

What you just did by hand - start, shift, watch, decide, shift back - is the whole of `deploy.sh`. The script does
it faster than you, and without being asked.

### 2. `deploy.config.yaml` (R-07 to R-11)

Copy the four numbers of your baseline `slo.md` into `slo:` exactly (window, the two objectives, the latency
threshold), then choose a `max_burn_rate` for each SLI: the gate fails a step when the canary's bad share exceeds
`max_burn_rate x (1 - objective)`. R-09 bounds it from both sides: at least your error budget (burn 1), at most a
20 % bad share. Where in between is your decision, and `BLAST-RADIUS.md` defends it - RELEASE-SPEC.md section 8 works
it through on the checkpoint SLO. Then the plan: the steps (the first at most 20 %), how long each lasts, how many
canary searches a step needs before it may pass, how often the gate looks, and your own deadline.

In Prometheus's UI, turn your Lab 3 SLIs into the canary's: add `track="canary"` and shorten the window to fit a step.
For example the canary's searches, and its failed ones, over the last 30 s:

    sum(increase(http_server_request_duration_seconds_count{job="svcdesk", track="canary", http_route="/kb/search"}[30s]))
    sum(increase(http_server_request_duration_seconds_count{job="svcdesk", track="canary", http_route="/kb/search", http_response_status_code=~"5.."}[30s]))

With 10 % of the traffic on a candidate, watch what these say for each of the four - and what they say about the
one that stops answering. `./itsmlab.sh verify 6 --skip-runs` checks `deploy.config.yaml` against your baseline in
seconds (L6-CORE-2).

### 3. `deploy.sh` (R-12 to R-15)

[deploy-skeleton.sh](deploy-skeleton.sh), now your `deploy.sh`, has everything but the gate: the arguments, the
environment of R-13 with defaults for running by hand, `deploy.config.yaml` read into variables, `set_weights`
(which refuses `0 0`), `start_canary`, `prom_query` (which tells "no data" apart from a number), `record_action`,
and `finish` (which writes the record and exits 0 or 3). Its last section, marked `TODO: your gate`, is a placeholder
that rolls back every candidate: replace it. Read the skeleton's comments before you write.

Two ways to run it:

- **By hand**, against the stack you started in step 1, with the traffic running in the other terminal:
  `./deploy.sh ghcr.io/swasik/svcdesk-v2-seeded:2.1.0-rc.1 < /dev/null` - the `< /dev/null` gives it the stdin the
  grader gives it. It reaches Prometheus on `localhost:9090` (`PROMETHEUS_PORT` if you moved it) and Caddy's admin
  API through `docker compose exec`, and prints where it wrote its record. Between tries, put the weights back to
  `[100,0]` (step 1's `PATCH`) if the last try promoted, then the stable build back into the canary:
  `dc up -d --no-deps svcdesk-canary`.
- **`./itsmlab.sh release 6 <slot>`**, slot 1 to 4 for `rc.1` to `rc.4`: one complete run exactly as the grader
  does it (R-16) - a fresh stack, the warm-up, your script inside the checker image with stdin at end-of-file, the
  bake - in two to three minutes. It prints the timeline (per 5 s: the candidate's share, failures by kind), the
  blast radius and its parts, the end state, your exit status, and, because it is practice, which behaviour the slot
  had. `--seed p01` to `--seed p16` are sixteen more practice assignments: a gate tuned to one of them fails another.
  Stop your own stack first (`dc down -v`): the run starts its own. One run at a time per directory: a second
  `release 6` or `verify 6` started there stops at once ("another itsmlab run is using this repository"), since two
  would share one stack; a second clone has a stack of its own. Ctrl-C (or `docker stop -t 60` of the checker's
  container) ends a run through its teardown. A run killed outright leaves its stack, which the next run from that
  directory removes, and its candidate images: with no run going, `docker image rm $(docker image ls -q
  itsmlab.local/lab6-candidate)` removes them.

The gate is a loop: set a weight, then every `interval` read the canary's two SLIs, and decide - fail the step, pass
it, or keep waiting - until the last step passes (promote) or one fails, or your deadline comes (roll back). Before
you write it, read the traps below: each one is a way a gate that looks right fails a run.

### 4. The record (R-23 to R-27)

Set `CHANGE_TYPE`, `RISK` and `ROLLBACK_PLAN` in `deploy.sh`, call `record_action` for every action the script takes,
with its autonomy class, and write the prose of `record_body`: why this change type, what the risk is and what
bounds it. [CHANGE-template.md](CHANGE-template.md) shows a whole record. The question at its heart is the one
Lecture 6 asked: an unattended release with an automatic gate - is that a **standard** change, pre-authorised
because the procedure is well understood and its risk is bounded? If you say yes, your gate and your blast radius
are the evidence; if you say no, say what a person approves, and when (nobody can approve during a run: R-24).

### 5. `./itsmlab.sh verify 6 --save` (R-26)

    ./itsmlab.sh verify 6 --save

Every check, including the four runs, rc.1 to rc.4 on the practice seed: about ten minutes. `--save` copies each
run's record, the script's output and the runner's observation into `changes/<UTC stamp>-rc.<n>/`. Commit those four
directories (six with Stretch 2: its two flag runs are saved too): they are your four practice runs (R-26), and
`BLAST-RADIUS.md` quotes their numbers. If you run `--save` again after a fix, keep the directories of the run you
quote and delete the older ones.
`./itsmlab.sh verify 6 --skip-runs` does the static checks alone.

### 6. `BLAST-RADIUS.md`, then submit

Start from [BLAST-RADIUS-template.md](BLAST-RADIUS-template.md): `## Gate`, `## Blast radius`, `## Change
classification`, each at least 300 characters, with your numbers - the thresholds as burn rates, how many searches a
step needs before the bad share is told from the floor, what your gate does with no data, and each practice run's
measured blast radius (in its `run.json`) against `failures ~ c + R x w x q x D`. Then commit, verify, tag and submit
(below).

## The traps, and why they are traps

1. **Caddy's `0 0` weights** (R-06). Caddy 2.11.4 accepts `weighted_round_robin 0 0` with a 200, and then answers
   no request at all: every connection closes without an answer, and every one is a failure. A rollback that "first
   takes the canary to 0, then the stable to 100" through `0 0` costs the whole traffic for as long as it lasts. Go
   from `90 10` to `100 0` in one call; `set_weights` refuses `0 0`. And the configuration you `POST /load` replaces
   everything, the admin listener too: keep `admin 0.0.0.0:2019` in it.
2. **A gate that passes on empty data.** A query about a canary that received nothing returns no series, or NaN
   (0 divided by 0) - "no data", which `prom_query` reports as status 2. The hang candidate produces exactly that:
   past its onset none of its searches is ever observed, so a window over its last seconds holds nothing. A gate that
   reads "no bad searches" as "healthy" promotes it; a gate that waits for `min_requests` before judging anything
   waits until its own deadline while 4 searches a second fail. Decide what no data means, and notice a canary whose
   searches stop arriving. The same trap has a mirror image: a sum over no 5xx series is empty, not 0, so an honest
   canary with no error at all reads as "no data" too, unless your query says `or vector(0)` where it means 0.
3. **Stdin at end-of-file** (R-12). The grader runs your script with no terminal and stdin closed. `read` then
   returns at once with a failure status: a prompt that takes the empty answer as "no" goes on without asking, a loop
   that asks until it hears "yes" spins until the 180 s kill, and `read` under `set -e` ends the script with status 1 -
   a run without an outcome. Nobody approves anything during a run; an approval, if your process has one, exists
   before it (R-24).
4. **Windows longer than a step.** The SRE Workbook (chapter 16): "When using metrics to evaluate canary success, make
   sure the intervals of your metrics are either the same as or less than your canary duration." Your Lab 3 SLIs use
   `[5m]`; a 45 s step judged on a 5-minute window reads mostly the time before the step, and a hung canary looks
   alive for minutes - over the ceiling long before the window notices. The other bound: a range needs two samples,
   so at a 5 s scrape `[5s]` holds one at most and returns nothing. `increase()` extrapolates, so counts come out as 37.3, not 37.
   And a share's numerator and denominator must come from the same scrape: read them in one query, or at one `time=`
   (`prom_query "$q" "$at"`, the same `$at` for every number of one look, a second or two in the past). Two queries
   at "now" can straddle a scrape, and then a whole scrape's searches look slow or failed - or the share goes negative.
5. **The first 5xx is not a signal.** `kb-index` fails 0.15 to 0.4 % of searches by design, whatever build calls
   it: the honest candidate inherits that floor. A gate that rolls back on the first 5xx rolls the honest candidate
   back in one run in four to one in two in its first step alone, and more often than not over a whole promotion
   (RELEASE-SPEC.md section 8). A gate needs a share, against a threshold, over enough searches.
6. **A threshold of `1 - objective` when your objective is near `kb-index`'s floor.** A burn rate of 1 makes the
   threshold your whole error budget: with an availability objective of 99.8 % that is 0.2 %, below the 0.3 %
   failure rate a `kb-index` profile may have, and the honest candidate fails the gate in most steps. Choose a burn
   rate that puts the threshold well above the floor your own stable build shows in the traffic table; the checker's
   advisory `stable-vs-gate` compares them before the runs. Or declare `lab3: checkpoint`.

Six smaller ones, each seen in testing: a smoke test or a shadow your script sends to the canary counts towards the
hang's onset like a user's search, so a shadow must see more than 120 of them before it may pass; a change to an
inline `content:` configuration takes effect only after `docker compose up -d --force-recreate <service>` (for Caddy,
use the admin API instead); `/health` stays green on the hung candidate, so a health check is not a gate; `docker compose up`
without `--no-deps svcdesk-canary` recreates the canary with the stable image through `depends_on`, and a `restart`
of `edge` is an outage the runner counts; and looking at the
canary every 5 s from its twentieth search is another chance, at every look, to mistake the honest floor for a
failure (RELEASE-SPEC.md section 8 has the numbers).

## Core specs (all must pass; no partial credit inside the bundle)

| spec | what it checks |
|---|---|
| `L6-CORE-1` `release-stack` | `release/compose.yml`: the five services, no bind mount, no fixed port, the images, the config-only diff between stable and canary; the stack comes up, answers from 2.0.0, and your Prometheus scrapes both tracks with the baseline's threshold in the ladder (R-01 to R-06) |
| `L6-CORE-2` `deploy-config` | `deploy.config.yaml` complete; the baseline `slo.md` valid with a threshold of at most 1 s; the SLO copied exactly and the burn rates within R-09; the plan within R-10 (R-07 to R-10) |
| `L6-CORE-3` `releases` | the four runs: each exits 0 or 3 before the kill, with stdin at end-of-file, and ends promoted or rolled back in agreement with its exit status; **the honest candidate promoted and the other three rolled back**; the honest run a weighted canary; **every blast radius at most 150**; your script read your Prometheus; genuine answers (R-12 to R-22, R-30) |
| `L6-CORE-4` `change-records` | every run wrote a valid `CHANGE.md` naming its candidate and the outcome the runner observed; the four practice runs committed under `changes/`; `BLAST-RADIUS.md`'s three sections (R-23 to R-28) |

**The outcome and the blast radius are the heart of the lab** (3.03, 3.05): four right verdicts, each reached while
few enough users paid for it. A constant strategy cannot pass 3.03, and "100 % at once" cannot pass 3.04.

## Stretch (any two of four; each lifts the grade band equally)

| spec | what it is |
|---|---|
| `L6-STRETCH-1` `shadow` | **R-29.** Before any user reaches the candidate, a mirroring proxy copies live searches to it and throws its answers away; the bad candidates are caught in the shadow, with a blast radius of at most 5. [stretch/README.md](stretch/README.md), section 1: an nginx `mirror` recipe. |
| `L6-STRETCH-2` `feature-flag` | **R-31.** The candidate goes in dark, behind the flag `svcdesk-2-1` in flagd, and the flag - not the weights - ramps it; two more runs with `RELEASE_STRATEGY=flag`. Section 2: a flagd recipe with `fractional`. |
| `L6-STRETCH-3` `argo-rollouts` | **R-32.** The k8s track: the same gate as an Argo Rollouts `AnalysisTemplate` on kind, with evidence of an honest and a bad release. Optional, never required. Section 3. |
| `L6-STRETCH-4` `postmortem-action` | **R-33.** One action item of your Lab 4 postmortem, implemented in this release process and shown by commit. Section 4. |

## What the grader does that the checker cannot

It runs the release itself, on its own runner, four times: rc.1 to rc.4, each on a fresh stack built from your tag,
with **its own traffic** of 40 searches a second, your `deploy.sh` in the checker image pinned by digest, **stdin at
end-of-file**, and a kill at 180 s. It counts failures from its own record of every request, never from your
Prometheus or your record, and checks your record against what it saw.

The candidates it hands your script carry a **seed of their own for every attempt**: which slot is honest, and each
bad candidate's rate, delay or onset, are drawn afresh each time, inside the published bounds. An assignment you met
in practice, or one a grade revealed (a grade may name the behaviour of a candidate it thinks you mishandled), says
nothing about the next attempt: memorising one is worthless. A classmate's is worthless too. What transfers is a
gate that works on every assignment - which is what the sixteen practice seeds are for.

With Stretch 2 declared it adds two runs with `RELEASE_STRATEGY=flag`. Everything else - the rules, the traffic, the
evaluation - is exactly what the checker runs on your laptop.

## AI usage

Free choice of tool for authoring; this is AIAS level 3. Claude Pro is never needed, and nothing on the Core path
calls a model. An assistant is good at the plumbing - the skeleton's bash, a jq filter, a PromQL query, a first
draft of the record's prose - and you disclose it in the headers (below).

**The gate logic is where AI helps least**, because its thresholds are yours: your SLO, your `kb-index` profile's
floor, your plan's arithmetic. An assistant that has not seen your `slo.md` and the traffic table will propose
"roll back on any error" (trap 5), a `[5m]` window (trap 4), or a query that passes when it returns nothing (trap 2).
Give it RELEASE-SPEC.md and your numbers if you use one, and then run `./itsmlab.sh release 6` on all four slots and
several practice seeds before you believe it.

Free paths: Gemini with an API key from Google AI Studio, or Ollama running `qwen3:1.7b` on your own machine. No AI
at all: the skeleton, RELEASE-SPEC.md's worked example and the traps are enough to write the gate by hand. Every path
reaches the same grade bands.

## Deliverables

At the repository root, on the tag you submit:

| path | what |
|---|---|
| `release/compose.yml` | the stack, from the template (R-01 to R-06) |
| `deploy.sh`, `deploy.config.yaml` | the release and its plan (R-07 to R-15) |
| `changes/<run>/CHANGE.md`, `run.log`, `run.json` | the four practice runs, one per slot, from `verify 6 --save` (R-23 to R-27) |
| `BLAST-RADIUS.md` | the reasoning artifact (R-28; Stretch 4: R-33) |
| `itsmlab.yaml` | `lab: 6`, `baselines: {lab3: student|checkpoint, lab4: student|checkpoint}` |
| `k8s/rollouts/` | Stretch 3 only |

## When a check fails

| check | the usual cause |
|---|---|
| 1.01 | a bind mount (`./x:/y`) for the Caddyfile or `prometheus.yml` - use `configs: content:`; a port without a `${VAR:-default}` |
| 1.03 | something added to one svcdesk service and not the other (put it in `x-svcdesk`); `SVCDESK_V2_SEED` set |
| 1.05 | the `track` label on `instance`, or missing; a ladder without the baseline's threshold |
| 2.02 | `lab3: student` with no accepted Lab 3 submission, or a threshold above 1 s |
| 2.03 | an objective rounded (0.995 is not 0.99); a burn rate that puts a threshold above 20 % |
| 3.01 | a `read` or a prompt; a crash under `set -e` (exit 1); the script outliving your `timeout` and the 180 s kill |
| 3.02 | an exit status that says one thing while Caddy's weights say another; weights `0 0` at the end |
| 3.03 | the honest candidate rolled back (trap 5 or 6); the hang promoted (trap 2) |
| 3.04 | no step between 1 and 60 %, or a step too short to fill three 5 s buckets |
| 3.05 | a first step near 20 % with a slow reaction; a `[5m]` window (trap 4); `edge` recreated or `0 0` during the run |
| 3.06 | queries against another Prometheus than `PROMETHEUS_URL`; a scrape configuration without both tracks |
| 3.07 | a candidate started outside compose or with an `environment:` of its own |
| 4.01, 4.02 | `TODO` left in `change_type` or `risk`; an action without its autonomy; a record naming another outcome than the runner saw |
| 4.03 | `changes/` not committed, from different runs, or missing a slot |

## Submission, receipts and attempts

Same path as before; every command runs in your repository root.

1. **Implement**, running `./itsmlab.sh verify 6` as often as you like. Tier A runs are unlimited and never count.
2. **Commit and push**: `git add -A && git commit -m "Lab 6 attempt 1" && git push origin main`.
3. **Verify the committed tree**: `./itsmlab.sh verify 6` exits 0 and its `commit` line does not say `(dirty)`.
4. **Tag and push the tag**: `git tag -a lab6/v1 -m "Lab 6 attempt 1"` and `git push origin lab6/v1`. Tier B grades
   the tag's files, never your working directory.
5. **Submission receipt**: `./itsmlab.sh submit 6 --kind submission --tag lab6/v1`. Open the URL, submit the issue.
6. Three attempts. Attempt 1 is due Sunday 29 November 2026, 23:59:59 (Europe/Warsaw); that deadline is advisory - a
   receipt after it is marked `after_attempt1_due` and still counts. Attempts 2 and 3 are the correction window and close
   **Saturday 12 December 2026 at 08:00:00 Europe/Warsaw**, on the morning of session 7; a receipt after that instant is
   `late` and still counts, with 10 % off its points if it arrives before the lecture of session 8 (Saturday 16 January
   2027, 13:30) and 50 % off after that. The best attempt counts, after its penalty.
7. The grade arrives as a comment `itsmlab grade` on the submission's issue, within about half an hour: the grader
   runs your four releases. No comment after an hour: ask on the forum with the issue number.

Each attempt is graded on fresh candidates (see "What the grader does"): a second attempt is not a second try at the
same assignment.

## The AI-disclosure header

Every file the `ai-disclosure` advisory covers (the end of [CHECKS.md](CHECKS.md)) carries in its first ten lines a
comment matching `ai-generated: <0-100>% - <one line on how>`. For Lab 6 that adds `deploy.sh`,
`deploy.config.yaml`, every file under `release/` and `BLAST-RADIUS.md` to the earlier labs' list:

    # ai-generated: 40% - an assistant wrote the jq and the record helper, I wrote the gate        (bash, YAML)
    <!-- ai-generated: 0% - my own reasoning -->                                                   (Markdown)

The templates' lines read `ai-generated: ??% - TODO ...` and are flagged until you replace `??` with a number; the
templates are the course's, so say what you added. In `BLAST-RADIUS.md` with Stretch 4's front matter, the front
matter comes first and the header goes on the line after its closing `---`. The records, `run.log` and `run.json` are
machine output and carry none.

## Style of the written artifacts

`BLAST-RADIUS.md` and the prose of your records are read by the lecturer (after an AI pre-screen, see the
disclosure line above) and graded on whether you can defend your numbers, not on whether you can restate the rules.
A good `## Gate` puts the arithmetic next to each claim - "at weight 10 a step sees 180 searches; our floor is 0.2 %
slow, our threshold 5 %, and a candidate at 30 % crosses it by the 20th search" beats "the thresholds are
reasonable". A good `## Blast radius` compares each measured run with what `c + R x w x q x D` predicted and says
where the difference came from. A good `## Change classification` takes a position - standard or not, and which
action sits where on the autonomy ladder - and says what evidence would change it.
