<!-- ai-generated: 100% - Claude Code (Opus 5.5) wrote this handout from the course's Lab 7 design and ran its ring commands on 30 September 2026; the lecturer reviews it -->
# Lab 7 - ScyllaDB: a ring on your laptop, and a partition key the database convicts you of

Saturday 12 December 2026, 150 minutes, fully online. AI Assessment Scale level 2-3 (AI Planning to AI
Collaboration). Plan for about 3.5 GB of container RAM at peak: each node of a ring can grow towards the 1 GB that
ScyllaDB gives itself (`--memory 1G`) over a long session (the course's worst case: about 2.9 GB for three nodes; a
70-minute solution on Linux used about 1.1 GB), plus your `svcdesk`, the checker and, while it runs,
`cassandra-stress` (about 0.5 GB).
`itsmlab verify 7` brings up its own ring: stop yours first (`docker compose -f ring/compose.yml stop`).

Disclosure: reasoning artifacts are pre-screened by an AI model; all grades are assigned by the lecturer.

## Goal

You run a three-node ScyllaDB ring on your laptop and model GitHub's public event stream **query-first**: two
tables, `events_by_repo` and `events_by_actor`, each serving one published query without `ALLOW FILTERING`, and a
third, `events_by_ticket`, for your own `svcdesk`'s ticket events from Lab 2.

**The database is the judge.** The course's `scylla.yaml` lowers ScyllaDB's large-data thresholds so that, after a
flush, a partition of more than 1,000 rows is recorded in the node's `system.large_partitions`. The write succeeds;
the database writes down the crime. The obvious schema - one partition per actor - is convicted every time, because
one bot account, `github-actions[bot]`, writes about a sixth of all events. And a schema that passes on your slice
is not therefore safe: the grader loads a slice you have not seen, inside published bounds, and reads the database's
verdict itself.

Four more things. Before you design anything, you ask an assistant for the schema and let the database confirm or
refute its draft. You stop two of the three nodes and record what the database says - reads at `ONE` still served,
reads at `QUORUM` refused at once, and a `CREATE TABLE` refused after a minute because Raft has no majority. You
measure your own machine's p99 and maximum latency with `cassandra-stress` at a fixed rate. And `EVIDENCE.md`
defends every number.

Nothing you write down is believed. The grader brings up its own ring with the same configuration, applies your
schema, loads a withheld slice, runs your queries, reads the large-data tables itself, reproduces the CAP answers
with your query, and replays the AI draft.

Read, in this order: [DATA-SPEC.md](DATA-SPEC.md) (the whole rulebook, D-01 to D-24, with a worked example of the
bucket arithmetic), [CHECKS.md](CHECKS.md) (every check the checker runs), and the templates listed in
[README.md](README.md). `./itsmlab.sh checks 7` (Windows: `.\itsmlab.ps1 checks 7`) prints the same catalogue from
the checker itself; it runs nothing, so it is safe at any point. The course [README](../README.md) explains the
checker, the receipts and the deadlines.

## Before the lab

Do this at home, in the week before 12 December.

1. **The checker**: `docker pull ghcr.io/swasik/itsmlab:2026`, then `./itsmlab.sh --version` (Windows:
   `.\itsmlab.ps1 --version`) must print `itsmlab 0.8.8` or newer (the image published on 11 December 2026, which runs ScyllaDB 2026.4.1): before 0.8.4 `guardrails 7` does
   not read materialized views (Stretch 3), and before 0.8.0 the image does not know Lab 7 nor carry the ScyllaDB driver.
2. **The images** (about 1.5 GB on disk):

       docker pull scylladb/scylla:2026.4.1@sha256:2357101250d9192826ed0dd0b97808e20264bd85074481dd5f8e617ee2a1638a
       docker pull scylladb/cassandra-stress:3.21.1
       docker pull scylladb/vector-store:1.11.0         # Stretch 1 only

   Pull ScyllaDB by the digest, as above, not by `:2026.4` or `:latest` (trap 1). The pin moved from 2026.3.2 to
   2026.4.1 on 11 December 2026; a ring you already built on 2026.3.2 still passes L7-CORE-1.01, but change the
   image line of your `ring/compose.yml` to the one above when you can - the checker and the grader run 2026.4.1.
3. **The practice slice**, from your repository root: `./itsmlab.sh slice 7`. It downloads GH Archive's hour
   `2025-01-15-15` (about 128 MB), checks its SHA-256, trims the window 15:00-15:15 and writes
   `data/practice.jsonl.gz`, then prints both SHA-256s; they must be DATA-SPEC.md's (section 9). The course template's
   `.gitignore` already ignores `data/`: never commit it (see "Where the data comes from").
4. **Memory.** `--memory 1G` is the memory ScyllaDB gives itself on each node, not a Docker limit, and a node keeps
   what it takes: three nodes can reach about 2.9 GB in a long session (often less: about 1.1 GB after all the Core
   steps on Linux). Stop your own ring before `itsmlab verify 7`, which runs its own. On Docker Desktop (macOS,
   Windows), give its virtual machine at least 5 GB (Settings, Resources).
5. **Your `svcdesk`**: `GET /dora/ticket-events` answers Lab 2's contract
   ([lab2/METRIC-SPEC.md](../lab2/METRIC-SPEC.md) section 7); `CORE-3` reads it. See the next section if it does not.

## If you have not finished Lab 2 (or a later lab)

Lab 7 reads one thing from your earlier labs: Lab 2's `GET /dora/ticket-events`, from your own running `svcdesk`.
The checker builds your service from your Lab 7 tag, creates tickets, drives one through its lifecycle, and reads
the stream. If your endpoint is missing or does not answer Lab 2's contract, implement it now - the contract is
[lab2/METRIC-SPEC.md](../lab2/METRIC-SPEC.md) section 7, and it is graded here from your Lab 7 tag, not from your Lab 2 submission. Nothing in
Lab 7 reads Labs 3 to 6, and nothing reads `baselines:` in `itsmlab.yaml`.

Lab 6's correction window closes on Saturday 12 December 2026 at 08:00:00 Europe/Warsaw, on the morning of this session;
keep your Lab 6 files as they are.

## Before you start

1. In `itsmlab.yaml`, set `lab: 7`.
2. **Copy the templates** into your repository root, `<lab7>` being the path of this folder:

       mkdir -p ring scylla db
       cp <lab7>/ring/compose.yml ring/compose.yml
       cp <lab7>/scylla/scylla.yaml scylla/scylla.yaml
       cp <lab7>/db/instructor-hot-partition.cql db/instructor-hot-partition.cql
       cp <lab7>/db/model.example.yaml db/model.yaml
       cp <lab7>/EVIDENCE-template.md EVIDENCE.md
       # Windows PowerShell:
       New-Item -ItemType Directory -Force ring, scylla, db
       Copy-Item <lab7>\ring\compose.yml ring\compose.yml
       Copy-Item <lab7>\scylla\scylla.yaml scylla\scylla.yaml
       Copy-Item <lab7>\db\instructor-hot-partition.cql db\instructor-hot-partition.cql
       Copy-Item <lab7>\db\model.example.yaml db\model.yaml
       Copy-Item <lab7>\EVIDENCE-template.md EVIDENCE.md

3. **Check `scylla/scylla.yaml`**: `sha256sum scylla/scylla.yaml` (macOS: `shasum -a 256 scylla/scylla.yaml`;
   PowerShell: `Get-FileHash scylla\scylla.yaml`) must print
   `5806b13274cf2500f400e389d3280996e4797d7a83131a08925d5a6522f92766` (PowerShell prints it in capitals). A
   different value is almost always line endings: a Windows checkout or an editor that turned LF into CRLF. Copy it
   again from the package; the course template's `.gitattributes` keeps it LF in your repository from then on.

## Minute budget

Core items sum to 110 minutes; the remaining 40 are slack. `itsmlab verify 7` takes about four minutes: start it,
then write while it runs.

| # | Core item | minutes | at |
|---|---|---|---|
| 1 | The ring up, `nodetool status`, `./itsmlab.sh slice 7` | 10 | 10 |
| 2 | The prompt to an assistant, `db/ai-model-proposal.cql`, `./itsmlab.sh load 7`, `./itsmlab.sh guardrails 7`: the verdict | 15 | 25 |
| 3 | The instructor schema convicted on your ring (`## Guardrails`) | 10 | 35 |
| 4 | Your model: the queries first, keys and buckets against D-05, `db/schema.cql` and `db/model.yaml`, load, check | 25 | 60 |
| 5 | `events_by_ticket` from your `svcdesk` | 10 | 70 |
| 6 | CAP: stop two nodes, the three answers, start them, `## CAP` | 15 | 85 |
| 7 | `cassandra-stress` at a fixed rate, `## Stress` | 10 | 95 |
| 8 | `./itsmlab.sh verify 7`, `EVIDENCE.md`'s prose, submit | 15 | 110 |
| | slack | 40 | 150 |

Item 4 is the one that overruns. Write the three queries before any `CREATE TABLE`, and do the arithmetic of
DATA-SPEC.md section 8 on paper before you load anything: a partition key cannot be altered, and every change means
dropping the keyspace and loading again.

## Step by step

Every `./itsmlab.sh` below is `.\itsmlab.ps1` on Windows PowerShell. `dc` stands for
`docker compose -f ring/compose.yml`, run from your repository root; to type it as written, define it once per
terminal - bash and zsh: `dc() { docker compose -f ring/compose.yml "$@"; }`, PowerShell:
`function dc { docker compose -f ring/compose.yml @args }`.

### 1. The ring (D-01 to D-03)

    docker compose -f ring/compose.yml up -d --wait       # about 20 s on the course's machine; allow two minutes
    docker compose -f ring/compose.yml exec n1 nodetool status

`nodetool status` must list three lines beginning with `UN` (Up, Normal) - `172.28.70.11`, `.12` and `.13`.
`up --wait` returns when every node answers CQL; if a line still shows `UJ` (joining), ask again a few seconds
later. The note at the end of the output ("effective ownership information is meaningless") is harmless. If
172.28.70.0/24 is taken on your machine (a VPN often is), `export RING_NET=172.28.71` (PowerShell:
`$env:RING_NET="172.28.71"`) before `up` moves the whole ring; the template's comments say more.

Three commands you will use all afternoon:

    dc exec n1 cqlsh                                          # a CQL shell on n1 (exit with `exit`)
    dc exec -T n1 cqlsh < db/schema.cql                       # apply a CQL file
    dc exec n1 cqlsh -e "DESCRIBE KEYSPACES"                  # one statement, then back to your shell

(PowerShell has no `<`: `Get-Content db\schema.cql | docker compose -f ring/compose.yml exec -T n1 cqlsh`.) A
`CREATE KEYSPACE` with replication factor 3 is answered with a warning, "Keyspace '...' is not RF-rack-valid": the
ring has one rack, the keyspace is created, and nothing needs fixing.

If you have not run it at home, `./itsmlab.sh slice 7` now.

### 2. The AI draft, and the database's verdict on it (D-15, D-16)

Before you design anything:

1. Open [ai/PROMPT.md](ai/PROMPT.md) and give the prompt to an assistant as it stands, in a new conversation, as its
   first message.
2. Its first answer is the draft. Save its CQL as `db/ai-model-proposal.cql`, **verbatim**: the statements and their
   comments exactly as it wrote them (if it put them in a Markdown code block, what is inside the block), no header
   of yours, nothing corrected. Prose it wrote around the CQL goes into `## AI draft`. Write down the tool, its model
   and its version for `tool:` - a claim about ScyllaDB can be true of one version and false of the next.
3. Apply it, load it, flush every node and read the large-data tables:

       dc exec -T n1 cqlsh < db/ai-model-proposal.cql
       ./itsmlab.sh load 7 --keyspace-from db/ai-model-proposal.cql
       ./itsmlab.sh guardrails 7 --keyspace <the draft's keyspace>

   `load 7` fills every table of the draft's keyspace from the practice slice, as the replay does (with its four
   aliases), and names any table it cannot load, with the reason. `guardrails 7` flushes the three nodes and prints,
   per node, what `system.large_partitions`, `large_rows` and `large_cells` hold for the keyspace's tables and
   views. The file you give `load 7` must be inside your repository: the checker's container sees nothing else.
4. The verdict is the database's (DATA-SPEC.md section 5): **refuted** if the ring refused a statement (for example
   "SimpleStrategy doesn't support tablet replication"), if a table could not be loaded, or if a draft table (or a
   view built on one) appears in any node's large-data tables; otherwise **confirmed**. Record it in the front matter, with the SHA-256s and one
   line of `reason`, and the evidence in `## AI draft`.
5. Drop the draft's keyspace before your own work, or your own `CREATE TABLE IF NOT EXISTS` later keeps the
   draft's table without a word: `dc exec n1 cqlsh -e "DROP KEYSPACE IF EXISTS gh;"` (the draft's keyspace name;
   `IF EXISTS` because the ring may have refused to create it).

Both verdicts score the same. `verify 7` replays the draft on a fresh ring of its own and checks that your verdict
is the database's (4.02).

### 3. The instructor schema, convicted on your ring (D-14, D-17)

[db/instructor-hot-partition.cql](db/instructor-hot-partition.cql) is the course's hot-partition schema: keyspace
`instructor`, one partition per repository and one per actor. Load the practice slice into it, and look at the
large-data tables before and after the flush yourself - this is the whole mechanism of the lab:

    dc exec -T n1 cqlsh < db/instructor-hot-partition.cql
    ./itsmlab.sh load 7 --keyspace-from db/instructor-hot-partition.cql
    dc exec n1 cqlsh -e "SELECT keyspace_name, table_name, partition_key, rows, partition_size FROM system.large_partitions WHERE keyspace_name = 'instructor' AND table_name = 'events_by_actor';"
    dc exec n1 nodetool flush instructor
    dc exec n2 nodetool flush instructor
    dc exec n3 nodetool flush instructor
    dc exec n1 cqlsh -e "SELECT keyspace_name, table_name, partition_key, rows, partition_size FROM system.large_partitions WHERE keyspace_name = 'instructor' AND table_name = 'events_by_actor';"

The first `SELECT` answers `(0 rows)`: the data is still in memory, and the records are written with an SSTable.
The second lists `github-actions[bot]` with its row count, on `n1` - and the same `SELECT` on `n2` and `n3` lists it
there too, because every node holds a replica and every node judges its own SSTables. Paste the second command and
its output, as they came, into `## Guardrails` (D-17): the row count must be 10,792, the actor's events in the
slice. The `partition_size` differs slightly from ring to ring (712,900 bytes on one, 713,133 on another), so the
checker's bytes need not match yours; the row count does. `./itsmlab.sh guardrails 7 --keyspace instructor` prints the same for all three nodes and all three tables.

Why `events_by_repo` is not in the output: the practice slice's largest repository has 521 events. D-05 allows a
graded slice 1,500.

### 4. Your model (D-07 to D-13)

Query-first means the order of the work:

1. **The queries.** The three questions are fixed (DATA-SPEC.md section 3): the events of one repository in a window
   of at most 15 minutes, the same for one actor, and every event of one ticket. Write each as a `SELECT` with the
   markers of D-09 before you write a table.
2. **The keys.** For each query, the partition key the query's `WHERE` names in full, and the clustering columns
   that let it restrict `created_at` to a range - no `ALLOW FILTERING`. Put `event_id` (for tickets, `at` and
   `phase`) in the primary key, or two events of the same second overwrite each other (D-11).
3. **The arithmetic** against D-05, not against the practice slice: 12,000 events of one actor and 1,500 of one
   repository, against 1,000 rows. DATA-SPEC.md section 8 works it through; your `## Model` gives yours.
4. **`db/schema.cql` and `db/model.yaml`**, the keyspace of D-03, the columns of D-06, the buckets of D-08.

Then:

    dc exec -T n1 cqlsh < db/schema.cql
    ./itsmlab.sh load 7                  # the practice slice into events_by_repo and events_by_actor of db/model.yaml
    ./itsmlab.sh guardrails 7            # every node flushed; nothing for your tables is the goal
    ./itsmlab.sh verify 7 --skip-ring    # the static checks only (model.yaml, the queries, EVIDENCE.md): seconds;
                                         # it ends `static checks PASS` (exit 0) or `static checks FAIL` (exit 1)

Try a query by hand before the checker does. `cqlsh` cannot bind markers, so put values in their place - with 32
buckets, for example:

    B=$(seq 0 31 | paste -sd, -)                              # 0,1,...,31; PowerShell: $B = (0..31) -join ','
    dc exec n1 cqlsh -e "SELECT event_id FROM gh.events_by_actor WHERE actor = 'github-actions[bot]' AND day = '2025-01-15' AND bucket IN ($B) AND created_at >= '2025-01-15 15:00:00+0000' AND created_at < '2025-01-15 15:00:02+0000';"

(21 rows on the practice slice, for that two-second window.) To change a key, drop the keyspace
(`dc exec n1 cqlsh -e "DROP KEYSPACE gh;"`), apply the schema again and load again: loading into a changed table
over old SSTables judges the partitions in pieces (DATA-SPEC.md section 4.3, fact 5).

### 5. `events_by_ticket` from your `svcdesk` (D-06, D-10, D-11)

`ticket_events` is `SELECT at, phase FROM <keyspace>.events_by_ticket WHERE ticket_id = :ticket_id`: every event of
one ticket, from Lab 2's stream. The columns are D-06's ticket columns; the key must keep a ticket's events apart
(D-11). A ticket has at most four events, so the arithmetic is short - say why in `## Model`.

Start your service as in Labs 1 to 6 (`docker compose up -d --build`, your root compose file), create a ticket and
take it through acknowledged and resolved with your own API, and read the stream:

    curl -s http://localhost:8080/dora/ticket-events         # Windows: curl.exe

Load the stream into your ring's `events_by_ticket` with the same loader the checker uses, and run your query with a
real `ticket_id`:

    ./itsmlab.sh load 7 --tickets http://localhost:8080     # your svcdesk's port on this machine

(The checker runs in a container, where `localhost` is itself: it finds the container that publishes that port and
reaches it over that container's network.) The real test is `verify 7`: it builds and starts your `svcdesk`, creates tickets and drives one to
`resolved`, reads `GET /dora/ticket-events`, loads the stream into `events_by_ticket`, runs `ticket_events` for each
ticket, flushes and reads (3.01 to 3.03).

### 6. CAP: two nodes stopped (D-18)

Prepare first, with all three nodes up: your `actor_events` query with values in place of the markers (step 4), and
a window of a few seconds, so that the answer fits on a screen. Use `github-actions[bot]` as the actor - a bot, not a
person (see "Where the data comes from"). Then, in this order, and copy every command and its output as it came into
`## CAP`:

    B=$(seq 0 31 | paste -sd, -)       # 0 to your B-1; PowerShell: $B = (0..31) -join ','
    Q="SELECT event_id FROM gh.events_by_actor WHERE actor = 'github-actions[bot]' AND day = '2025-01-15' AND bucket IN ($B) AND created_at >= '2025-01-15 15:00:00+0000' AND created_at < '2025-01-15 15:00:02+0000';"
    dc stop n2 n3
    dc exec n1 nodetool status                                    # UN for n1, DN for n2 and n3
    dc exec n1 cqlsh -e "CONSISTENCY ONE; $Q"                     # rows
    dc exec n1 cqlsh -e "CONSISTENCY QUORUM; $Q"                  # refused at once
    dc exec n1 cqlsh --request-timeout=90 -e "CREATE TABLE gh.cap_probe (pk int PRIMARY KEY);"     # about 60 s - ONCE
    dc start n2 n3
    dc exec n1 nodetool status                                    # three UN within seconds

(PowerShell: `$Q = "SELECT ... bucket IN ($B) ..."` on one line, then `"CONSISTENCY ONE; $Q"` works the same.)
cqlsh prints its errors on stderr: if you capture the transcript into a file rather than copying it from the
terminal, add `2>&1` to each command, or the refusals are missing from the file. With `2>&1` the QUORUM refusal
may come before `Consistency level set to QUORUM.` (stderr is written at once, stdout later); the checker accepts
either order.

What the course's ring answered on 30 September 2026, in the order above:

- `nodetool status`, a few seconds after the stop: `UN 172.28.70.11`, `DN 172.28.70.12`, `DN 172.28.70.13`.
- At `ONE`: `Consistency level set to ONE.`, the event ids, `(21 rows)`.
- At `QUORUM`, within a second: `NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host:
  172.28.70.11:9042 datacenter1>: Unavailable('Error from server: code=1000 [Unavailable exception]
  message="Cannot achieve consistency level for cl QUORUM. Requires 2, alive 1" ...`
- The `CREATE TABLE`, after 60 s: `NoHostAvailable: ... <Error from server: code=0000 [Server error] message="group
  [...] raft operation [read_barrier] timed out, there is no raft quorum, total voters count 3, alive voters count
  1, dead voters [...]">`. The table was not created.
- `start n2 n3`: three `UN` five seconds later, each node on its own address.

**The `CREATE TABLE` runs once.** Without `--request-timeout`, cqlsh gives up after its default 10 s and prints
`OperationTimedOut` - the client's words, not the database's, and not accepted. And the server does not cancel the
request when the client gives up: it holds the node's schema lock and goes on waiting for its 60 s. A second
`CREATE TABLE` in the meantime - a retry, or another terminal - queues behind it (the lecture's retry took 110 s).
And a client's timeout says nothing about the outcome: in the lecture's runs, a `CREATE TABLE` that timed out in
cqlsh once the quorum was back had in fact been created. If you ran it without the timeout by mistake, wait a full
minute before the one with `--request-timeout=90`.

Why the nodes have fixed addresses (D-01): the course's first ring had none, and after `docker compose stop` of two
nodes and `start`, the two came back with each other's addresses; both refused to start ("Attempt to add ... as saved
endpoint") and the ring never healed. The template's `ipv4_address` per node is what makes step 6 repeatable.

In `## CAP`, after the transcript: why `ONE` served and `QUORUM` did not (how many replicas each needs, and how many
were alive), why the schema change waited and what it waited for (Raft's group 0 needs a majority of its voters),
and what that says about the data plane and the control plane of your ring.

### 7. `cassandra-stress` at a fixed rate (D-19)

`cassandra-stress` is no longer in the ScyllaDB image; it is its own. Run it as a sibling container on the ring's
network (`itsm-lab7_ring`, from the template's project name), with all three nodes up:

    docker run --rm --network itsm-lab7_ring scylladb/cassandra-stress:3.21.1 \
      write n=60000 cl=QUORUM -schema "replication(strategy=NetworkTopologyStrategy,replication_factor=3)" \
      -rate threads=32 fixed=2000/s -node 172.28.70.11 -mode native cql3

(PowerShell: one line, without the `\`. With `RING_NET` set, `-node` is your `n1`'s address; `docker network ls`
shows the network's name if you changed the project's.) It creates `keyspace1` with replication factor 3, warms up
with 15,000 writes, then writes 60,000 rows at 2,000 a second: 30 seconds, the least D-19 accepts (`n=` at least 30 times the rate: a
shorter run also misses the 10 % op-rate band, because of its first second). Every option above changes a
default of the tool (trap 6). At the end it prints `Results:`; copy the command and those lines into `## Stress`, and four of them
into the front matter: `Op rate` (`op_rate`), `Latency 99th percentile` (`p99_ms`), `Latency 99.9th percentile`
(`p999_ms`) and `Latency max` (`max_ms`). On the course's machine: 1,929 op/s, p99 0.7 ms, p99.9 2.9 ms, max
17.5 ms; an earlier run of the same write load on another fresh ring gave p99 0.6 ms and a max of 4.4 ms.

The op rate must be within 10 % of the fixed rate. If your machine cannot keep 2,000 writes a second, the `Op rate`
line says so: run it again at `fixed=1000/s` and say why. In `## Stress`, explain why the p99 and the maximum differ
on your machine - what the few slowest writes of 30,000 waited for - and what the fixed rate measures that the
tool's default would not.

### 8. `verify 7`, `EVIDENCE.md`, submit

    ./itsmlab.sh verify 7

About four minutes: the checker brings up its own ring (another subnet, its own project), convicts the instructor
schema on it (1.04), applies your schema, loads the practice slice, runs the probes and reads the large-data tables
(2.x), builds your `svcdesk` for the tickets (3.x), stops two of its own nodes for the CAP reproduction (4.04), and
replays your draft on a fresh keyspace state (4.02). If your machine is short of memory, stop your own ring first:
`dc stop` keeps its data, `dc start` brings it back. While it runs, write the prose of `EVIDENCE.md` (below, "Style
of the written artifacts"). Then commit, verify, tag and submit (below).

## The traps, and why they are traps

1. **The floating image tag.** `scylladb/scylla:2026.4` is not a pin: it follows every 2026.4 patch, as `:2026.3`
   did when it moved on 29 September 2026. A minor-version tag pulled last month may be another patch on your disk
   than the course measured - a `docker compose up` with the tag alone runs whatever your disk holds. The template
   names `2026.4.1@sha256:23571012...`, and the digest decides. `:latest` moves with every release.
2. **The restart that swaps addresses.** Without a fixed address per node, Docker hands out addresses in start
   order, and two nodes stopped and started again can come back with each other's. ScyllaDB remembers which host id
   lived at which address and refuses to start ("Attempt to add ... as saved endpoint"). Keep `ipv4_address` and
   seeds by address (D-01).
3. **`SimpleStrategy` is refused.** Tablets are on by default for new keyspaces in 2026.3, and "SimpleStrategy
   doesn't support tablet replication". Many examples on the web, and many assistants, still write `SimpleStrategy`;
   D-03 wants `NetworkTopologyStrategy` with replication factor 3.
4. **`system.large_*` is empty until you flush - per node.** The records are written with an SSTable, at a flush or
   a compaction; data in memory has none. The tables are local to each node and, since 2026.2, virtual: read from
   that node's own SSTables. Flush every node, query every node, and filter by keyspace and table: the tables list
   every table's records, the instructor's and the draft's included, and at low enough thresholds ScyllaDB's own
   schema tables too. Test for a row, not for a count: at most 10 records per type per SSTable.
5. **An `OperationTimedOut` is not the database's answer.** It is cqlsh giving up after its default 10 s; the Raft
   read barrier gives up only after 60 s, and only then does the server say `there is no raft quorum`. Use
   `--request-timeout=90`, run the `CREATE TABLE` once, and never retry it (step 6).
6. **`cassandra-stress`'s defaults are not your ring.** Its default keyspace has replication factor 1 and its
   default consistency level is `LOCAL_ONE`: a default run measures one replica answering, not a quorum of three.
   And only `-rate fixed=` measures each operation from the moment it **should** have started; without it (the
   default, or `throttle=`) the tool reports service time from when an operation actually started, and a stall
   delays the operations behind it without being recorded - coordinated omission, as in Lecture 3.
7. **A day bucket does nothing inside one slice.** Every event of a 15-minute window has the same UTC day: `day` in
   the partition key divides nothing, and an actor's 12,000 events are still one partition per day. It bounds growth
   over months; it does not bound a window. What bounds a window is a bucket (DATA-SPEC.md section 8).
8. **The hot key is a bot actor, not a mega-repo.** "A handful of mega-repos dominate event volume" is what one
   might expect and what the data does not show: in every window the course measured, `github-actions[bot]` wrote
   13 to 16 % of the events and the largest repository 0.3 to 1.6 %. Partition by actor is convicted on every slice.
   Partition by repository passes the practice slice (521) and is not safe on a graded one (D-05 allows 1,500).
9. **1 GB is below ScyllaDB's documented floor, and fine here.** ScyllaDB's Docker guide says "You should allocate a
   minimum of 1.5 GB of RAM per container." The ring runs at `--memory 1G` so that three nodes fit on a laptop; the
   lab's data is a few megabytes per table, and the course measured about 0.4 GB per node after loading 200,000 rows.
   Do not take `--memory 1G` to production, and do not size a real cluster from this lab's numbers.

Three smaller ones, each seen in testing: `CREATE TABLE IF NOT EXISTS` over a table the draft created keeps the
draft's table silently (drop the draft's keyspace, step 2); `docker compose down` without `-v` leaves the nodes' data
in anonymous volumes that pile up (`down -v`); and a Windows checkout or an editor can turn `scylla.yaml`'s line
endings into CRLF, which changes its SHA-256 and fails 1.02.

## Core specs (all must pass; no partial credit inside the bundle)

| spec | what it checks |
|---|---|
| `L7-CORE-1` `ring` | `ring/compose.yml`: three nodes of the pinned image with the D-01 flags and fixed addresses; `scylla/scylla.yaml` the course's, byte for byte, mounted into every node; the checker's own ring up (three `UN`) within 180 s; the instructor schema convicted on it (D-01, D-02, D-14) |
| `L7-CORE-2` `model` | `db/model.yaml` complete; `db/schema.cql` applies cleanly on a fresh ring with the keyspace of D-03 and loadable tables; the queries parse under D-09; the slice loads; `repo_events` and `actor_events` return exactly the right events for every probe; **neither table convicted** (D-03, D-06 to D-13) |
| `L7-CORE-3` `tickets` | your `svcdesk` answers Lab 2's `GET /dora/ticket-events`; the stream loads into `events_by_ticket`; `ticket_events` returns exactly each ticket's events; the table not convicted (D-06, D-10, D-11, D-13) |
| `L7-CORE-4` `evidence` | the draft and `lab7_ai_draft`; **the replay agrees with your verdict**; `## Guardrails` with the exact row count; `## CAP` with the four answers, reproduced on the checker's ring; `lab7_stress` and `## Stress`; `## Model` and `## AI draft` at length (D-15 to D-20) |

**The conviction is the heart of the lab** (2.06): the checker loads the slice into your tables, flushes every node
and reads the database's own record. Nothing you declare can stand in for it - and in Tier B the slice is one you
have not seen.

## Stretch (any two of four; each lifts the grade band equally)

| spec | what it is |
|---|---|
| `L7-STRETCH-1` `vector-search` | **D-21.** A self-hosted vector store beside the ring (`scylladb/vector-store:1.11.0`), a `vector<float, N>` column with its index, and an `ORDER BY ... ANN OF ...` query. Never graded-critical: ScyllaDB's docs call vector search "available only in ScyllaDB Cloud". |
| `L7-STRETCH-2` `alternator` | **D-22.** ScyllaDB's DynamoDB-compatible API over plain `curl`: your requests and the answers, which the checker replays on its own ring. |
| `L7-STRETCH-3` `index-is-a-view` | **D-23.** A secondary index, and `system_schema.views` before and after: the index is a materialized view. In a keyspace with `tablets = {'enabled': false}` - on a one-rack ring a tablets keyspace with RF 3 refuses indexes. |
| `L7-STRETCH-4` `shard-per-core` | **D-24.** One node at `--smp 2`, Lab 3's Prometheus scraping `:9180` of every node, and the `shard` label: two values for that node, one for the others. |

[stretch/README.md](stretch/README.md) has a recipe for each.

## What the grader does that the checker cannot

It runs the checker itself, on its own runner, against your receipted tag - with **its own ring** (course images,
the course's `scylla.yaml`, never your compose file) on the runner's own Docker daemon, and your `svcdesk` in a
sandbox with no network, so that nothing of yours can reach the ring or the slice.

And it loads **a withheld slice**: a 15-minute window of GH Archive, drawn for every attempt from a pool the grader
keeps, inside D-05's bounds - at most 70,000 events, 12,000 of one actor, 1,500 of one repository, one UTC day. Your
schema is applied, the slice is loaded, your queries answer its probes, every node is flushed and the large-data
tables are read (2.04 to 2.06), your tickets go the same way (3.x), and the CAP answers are reproduced on its ring
with your `actor_events` (4.04). A schema designed for the practice slice's numbers, not for D-05's, can pass on your
laptop and be convicted there. Which window an attempt gets is not published, and it is drawn afresh for each
attempt: a window you met in an earlier attempt's grade says nothing about the next one.

The draft is the exception: its replay stays on **the practice slice**, because the verdict names the slice it was
judged on (D-16). A draft that the practice slice confirms and a graded slice would convict is still `confirmed`.
Everything else - the rules, the loader, the evaluation - is exactly what the checker runs on your laptop.

## AI usage

This is AIAS level 2-3. **Level 2 (AI Planning)** is the draft: before you design anything, an assistant proposes
the schema from the package's prompt, and the database - not you, not the assistant - judges it. **Level 3 (AI
Collaboration)** for the rest: an assistant may help with CQL syntax, a command, a first draft of your prose, which
you check against the ring and DATA-SPEC.md, correct, and disclose in the headers (below). Claude Pro is never needed,
and nothing on the Core path calls a model.

**The verdict either way scores the same.** A draft the database confirms and a draft it refutes earn the same;
what is checked is that your verdict is the database's (4.02). An assistant that avoids the trap is not penalised,
and one that falls into it has given you your `## AI draft`.

**Where AI helps least** is the arithmetic of `## Model`: D-05's bounds against 1,000 rows, the spread of a bucket,
what a day bucket does not do. An assistant that has not been given D-05 designs for the data it imagines. And
ScyllaDB changes fast - tablets, the virtual large-data tables, Raft for schema: an assistant trained before them
will state older behaviour with confidence. The ring is the arbiter; test every claim on it.

Free paths: Gemini with an API key from Google AI Studio, or Ollama running `qwen3:1.7b` on your own machine. No AI
at all: copy `db/instructor-hot-partition.cql` to `db/ai-model-proposal.cql` as your draft, set `source: instructor`
and delete `tool`; its verdict is `refuted` (D-14), and `## AI draft` explains the database's evidence. Every path
reaches the same grade bands.

## The licence of what you run

ScyllaDB 2026.4 is source-available (the last AGPL release was 6.2): the image carries the ScyllaDB Software License Agreement,
version 1.1 of 12 April 2026, at `/licenses/LICENSE-ScyllaDB-Source-Available.md`
(`dc exec n1 head -20 /licenses/LICENSE-ScyllaDB-Source-Available.md`). Study use is allowed - ScyllaDB's licence FAQ
asks "Can I use ScyllaDB to study it?" and answers "Yes." Read it before you use ScyllaDB anywhere else.
`cassandra-stress` is Apache-2.0.

## Where the data comes from

GH Archive (https://www.gharchive.org) records GitHub's public event stream, one file per hour. `itsmlab slice 7`
downloads the practice hour from `https://data.gharchive.org/2025-01-15-15.json.gz` on your machine, checks its
SHA-256, and trims it; the grader does the same with its own hours. The course redistributes nothing of GH Archive,
and neither do you: `data/` stays out of your repository.

The events carry what GitHub publishes: the **public GitHub logins** of the people and bots who caused them, and
the names of public repositories. They are public, but they are people's. In what you commit - transcripts,
`EVIDENCE.md` - use the bot accounts the lab is about, such as `github-actions[bot]`, and name no person's login or
repository.

## Deliverables

At the repository root, on the tag you submit:

| path | what |
|---|---|
| `ring/compose.yml`, `scylla/scylla.yaml` | the ring, from the package (D-01, D-02) |
| `db/schema.cql`, `db/model.yaml` | your model (D-03, D-06 to D-11) |
| `db/ai-model-proposal.cql` | the assistant's first answer, verbatim, or the instructor schema copied (D-15) |
| `EVIDENCE.md` | the front matter and the five sections: the reasoning artifact (D-15 to D-20) |
| `itsmlab.yaml` | `lab: 7` |
| `stretch/...` | Stretch only (D-21 to D-24) |

Your `svcdesk` with Lab 2's `GET /dora/ticket-events` is there already. `data/` is not.

## When a check fails

| check | the usual cause |
|---|---|
| 1.01 | the image by `:2026.3` or `:latest` alone; a flag missing or changed; no `ipv4_address`; seeds by name |
| 1.02 | `scylla.yaml` edited, or turned into CRLF by a Windows checkout; a node without the mount |
| 1.03 | Docker short of memory (Docker Desktop's VM below 3 GB), or your own ring and a Stretch stack running beside the checker's |
| 2.02 | `SimpleStrategy`; a column outside D-06 (the replay's aliases do not apply to your schema); a keyspace other than `db/model.yaml`'s |
| 2.03 | `ALLOW FILTERING`; a marker D-09 does not list (`:start`, `:date`); `SELECT *` or another returned column; `IN (:buckets)` instead of `IN :buckets` |
| 2.04 | a vocabulary name with the wrong type (`created_at text`); a `bucket` column without `buckets` in `db/model.yaml` |
| 2.05 | a primary key without `event_id` (events of the same second overwrite each other); `created_at <= :to_ts` instead of `<`; a bucketed table whose query does not ask every bucket |
| 2.06 | buckets sized for the practice slice, not for D-05 (step 4, DATA-SPEC.md section 8) |
| 3.01 | `GET /dora/ticket-events` missing, or not Lab 2's contract (lab2/METRIC-SPEC.md section 7) |
| 3.02 | a key without `at` and `phase`; a `ticket_id` type your ids do not fit (`uuid` for ids that are not UUIDs) |
| 4.01 | the draft edited, or given a header; `tool` without a version; a front-matter field missing |
| 4.02 | a verdict from a draft other than the committed one, or recorded before loading and flushing |
| 4.03 | a row count other than 10,792: another table, a node not flushed, or not the practice slice |
| 4.04 | `OperationTimedOut` in place of the Raft message; a `--request-timeout` below 70; one of the four answers missing |
| 4.05 | `throttle=` or no `-rate fixed=`; the tool's RF 1 or `LOCAL_ONE`; numbers that are not the summary's; an op rate more than 10 % below the fixed rate; a section under 400 characters |

## Submission, receipts and attempts

Same path as before; every command runs in your repository root.

1. **Implement**, running `./itsmlab.sh verify 7` as often as you like. Tier A runs are unlimited and never count.
2. **Commit and push**: `git add -A && git commit -m "Lab 7 attempt 1" && git push origin main`.
3. **Verify the committed tree**: `./itsmlab.sh verify 7` exits 0 and its `commit` line does not say `(dirty)`.
4. **Tag and push the tag**: `git tag -a lab7/v1 -m "Lab 7 attempt 1"` and `git push origin lab7/v1`. Tier B grades
   the tag's files, never your working directory.
5. **Submission receipt**: `./itsmlab.sh submit 7 --kind submission --tag lab7/v1`. Open the URL, submit the issue.
6. Three attempts. Attempt 1 is due Sunday 13 December 2026, 23:59:59 (Europe/Warsaw); that deadline is advisory - a
   receipt after it is marked `after_attempt1_due` and still counts. Attempts 2 and 3 are the correction window and close
   **Saturday 16 January 2027 at 08:00:00 Europe/Warsaw**, on the morning of session 8; a receipt after that instant is
   `late` and still counts, with 10 % off its points if it arrives before Saturday 30 January 2027, 08:00 (two weeks, as
   no session follows) and 50 % off after that. The best attempt counts, after its penalty.
7. The grade arrives as a comment `itsmlab grade` on the submission's issue, within about half an hour: the grader
   brings up its ring and loads your graded slice. No comment after an hour: ask on the forum with the issue number.

Each attempt is graded on a slice drawn afresh (see "What the grader does"): design for D-05's bounds, not for the
window of an earlier grade.

## The AI-disclosure header

Every file the `ai-disclosure` advisory covers (the end of [CHECKS.md](CHECKS.md)) carries in its first ten lines a
comment matching `ai-generated: <0-100>% - <one line on how>`. For Lab 7 that adds `db/*.cql`, `db/model.yaml` and
`EVIDENCE.md` to the earlier labs' list:

    -- ai-generated: 20% - an assistant fixed my CQL syntax, the keys and buckets are mine      (CQL)
    # ai-generated: 0% - by hand                                                                (YAML)
    <!-- ai-generated: 10% - an assistant proofread the prose -->                               (Markdown)

`db/ai-model-proposal.cql` is the exception: it is the assistant's answer, verbatim, and carries no header of its own
(on the no-AI path, the copied instructor file keeps the course's). The templates' lines read `ai-generated: ??% -
TODO ...` and are flagged until you replace `??` with a number; the templates are the course's, so say what you
added. In `EVIDENCE.md` the front matter comes first and the header goes on the line after its closing `---`.

## Style of the written artifacts

`EVIDENCE.md` is read by the lecturer (after an AI pre-screen, see the disclosure line above) and graded on whether
you can defend your numbers, not on whether you can restate the rules. The transcripts are the database's words;
the prose is yours.

- **`## Model`** puts the queries first, then each key and why it answers its query, then the arithmetic next to
  each claim: "12,000 events of one actor over 32 buckets is 375 per bucket, with a spread of about 19; the largest
  of 32 buckets stays under 450, far from 1,000" beats "the buckets spread the load". Say what the day bucket does
  and does not do, and what a bucket costs a reader.
- **`## AI draft`** gives the verdict and the database's evidence for it: the statement it refused and its message,
  the table it could not load, or the partition it recorded with its rows and the node - or that it recorded
  nothing, and whether D-05's bounds would have changed that.
- **`## CAP`** explains the three answers - data plane and control plane - in your own words, after the transcript.
- **`## Stress`** explains why your p99 and your maximum differ, with your numbers, and what `fixed=` changed about
  what was measured.
