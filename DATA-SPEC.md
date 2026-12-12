<!-- ai-generated: 100% - Claude Code (Opus 5.5) wrote this rulebook from the course's Lab 7 design and tested its commands on a ring; the lecturer reviews it -->
# DATA-SPEC.md - the data rules of Lab 7

**This document is the whole rulebook.** Every rule that decides what "correct" means is here: the ring, the
course's `scylla.yaml` and its thresholds, the slices of GH Archive and the loader's vocabulary, your model and its
queries, how the database convicts a table, the AI draft and its replay, `EVIDENCE.md`, and the Stretch options.
Nothing the checker does is withheld. What is not published is **which window of GH Archive your graded attempt
gets**: the grader draws it for every attempt from a pool it keeps. The bounds every window of that pool keeps are
published (D-05), and they are what you design for.

Where this document and an assistant disagree, this document wins. And nothing you write down is believed: the
grader brings up its own ring with the course's `scylla.yaml`, applies your schema, loads its own slice, runs your
queries, and reads the database's large-data tables itself. What your ring said is evidence for your reasoning; it
is never what your grade reads.

Rule ids (`D-01` .. `D-24`) are stable. The checker's messages and [CHECKS.md](CHECKS.md) cite them.

**Words used below.** *The ring* is the three-node ScyllaDB cluster of D-01, its nodes `n1`, `n2`, `n3`. *A slice* is
the events of one GH Archive hour whose `created_at` lies in one 15-minute window, trimmed to six fields (section 2).
*The practice slice* is published (D-04); *the graded slice* is withheld and drawn per attempt (D-05). *A partition*
is the set of rows that share a partition key. *To flush* is `nodetool flush`: a node writes what it holds in memory
(its memtables) into files on disk (SSTables). *Convicted* is D-12: the database recorded one of your partitions,
rows or cells as too large. *The loader* is the checker's code that fills tables from a slice (D-06); `itsmlab load
7` runs it against your ring. *The draft* is `db/ai-model-proposal.cql`, and *the replay* is what the checker does
with it (D-16). *CL* is a consistency level (`ONE`, `QUORUM`).

---

## 1. The ring

| component | your ring (`ring/compose.yml`, from the package) | the checker (Tier A) and the grader (Tier B) |
|---|---|---|
| ScyllaDB | three nodes of `scylladb/scylla:2026.4.1`, pinned by digest (2026.3.2 until 11 December 2026, still accepted in your compose), fixed IPv4 addresses, the course's `scylla.yaml` | the same image, flags and `scylla.yaml`, from the checker's own compose file - never yours |
| the data | `itsmlab slice 7` downloads and trims the practice slice; `itsmlab load 7` loads it into your ring | the same loader: the practice slice in Tier A, the graded slice in Tier B |
| `svcdesk` | yours, as in Labs 1 to 6 | built and started from your repository; the checker creates tickets and reads Lab 2's stream |
| `cassandra-stress` | `scylladb/cassandra-stress:3.21.1`, a sibling container on the ring's network | not run: the numbers are your machine's (D-19) |
| Prometheus | Lab 3's, for Stretch 4 only | not run |

What you give the ring is declarative: CQL (`db/schema.cql`, the queries of `db/model.yaml`, the draft) and the data
the loader writes. User-defined functions are off in the course's `scylla.yaml` (the default), so no code of yours
runs inside the ring. Your only code is `svcdesk`, which the grader runs in its sandbox as in Labs 1 to 6.

Start from the template [ring/compose.yml](ring/compose.yml): it satisfies D-01 and D-02 as it is.

| id | rule |
|---|---|
| D-01 | `ring/compose.yml` runs three nodes of `scylladb/scylla:2026.4.1` (the tag or its digest; the template has both; the earlier pin `2026.3.2` is still accepted), each with `--smp 1 --memory 1G --overprovisioned 1 --developer-mode 1 --reactor-backend=epoll` (with `=` or a space), on a user-defined network with a **fixed IPv4 address per node** (`ipv4_address`), seeds by address. Fixed addresses are not decoration: a node stopped and started again may otherwise come back with another node's address, and ScyllaDB then refuses to start ("Attempt to add ... as saved endpoint") - measured by the course when two nodes were restarted. |
| D-02 | `scylla/scylla.yaml` is the course's file, byte for byte (its SHA-256 is in section 9), mounted as `/etc/scylla/scylla.yaml` into every node. You cannot silence the database by editing it: the grader's ring uses its own copy, and a changed file fails 1.02. |
| D-03 | The keyspace of `db/schema.cql` uses `NetworkTopologyStrategy` with replication factor 3 and the default tablets. (`SimpleStrategy` is refused with tablets: "SimpleStrategy doesn't support tablet replication".) |

Two answers of the ring that are not errors. Every `CREATE KEYSPACE` with replication factor 3 is answered with a
warning, "Keyspace '...' is not RF-rack-valid: the replication factor doesn't match the rack count in at least one
datacenter": the ring has one rack, and three replicas cannot sit in three racks. The keyspace is created. And
`nodetool status` ends with "Note: Non-system keyspaces don't have the same replication settings, effective ownership
information is meaningless", which is true and harmless.

---

## 2. The data and the loader

### 2.1 GH Archive

GH Archive (https://www.gharchive.org) publishes GitHub's public event stream as one gzipped JSON file per hour,
`https://data.gharchive.org/<YYYY-MM-DD-H>.json.gz`. The lab uses hours of January to March 2025: the archive's
files of 2026 hold a fraction of the events a second collector saw (Lecture 7), while the files of early 2025 predate
the drop users reported after May 2025 and hold 227,000 to 260,000 events an hour. Some hours are missing from the archive, and a file could change, so every hour the lab uses is
pinned by the SHA-256 of its `.json.gz`.

The course redistributes nothing of GH Archive: `itsmlab slice 7` (and the grader) download the hour, check its
SHA-256 and trim it on your machine. The trimmed events keep the public GitHub logins and repository names that GH
Archive publishes; `data/` stays out of your repository (the course template's `.gitignore` ignores it).

### 2.2 A slice

A slice is the events of one GH Archive hour whose `created_at` lies in a 15-minute window `[hh:mm, hh:mm+15)`, `mm`
one of 00, 15, 30, 45 (UTC), each trimmed to six fields, in this order:

| field | from the archive's event |
|---|---|
| `event_id` | `id` (decimal digits, as a string) |
| `type` | `type`, for example `PushEvent` |
| `actor` | `actor.login` |
| `repo` | `repo.name`, `owner/name` |
| `org` | `org.login`, or `null` |
| `created_at` | `created_at`, the archive's own UTC string, for example `2025-01-15T15:00:00Z` |

The trimmed slice is JSON Lines - one object per event, with the keys in that order, serialised as Python's
`json.dumps(obj, separators=(",", ":"), ensure_ascii=False)`, one per line - ordered by `created_at`, then by
`event_id` as an integer. Its SHA-256 (of the uncompressed JSON Lines, not of the `.gz`) is part of its identity.

| id | rule |
|---|---|
| D-04 | **The practice slice**: `itsmlab slice 7` downloads GH Archive hour `2025-01-15-15`, checks it, and writes the trimmed window 15:00-15:15 to `data/practice.jsonl.gz` (git-ignored: the course does not redistribute GH Archive). Its SHA-256 - of the uncompressed JSON Lines - is published (below and section 9). |
| D-05 | **The graded slice** is a withheld 15-minute window of a GH Archive hour of January to March 2025, drawn per attempt, with at most 70,000 events, at most **12,000 events of one actor**, at most **1,500 of one repository**, inside one UTC day. Design for these bounds, not for the practice slice. |

| the practice slice | value |
|---|---|
| hour file | `2025-01-15-15.json.gz`, SHA-256 `9dd787b204c65135b9af4e9813d31d2d8a59736fee3a01be5022607c7f326139` |
| window | 15:00:00 to 15:15:00 UTC, 15 January 2025 |
| events | 66,249 |
| trimmed | 10,390,253 bytes, SHA-256 `fd55ad9aaebfb382484d237f4bd49165ab0fcc35b466052f3db4cd7bb586c901` |
| largest actor | `github-actions[bot]`, 10,792 events (16 % of the slice) |
| largest repository | 521 events |

`gunzip -c data/practice.jsonl.gz | sha256sum` (macOS: `| shasum -a 256`) prints the trimmed SHA-256; `itsmlab
slice 7` prints both.

**What the numbers say.** One account, `github-actions[bot]` - GitHub's own automation - writes about a sixth of every
window's events. The largest repository writes well under 1 % of the practice slice. The hot key of GitHub's event
stream is an actor, and a bot: not "a handful of mega-repos". But a repository is not safe either: D-05 allows 1,500
events of one repository in a graded window, more than the 1,000 rows a partition may hold (D-12).

### 2.3 The loader and its vocabulary

| id | rule |
|---|---|
| D-06 | **The loader** fills a table's columns by name from this vocabulary and refuses a table with any other column: `event_id` (`text` or `bigint`), `type`, `actor`, `repo`, `org` (`text`; `org` may be null), `created_at` (`timestamp`), `day` (`date`, the UTC date of `created_at`), `hour` (`int`, 0-23, UTC), `minute` (`int`, 0-59), `bucket` (`int`, `event_id mod B`, B the table's `buckets` in `db/model.yaml`); for `events_by_ticket`: `ticket_id` (`text` or `uuid`), `at` (`timestamp`), `phase`, `priority`, `state` (`text`), `day` (`date` of `at`). Every column of a loaded table is filled; nothing else is written. `itsmlab load 7` runs exactly this loader against your own ring. |

The vocabulary as a table:

| column | CQL type | the value the loader writes |
|---|---|---|
| `event_id` | `text` or `bigint` | the event's `event_id` (as text, or as the number) |
| `type` | `text` | `type` |
| `actor` | `text` | `actor` |
| `repo` | `text` | `repo` |
| `org` | `text` | `org`, or null |
| `created_at` | `timestamp` | `created_at` |
| `day` | `date` | the UTC date of `created_at` |
| `hour` | `int` | the UTC hour of `created_at`, 0-23 |
| `minute` | `int` | the minute of `created_at`, 0-59 |
| `bucket` | `int` | `event_id mod B`, with B the table's `buckets` in `db/model.yaml` (D-08) |
| **`events_by_ticket` only** | | from Lab 2's `GET /dora/ticket-events` ([lab2/METRIC-SPEC.md](../lab2/METRIC-SPEC.md) section 7) |
| `ticket_id` | `text` or `uuid` | `ticket_id` |
| `at` | `timestamp` | `at` |
| `phase` | `text` | `phase`: `created`, `acknowledged`, `resolved` or `closed` |
| `priority` | `text` | `priority` |
| `state` | `text` | `state`, the ticket's state at that instant |
| `day` | `date` | the UTC date of `at` |

In your own model a column the vocabulary does not name (`payload`, `ts`, `repo_name`), or a vocabulary name with a
type the table does not take (`created_at text`), makes the table unloadable (D-07). The replay of the AI draft is
more lenient (D-16): only the draft's key columns must be fillable, with four aliases; your own `db/schema.cql` uses
the names above.

---

## 3. Your model (`db/schema.cql`, `db/model.yaml`)

```yaml
lab7_model:
  keyspace: gh
  tables:
    events_by_repo:   {buckets: 4}
    events_by_actor:  {buckets: 32}
    events_by_ticket: {}
  queries:
    repo_events:   "SELECT event_id FROM gh.events_by_repo WHERE repo = :repo AND day = :day AND bucket IN :buckets AND created_at >= :from_ts AND created_at < :to_ts"
    actor_events:  "SELECT event_id FROM gh.events_by_actor WHERE actor = :actor AND day = :day AND bucket IN :buckets AND created_at >= :from_ts AND created_at < :to_ts"
    ticket_events: "SELECT at, phase FROM gh.events_by_ticket WHERE ticket_id = :ticket_id"
```

That is the shape of `db/model.yaml`, with one possible set of queries; [db/model.example.yaml](db/model.example.yaml)
has it with comments. The queries presume a schema - partition keys, clustering columns - that you write in
`db/schema.cql`, and the numbers of buckets are yours to derive from D-05 and defend in `## Model` (section 8 works
the arithmetic through).

| id | rule |
|---|---|
| D-07 | `db/schema.cql` creates the keyspace of `db/model.yaml` (D-03) and the three tables `events_by_repo`, `events_by_actor`, `events_by_ticket`, only with columns of D-06, and nothing the grader's ring refuses. It may create other tables; they are not loaded. |
| D-08 | `db/model.yaml` has the key `lab7_model` with `keyspace`, `tables` (each of the three; `buckets` 1..100 for a table with a `bucket` column, absent otherwise) and the three queries. |
| D-09 | **The queries.** Each is one CQL `SELECT` from its table with named markers taken only from `:repo`, `:actor`, `:ticket_id`, `:from_ts`, `:to_ts` (timestamps, `to - from` at most 15 minutes, inside one UTC day), `:day` (the date of `:from_ts`), `:days` (a list: the dates `[from, to)` touches), `:hour`, `:hours` (lists as for days), `:buckets` (the list `0..B-1` of the table); no `ALLOW FILTERING`, no `TOKEN(`. `repo_events` and `actor_events` return `event_id`; `ticket_events` returns `at` and `phase`. |
| D-10 | **Right answers.** For every probe the checker sends - the slice's largest actor and repository, and at least ten others drawn from the slice, each over a window inside it - the query returns exactly the events of the slice that match (as a set of `event_id`); `ticket_events` returns exactly the ticket's events of Lab 2's stream. |
| D-11 | Every table has a primary key under which no two events of the slice share a row (so no event overwrites another): include `event_id` (or, for tickets, `at` and `phase`) in it. D-10 catches it anyway. |

**The markers**, and what the checker binds to each:

| marker | bound to | type |
|---|---|---|
| `:repo` | the probed repository, `owner/name` | text |
| `:actor` | the probed login | text |
| `:ticket_id` | a ticket the checker created | as your column |
| `:from_ts`, `:to_ts` | the probe's window `[from, to)`: at most 15 minutes, inside one UTC day | timestamp |
| `:day` | the UTC date of `:from_ts` | date |
| `:days` | the list of UTC dates `[from, to)` touches (inside one day: one date) | list of dates |
| `:hour` | the UTC hour of `:from_ts` | int |
| `:hours` | the list of UTC hours `[from, to)` touches | list of ints |
| `:buckets` | `[0, 1, ..., B-1]`, B the table's `buckets` | list of ints |

A marker that stands for a list is written without parentheses: `bucket IN :buckets`. The checker prepares each
query through the driver and binds the markers, so a query must be valid CQL as a prepared statement. To run one by
hand in `cqlsh`, which cannot bind markers, replace each marker with a value; `HANDOUT.md`, steps 4 and 6, shows it.

---

## 4. The database as judge

### 4.1 The thresholds

The course's `scylla/scylla.yaml` is the image's own `/etc/scylla/scylla.yaml` (2026.3.2) with five lines set and
nothing else changed (2026.4.1's own file differs from 2026.3.2's only in comments, so the course file and its sha256
stay as they were):

| setting | default | course | why |
|---|---|---|---|
| `compaction_rows_count_warning_threshold` | 100000 | **1000** | the conviction: a partition of more than 1,000 rows |
| `compaction_collection_elements_count_warning_threshold` | 10000 | **1000** | a set or list of event ids in one partition is the same crime in a collection |
| `compaction_large_partition_warning_threshold_mb` | 1000 | **1** | the smallest value the option takes |
| `compaction_large_row_warning_threshold_mb` | 10 | **1** | idem |
| `compaction_large_cell_warning_threshold_mb` | 1 | 1 | already the smallest |

These are the warning thresholds that fill `system.large_partitions`, `system.large_rows` and `system.large_cells`
when an SSTable is written - at a flush or a compaction. The write itself **succeeds**: the database records the
crime and goes on. (ScyllaDB 2026.3 also has *Large Data Guardrails*, which can refuse a write; they are opt-in per
table and stay off in this lab, so every schema's data is written, and then judged.)

### 4.2 The conviction

| id | rule |
|---|---|
| D-12 | **Convicted**: after the slice is loaded and every node flushed (`nodetool flush <keyspace>`), a table that appears in `system.large_partitions`, `system.large_rows` or `system.large_cells` of any node, queried per node with `WHERE keyspace_name = ... AND table_name = ...`. Test for any row, not for a number: each SSTable keeps at most 10 records per type. A materialized view - and so a secondary index, whose view is `<index>_index` (Stretch 3) - is a table to the database: it is flushed with its keyspace and recorded under its own name, and a view built on a table is judged the same way. |
| D-13 | Your three tables are not convicted on the practice slice (Tier A) nor on the graded slice (Tier B). |
| D-14 | The course's `db/instructor-hot-partition.cql` (one partition per actor) is convicted on every slice: the checker loads it on its own ring as proof that the path works, and your `EVIDENCE.md` shows its conviction on your ring (D-17). |

### 4.3 How to read the large-data tables

Five facts decide how the tables must be read. The first three were checked on the course's ring on 30 September
2026; the last two are ScyllaDB's documentation.

1. **Nothing is recorded until a flush.** The records are written with an SSTable. Data still in memory has no
   SSTable yet: straight after loading, `system.large_partitions` answers `(0 rows)`, whatever the schema. Flush,
   then read.
2. **Every node, separately.** The three tables are local to the node you ask, and since ScyllaDB 2026.2 they are
   virtual: each is read from the metadata inside that node's SSTables. With replication factor 3 on three nodes
   every node holds every partition, so every node flushes and every node reports - but only what it wrote itself.
   Flush all three (`nodetool flush <keyspace>` on `n1`, `n2` and `n3`) and read each.
3. **Filter.** The tables hold records for every table of the node: your other keyspaces, the instructor's, the
   draft's, and - at low enough thresholds - ScyllaDB's own schema tables. `keyspace_name` and `table_name` are the
   tables' partition key, so `WHERE keyspace_name = 'gh' AND table_name = 'events_by_actor'` is an efficient query.
4. **Any row, not a count.** Each SSTable keeps at most 10 records per type
   (`compaction_large_data_records_per_sstable`, default 10). A table with 40 oversized partitions shows at most 10
   per SSTable. One row convicts.
5. **One SSTable at a time.** "Large partitions are detected only when they are stored in a single SSTable"
   (ScyllaDB's documentation). A partition whose rows were loaded in several rounds, with a flush between them, may
   sit in several SSTables that each stay under the threshold until a compaction merges them. The checker and the
   grader load once and flush once; do the same - to start again, drop the keyspace and load it afresh.

By hand, on your ring (`dc` is `docker compose -f ring/compose.yml`, as in the handout):

    dc exec n1 nodetool flush instructor
    dc exec n2 nodetool flush instructor
    dc exec n3 nodetool flush instructor
    dc exec n1 cqlsh -e "SELECT keyspace_name, table_name, partition_key, rows, partition_size FROM system.large_partitions WHERE keyspace_name = 'instructor' AND table_name = 'events_by_actor';"

and the same `SELECT` on `n2` and `n3`. For `system.large_rows` the size column is `row_size`; for
`system.large_cells` it is `cell_size`, with `collection_elements` for a collection (there is no
`system.large_collections`: an oversized collection is recorded in `system.large_cells`). `itsmlab guardrails 7
[--keyspace K]` does all of it - flushes every node of your ring and prints, per node, what the three tables hold
for the keyspace's tables and views (by default the keyspace of `db/model.yaml`).

On the practice slice the instructor schema's `events_by_actor` is convicted on every node, with one partition:
`github-actions[bot]`, 10,792 rows - exactly the actor's events of the slice, because the database counts exactly.
Its `events_by_repo` is not convicted on the practice slice (521 rows at most); D-05 does not promise the same of a
graded one.

---

## 5. The AI draft

| id | rule |
|---|---|
| D-15 | `db/ai-model-proposal.cql` is the assistant's first answer to the package's prompt (`ai/PROMPT.md`), verbatim (or, without AI, `db/instructor-hot-partition.cql` copied: the no-AI path). `EVIDENCE.md`'s front matter `lab7_ai_draft` records `source` (`ai` or `instructor`), `tool` (with its version, when `ai`), `verdict` (`confirmed` or `refuted`), `slice` (`practice`), `slice_sha256` and `scylla_yaml_sha256`, `buckets` (optional, D-16), and `reason` (one line). The draft is the CQL of the answer; an answer wrapped in a Markdown code block is committed as the block's content. |
| D-16 | **The replay.** On a fresh ring the checker applies the draft as written and loads the practice slice into every draft table whose primary-key columns are GH columns of D-06 (with the aliases `repo_name`, `actor_login`, `event_type`, `id`); other columns of such a table that the loader cannot fill stay null; a table whose key is made of ticket columns is skipped (the slice has no tickets). A `bucket` column takes B from `lab7_ai_draft.buckets` (`{table: n}`, what the assistant said; 1 when it said nothing). Then it flushes and reads the large-data tables. The draft is **refuted** when the database refuses a statement of it, when a GH table's key has a column the loader cannot fill, or when a draft table, or a view built on one, is convicted; otherwise **confirmed**. The recorded verdict must be the replay's. Both verdicts score the same; a verdict the database contradicts does not. |

**Verbatim** means the CQL of the first answer exactly as the assistant wrote it, statements and comments alike. If
it wrapped the CQL in a Markdown code block, the file holds what is inside the block; prose it wrote outside the CQL
belongs in `## AI draft`, not in the file. Nothing is corrected, not even a typo: a statement the ring refuses is the
database's verdict on the draft. The file carries no `ai-generated` header of its own - it is the assistant's by
construction.

**The aliases** of the replay: a draft column named `repo_name` is filled as `repo`, `actor_login` as `actor`,
`event_type` as `type`, and `id` as `event_id`. Only the primary key decides whether a draft table can be loaded: a
key column outside D-06 and the aliases makes the table unloadable; any other unknown column simply stays null. A
table keyed by ticket columns is skipped (the slice has no tickets).

**The verdict**, decided by the database in this order:

| the replay | verdict | what `reason` names |
|---|---|---|
| a statement of the draft is refused (for example `SimpleStrategy` under tablets) | refuted | the statement and the database's message |
| a GH table cannot be loaded (a **key** column outside D-06 and the aliases, or a key type the loader cannot fill) | refuted | the table and the column |
| a table of the draft appears in a node's large-data tables after the flush | refuted | the table, the partition and its rows |
| none of these | confirmed | what the database recorded: nothing, for every table |

The verdict names the practice slice. A draft that the practice slice does not convict and a graded slice would is
still **confirmed**: the verdict is about what the database said on the slice it was judged on. Whether a model
survives D-05's bounds is judged on your own `db/schema.cql` (D-13), and `## AI draft` is the place to say whether
the draft would have.

---

## 6. `EVIDENCE.md`

The front matter, with example values (the stress numbers are from the course's machine; yours will differ, and
yours are what count):

```yaml
---
lab7_ai_draft:
  source: ai                                   # ai | instructor (the no-AI path)
  tool: "<assistant> <model and version>, <where>, <date>"
  verdict: refuted                             # confirmed | refuted: the replay's (D-16)
  slice: practice
  slice_sha256: fd55ad9aaebfb382484d237f4bd49165ab0fcc35b466052f3db4cd7bb586c901
  scylla_yaml_sha256: 5806b13274cf2500f400e389d3280996e4797d7a83131a08925d5a6522f92766
  reason: "events_by_actor convicted on n1, n2, n3: partition github-actions[bot], 10792 rows"
lab7_stress:
  image: scylladb/cassandra-stress:3.21.1
  command: "write n=60000 cl=QUORUM -schema replication(strategy=NetworkTopologyStrategy,replication_factor=3) -rate threads=32 fixed=2000/s -node 172.28.70.11 -mode native cql3"
  op_rate: 1929                                # op/s, the summary's "Op rate"
  p99_ms: 0.7                                  # "Latency 99th percentile"
  p999_ms: 2.9                                 # "Latency 99.9th percentile"
  max_ms: 17.5                                 # "Latency max"
---
```

| id | rule |
|---|---|
| D-17 | **Guardrails.** A section `## Guardrails` with the output of `system.large_partitions` on one of your nodes after loading the practice slice into the instructor's schema and flushing: the row for `github-actions[bot]` with its row count, which must be the practice slice's (10,792: the database counts exactly). |
| D-18 | **CAP.** A section `## CAP` with the transcript, commands and output as they came: two nodes stopped (`docker compose stop`); at `CONSISTENCY ONE` your `actor_events` query answering with rows; at `CONSISTENCY QUORUM` the same query refused with `Cannot achieve consistency level for cl QUORUM. Requires 2, alive 1`; `cqlsh --request-timeout=90` (at least 70) running a `CREATE TABLE`, refused with a message containing `there is no raft quorum` - an `OperationTimedOut` is the client giving up, not the database answering, and is not accepted; the nodes started again and `nodetool status` showing three `UN`. The grader reproduces the three answers on its own ring with your query. |
| D-19 | **Stress.** Front matter `lab7_stress`: `image` (`scylladb/cassandra-stress:3.21.1`), `command`, `op_rate`, `p99_ms`, `p999_ms`, `max_ms`; and a section `## Stress` with the tool's summary lines as printed and the explanation. The command writes at `cl=QUORUM` into a keyspace with replication factor 3 (`NetworkTopologyStrategy`; the tool's `replication(strategy=NetworkTopologyStrategy,factor=3)` or `replication_factor=3`) for at least 30 s (`n=` at least 30 times the rate) with `-rate fixed=<n>/s`: only the fixed rate measures latency from the moment an operation should have started (coordinated omission, Lecture 3). The numbers agree with the summary lines; p99 <= p99.9 <= max; the op rate is within 10 % of the fixed rate. Why p99 and max differ is read by the lecturer. |
| D-20 | Sections `## Model` (the queries first, then each key and the arithmetic against D-05's bounds) and `## AI draft` (the verdict and the database's evidence for it), each at least 400 characters. Human-read with D-17..D-19's prose (the reasoning artifact). |

**The CAP transcript, step by step** (the commands are in `HANDOUT.md`, step 6):

| step | what you run | the answer that counts |
|---|---|---|
| 1 | `docker compose -f ring/compose.yml stop n2 n3` | the two nodes stopped |
| 2 | `nodetool status` on `n1` | `UN` for `n1`, `DN` for the other two |
| 3 | `CONSISTENCY ONE;` and your `actor_events` with values in place of the markers | rows: `(N rows)` with N at least 1 |
| 4 | `CONSISTENCY QUORUM;` and the same query | `Cannot achieve consistency level for cl QUORUM. Requires 2, alive 1` |
| 5 | `cqlsh --request-timeout=90 -e "CREATE TABLE ..."` - once | after about 60 s, a message containing `there is no raft quorum` |
| 6 | `docker compose -f ring/compose.yml start n2 n3`, then `nodetool status` | three lines `UN` |

What each answer is. Step 4 is the data plane: a read at `QUORUM` needs 2 of the 3 replicas, the coordinator knows
only 1 is alive, and it refuses at once - measured in about a second. Step 5 is the control plane: a schema change
goes through Raft (group 0), which needs a majority of its three voters; the node waits for one to come back, and
after 60 s (`group0_raft_op_timeout_in_ms`) it gives up and says so, for example: `raft operation [read_barrier]
timed out, there is no raft quorum, total voters count 3, alive voters count 1, dead voters [...]`. cqlsh's own
default timeout is 10 s: with it, the client gives up first and prints `OperationTimedOut ... Client request
timeout` - which says nothing about Raft, and is not accepted. The grader matches the server's own strings,
`Requires 2, alive 1` and `there is no raft quorum`.

---

## 7. Stretch (any two of four)

| id | rule |
|---|---|
| D-21 | **Vector search** (never graded-critical: the docs call it "available only in ScyllaDB Cloud"): `stretch/vector/` holds a compose file adding `scylladb/vector-store:1.11.0` (pinned; `:latest` is an old 1.5.1) and `--vector-store-primary-uri` on the nodes, `vector.cql` (a table with a `vector<float, N>` column and its vector index) and `transcript.md` with an `ORDER BY ... ANN OF ...` query and its rows. Checked for consistency only. |
| D-22 | **Alternator**: `stretch/alternator/requests.jsonl`, the DynamoDB API calls you made with `curl` (one JSON object per line: `target`, e.g. `DynamoDB_20120810.CreateTable`, and `body`; at most 50 lines, each body at most 64 KB; end with a `DeleteTable` so the file replays on a fresh ring) and `responses.jsonl`, line i the response body to request i (an error is a body with `__type`). The checker enables Alternator on its ring (`--alternator-port 8000 --alternator-write-isolation always`; it listens on each node's address, no authentication by default), replays the requests in order on a fresh state, and compares the parsed answers, ignoring `CreationDateTime`, `TableId`, `LastUpdateToPayPerRequestDateTime` and `WarmThroughput` (new in 2026.4) wherever they occur and `DescribeEndpoints`' addresses. (Global and local secondary indexes are refused on the one-rack tablets ring.) |
| D-23 | **A secondary index is a materialized view**: `stretch/index.cql` creates a keyspace with `tablets = {'enabled': false}` (on the one-rack ring a tablets keyspace with RF 3 refuses indexes: it is not RF-rack-valid), a copy of one of your tables in it (same columns and key), and an index on it; `stretch/index.md` shows `system_schema.views` before and after. The checker applies it and finds the index's view. |
| D-24 | **Shard per core**: `stretch/shards/compose.override.yml` starts one node with `--smp 2` (your `ring/compose.yml` keeps `--smp 1` for 1.01; run it as a throwaway ring - a node that has run with two shards cannot go back to one on a tablets ring: "reducing shard count with tablet-enabled tables is not yet supported"), Lab 3's Prometheus image scraping `:9180` of every node, and `stretch/shards.md` with a PromQL query and its result showing two values of the `shard` label for that node and one for the others. Checked for consistency only. |

[stretch/README.md](stretch/README.md) has a recipe for each.

---

## 8. Worked example: sizing the buckets from D-05

`events_by_actor` keyed `((actor, day, bucket), created_at, event_id)`: an actor's events of one slice split over B
partitions by `event_id mod B`. Event ids are not consecutive inside a slice - the practice slice's 66,249 ids spread
over about 2.39 million numbers - but their remainders mod B are close to uniform. So an actor with n events puts about n / B into each bucket, give or take a binomial spread: the standard
deviation of one bucket is `sqrt(n x (1/B) x (1 - 1/B))`, about `sqrt(n / B)`.

D-05 allows 12,000 events of one actor in a slice:

| B | rows per bucket, on average | spread (one standard deviation) | against 1,000 rows |
|---|---|---|---|
| 1 (no bucket) | 12,000 | - | convicted: this is the instructor's schema |
| 12 | 1,000 | about 30 | convicted: the average is the threshold, so about half the buckets go over |
| 16 | 750 | about 27 | a bucket would have to be 9 standard deviations above the average |
| 32 | 375 | about 19 | room to spare |

Measured on the practice slice, `github-actions[bot]`'s 10,792 events: B = 12 puts 855 to 935 rows in a bucket, B = 16
puts 646 to 707, B = 32 puts 294 to 367. The largest bucket at B = 16 is 32 rows above the average: "even" means
even to within a few dozen rows, and the margin has to cover that.

`events_by_repo`: D-05 allows 1,500 events of one repository. B = 1 leaves a partition of up to 1,500 rows -
convicted on a window near the bound, though not on the practice slice, whose largest repository has 521; B = 2
leaves about 750 per bucket, give or take 19; B = 4 leaves about 375.

Measured on the course's ring (30 September 2026, the practice slice): `(actor)` alone convicted with 10,792 rows on
every node; `(actor, day, bucket)` with B = 32 and `(repo, day, bucket)` with B = 4 not convicted.

**A day bucket does nothing inside one slice**: every event of a slice has the same UTC day, so `day` in a partition
key divides nothing. What it bounds is growth over time - a real table keeps every day, and without `day` an actor's
partition grows for as long as the actor is active. That is what `## Model` should say about it.

**A bucket costs the reader.** `bucket IN :buckets` asks B partitions for every query: 32 buckets are 32 partitions
read to answer one actor's window. More buckets are not free; the arithmetic above is what tells you how many are
enough.

---

## 9. Numbers at a glance

| what | value | rule |
|---|---|---|
| the image | `scylladb/scylla:2026.4.1@sha256:2357101250d9192826ed0dd0b97808e20264bd85074481dd5f8e617ee2a1638a` | D-01 |
| the node flags | `--smp 1 --memory 1G --overprovisioned 1 --developer-mode 1 --reactor-backend=epoll`, seeds by address | D-01 |
| the course's `scylla.yaml` | SHA-256 `5806b13274cf2500f400e389d3280996e4797d7a83131a08925d5a6522f92766` (the image's own file: `4a803486b350e0dc6d87fb751ee6ef65145be1ac5d9c53b216a1fdce2f285591`) | D-02 |
| the thresholds | 1,000 rows per partition; 1,000 collection elements; 1 MB per partition, row and cell | section 4.1 |
| the keyspace | `NetworkTopologyStrategy`, replication factor 3, tablets (the default) | D-03 |
| the practice hour | `2025-01-15-15.json.gz`, SHA-256 `9dd787b204c65135b9af4e9813d31d2d8a59736fee3a01be5022607c7f326139` | D-04 |
| the practice slice | 15:00-15:15 UTC; 66,249 events; 10,390,253 bytes of JSON Lines, SHA-256 `fd55ad9aaebfb382484d237f4bd49165ab0fcc35b466052f3db4cd7bb586c901` | D-04 |
| its largest actor and repository | `github-actions[bot]` 10,792; 521 | D-04, D-17 |
| the graded slice | a 15-minute window of an hour of January-March 2025; at most 70,000 events, 12,000 of one actor, 1,500 of one repository; one UTC day | D-05 |
| buckets | 1..100 per table with a `bucket` column | D-08 |
| a query's window | `to - from` at most 15 minutes, inside one UTC day | D-09 |
| the probes | the largest actor and repository, and at least ten others, each over a window inside the slice | D-10 |
| conviction | any row for the table in any node's `large_partitions`, `large_rows` or `large_cells`, after flushing every node | D-12 |
| the instructor's row | `github-actions[bot]`, 10,792 rows | D-17 |
| the CAP strings | `Requires 2, alive 1`; `there is no raft quorum`; `--request-timeout` at least 70 s (use 90) | D-18 |
| the stress run | `scylladb/cassandra-stress:3.21.1`, `cl=QUORUM`, RF 3 (`NetworkTopologyStrategy`), `-rate fixed=<n>/s`; op rate within 10 % of n; p99 <= p99.9 <= max | D-19 |
| the prose | `## Model` and `## AI draft` at least 400 characters each | D-20 |
| the checker's ring | three `UN` within 180 s | 1.03 |

---

## 10. What you add

| path | rules |
|---|---|
| `ring/compose.yml`, `scylla/scylla.yaml` | D-01, D-02, from the package |
| `db/schema.cql`, `db/model.yaml` | D-03, D-06 to D-11 |
| `db/ai-model-proposal.cql` | D-15 |
| `EVIDENCE.md` | D-15 to D-20 |
| `stretch/...` | D-21 to D-24 |
| `itsmlab.yaml` | `lab: 7` |

`db/instructor-hot-partition.cql` may stay in your repository; the checker carries its own copy.

## 11. What the grader does with all this

It clones your submitted tag and checks D-01, D-02, D-08, D-15 and the front matter of `EVIDENCE.md` from the files.
Then it runs the checker itself, on its own runner, with two Docker daemons: your `svcdesk` is built and run in a
sandbox with no network, as in Labs 1 to 6; the ring is the checker's own - course images only, the course's
`scylla.yaml`, your CQL applied through the driver - on the runner's daemon, out of your code's reach. It loads **a
graded slice**, drawn for this attempt from its pool inside the bounds of D-05, and runs every check on it: your
schema applied (2.02), the slice loaded (2.04), your queries against every probe (2.05), every node flushed and read
(2.06), your tickets (3.01 to 3.03), and the CAP reproduction with your `actor_events` (4.04). The draft's replay
stays on the practice slice, because the verdict names it (4.02). Which window the pool gave an attempt is not
published, and it is drawn afresh for every attempt. Nothing else is withheld: the checker on your laptop runs the
same evaluation on the practice slice.
