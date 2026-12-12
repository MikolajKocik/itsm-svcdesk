---
lab7_ai_draft:
  source: ai
  tool: "Antigravity (Gemini, fresh subagent), local IDE, 2026-12-12"
  verdict: confirmed
  slice: practice
  slice_sha256: fd55ad9aaebfb382484d237f4bd49165ab0fcc35b466052f3db4cd7bb586c901
  scylla_yaml_sha256: 5806b13274cf2500f400e389d3280996e4797d7a83131a08925d5a6522f92766
  buckets: {events_by_repo: 17, events_by_actor: 67}
  reason: "nothing recorded in system.large_* on n1, n2, or n3 for any draft table after loading the practice slice and flushing"
lab7_stress:
  image: scylladb/cassandra-stress:3.21.1
  command: "write n=30000 cl=QUORUM -schema replication(strategy=NetworkTopologyStrategy,replication_factor=3) -rate threads=32 fixed=1000/s -node 172.28.70.11 -mode native cql3"
  op_rate: 986
  p99_ms: 3.8
  p999_ms: 25.1
  max_ms: 61.0
---
<!-- ai-generated: 50% - prose drafted with Gemini from verbatim ring outputs and D-05 arithmetic -->

# Lab 7 evidence

## AI draft

Given the course prompt (`ai/PROMPT.md`) in a fresh conversation with no prior context, the assistant proposed a keyspace `gh` using `NetworkTopologyStrategy` (`'datacenter1': 3`) with tablets explicitly enabled (`AND tablets = {'enabled': true}`), and three tables: `events_by_repo` keyed by `PRIMARY KEY ((repo, day, bucket), created_at, event_id)` with `-- buckets: 17`, `events_by_actor` keyed by `PRIMARY KEY ((actor, day, bucket), created_at, event_id)` with `-- buckets: 67`, and `events_by_ticket` keyed by `PRIMARY KEY (ticket_id, at, phase)`. Because `ai/PROMPT.md` stated the 1,000-row threshold and the 12,000-event actor bound, the model avoided both the `SimpleStrategy` trap and the unbucketed hot-partition trap.

We applied `db/ai-model-proposal.cql` verbatim, loaded all 66,249 events of the practice slice via `itsmlab load 7 --keyspace-from db/ai-model-proposal.cql`, flushed all three nodes, and queried `system.large_partitions`, `system.large_rows`, and `system.large_cells` via `itsmlab guardrails 7 --keyspace gh`. The database recorded zero violations on `n1`, `n2`, and `n3`, so the database's verdict on the draft is **confirmed**.

```text
$ .\itsmlab.ps1 load 7 --keyspace-from db/ai-model-proposal.cql
itsmlab: loading the tables of ai-model-proposal.cql at 172.28.70.11:9042, 172.28.70.12:9042, 172.28.70.13:9042 with the practice slice (66249 events); B for a bucket column from comments
gh.events_by_repo: 66249 rows in 15.6 s (repo, day, bucket, created_at, event_id; bucket = event_id mod 17)
gh.events_by_actor: 66249 rows in 14.9 s (actor, day, bucket, created_at, event_id; bucket = event_id mod 67)
gh.events_by_ticket: skipped: gh.events_by_ticket: its key (ticket_id, at, phase) is made of ticket columns; the slice has no tickets (D-16)

$ .\itsmlab.ps1 guardrails 7 --keyspace gh
guardrails 7: 3 nodes flushed (gh) and read in 15 s
n1 (172.28.70.11): 0 record(s)
n2 (172.28.70.12): 0 record(s)
n3 (172.28.70.13): 0 record(s)
convicted:     none
not convicted: gh.events_by_actor, gh.events_by_repo, gh.events_by_ticket
```

Even under D-05's worst-case bounds (12,000 events for one actor and 1,500 for one repository), the draft would still survive (`12,000 / 67 ≈ 179` rows/bucket and `1,500 / 17 ≈ 88` rows/bucket). However, in our own production schema (`db/schema.cql`), we did not keep `B = 17` and `B = 67` because they over-scatter reads (`67` partitions per actor query and `17` per repo query instead of `32` and `4`), and the draft omitted useful non-key columns (`type`, `org`, `actor`/`repo`, `day` on tickets) and explicit `CLUSTERING ORDER BY (created_at DESC, event_id ASC)`.

## Guardrails

The instructor's hot-partition schema (`db/instructor-hot-partition.cql`, partitioning `events_by_actor` solely by `actor`) was applied to our ring, loaded with the 66,249-event practice slice, and checked before and after flushing all three nodes:

```text
$ docker compose -f ring/compose.yml exec -T n1 cqlsh -e "SELECT keyspace_name, table_name, partition_key, rows, partition_size FROM system.large_partitions WHERE keyspace_name = 'instructor' AND table_name = 'events_by_actor';"

 keyspace_name | table_name | partition_key | rows | partition_size
---------------+------------+---------------+------+----------------


(0 rows)

$ docker compose -f ring/compose.yml exec -T n1 nodetool flush instructor
$ docker compose -f ring/compose.yml exec -T n2 nodetool flush instructor
$ docker compose -f ring/compose.yml exec -T n3 nodetool flush instructor
$ docker compose -f ring/compose.yml exec -T n1 cqlsh -e "SELECT keyspace_name, table_name, partition_key, rows, partition_size FROM system.large_partitions WHERE keyspace_name = 'instructor' AND table_name = 'events_by_actor';"

 keyspace_name | table_name      | partition_key       | rows  | partition_size
---------------+-----------------+---------------------+-------+----------------
    instructor | events_by_actor | github-actions[bot] | 10792 |         714463

(1 rows)
```

Before `nodetool flush`, `system.large_partitions` returned `(0 rows)` because the events still resided in memory (memtables) and large-data records are only emitted when an SSTable is serialized to disk. After flushing all three nodes, every node (`n1`, `n2`, `n3`) listed `github-actions[bot]` in its own local virtual `system.large_partitions` table because with `replication_factor = 3` on a 3-node ring every node owns a full replica of the partition and independently evaluates its own SSTables. The row count `10792` is the exact number of events emitted by `github-actions[bot]` in the 15-minute practice slice (16.3% of all 66,249 events), exceeding the 1,000-row warning threshold by more than 10x.

## Model

Following the query-first method, we fix the three prepared `SELECT` statements in `db/model.yaml` before designing any table:

1. `repo_events`: `SELECT event_id FROM gh.events_by_repo WHERE repo = :repo AND day = :day AND bucket IN :buckets AND created_at >= :from_ts AND created_at < :to_ts`
2. `actor_events`: `SELECT event_id FROM gh.events_by_actor WHERE actor = :actor AND day = :day AND bucket IN :buckets AND created_at >= :from_ts AND created_at < :to_ts`
3. `ticket_events`: `SELECT at, phase FROM gh.events_by_ticket WHERE ticket_id = :ticket_id`

Each table's primary key is derived directly from its query so no `ALLOW FILTERING` or `TOKEN()` scan is ever needed:
- `events_by_repo` uses `PRIMARY KEY ((repo, day, bucket), created_at, event_id)` with `CLUSTERING ORDER BY (created_at DESC, event_id ASC)`. Binding `repo`, `day`, and `bucket IN :buckets` locates the exact partitions, while `created_at` as the first clustering column supports the half-open range `[from_ts, to_ts)`. Including `event_id` in the clustering key ensures multiple events occurring within the same second never overwrite each other.
- `events_by_actor` mirrors this design with `PRIMARY KEY ((actor, day, bucket), created_at, event_id)` and `CLUSTERING ORDER BY (created_at DESC, event_id ASC)`.
- `events_by_ticket` uses `PRIMARY KEY ((ticket_id), at, phase)` with `CLUSTERING ORDER BY (at ASC, phase ASC)`. Because a ticket transitions through at most 4 lifecycle phases (`created`, `acknowledged`, `resolved`, `closed`), each partition holds at most 4 rows and requires no bucket; including `phase` after `at` guarantees that two phases occurring at the exact same timestamp (such as immediate acknowledgement upon creation) stay distinct.

Sizing `B` against D-05's worst-case bounds (12,000 events/actor, 1,500 events/repo) and ScyllaDB's 1,000-row threshold:
- For `events_by_actor` (`B = 32`), the expected partition size at `n = 12,000` is `12,000 / 32 = 375` rows with binomial standard deviation `sqrt(12000 * (1/32) * (31/32)) ≈ 19.1` rows. Reaching 1,000 rows would require a `+32.7` sigma deviation, leaving over 500 rows of headroom.
- For `events_by_repo` (`B = 4`), the expected partition size at `n = 1,500` is `1,500 / 4 = 375` rows with standard deviation `sqrt(1500 * (1/4) * (3/4)) ≈ 16.8` rows (leaving > 37 sigma of safety margin).
- Adding `day` to the partition key does **not** split a single 15-minute UTC slice (every event in one slice shares the same UTC date), but in a long-running system it bounds partition growth across days/months. Meanwhile, every bucket carries a read fan-out cost: `bucket IN :buckets` forces the coordinator to scatter-gather `B` partitions per query (`4` for repos, `32` for actors), so choosing `B = 4` and `B = 32` balances safety under D-05 against read amplification without the unnecessary `67`-partition fan-out of the AI draft.

| table | partition key | clustering columns | B | rows per partition at D-05's bound | against 1,000 |
|---|---|---|---|---|---|
| `events_by_repo` | `(repo, day, bucket)` | `(created_at DESC, event_id ASC)` | 4 | 375 avg (std dev ~16.8) | > 37 sigma below 1,000 |
| `events_by_actor` | `(actor, day, bucket)` | `(created_at DESC, event_id ASC)` | 32 | 375 avg (std dev ~19.1) | > 32 sigma below 1,000 |
| `events_by_ticket` | `(ticket_id)` | `(at ASC, phase ASC)` | none | <= 4 (4 lifecycle phases) | 250x below 1,000 |

## CAP

```text
$ docker compose -f ring/compose.yml stop n2 n3
 Container itsm-lab7-n3-1 Stopping
 Container itsm-lab7-n2-1 Stopping
 Container itsm-lab7-n2-1 Stopped
 Container itsm-lab7-n3-1 Stopped

$ docker compose -f ring/compose.yml exec -T n1 nodetool status
Datacenter: datacenter1
=======================
Status=Up/Down/eXcluded
|/ State=Normal/Leaving/Joining/Moving
-- Address      Load      Tokens Owns Host ID                              Rack
UN 172.28.70.11 15.59 MiB 256    ?    193a0520-e265-4a91-990d-58ea5fa564c0 rack1
DN 172.28.70.12 15.58 MiB 256    ?    a0bc269f-0e02-40e6-a450-c3d391739d75 rack1
DN 172.28.70.13 15.66 MiB 256    ?    26978b8d-df9d-4eb0-9ac3-4ac2afbb2d3d rack1

$ docker compose -f ring/compose.yml exec -T n1 cqlsh -e "CONSISTENCY ONE; SELECT event_id FROM gh.events_by_actor WHERE actor = 'github-actions[bot]' AND day = '2025-01-15' AND bucket IN (0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31) AND created_at >= '2025-01-15 15:00:00+0000' AND created_at < '2025-01-15 15:00:02+0000';"
Consistency level set to ONE.

 event_id
-------------
 45588038818
 45588039013
 45588038824
 45588038153
 45588039114
 45588038539
 45588038155
 45588038220
 45588038284
 45588038670
 45588038096
 45588038448
 45588038097
 45588038325
 45588038902
 45588038776
 45588038808
 45588039128
 45588039065
 45588038682
 45588038655

(21 rows)

$ docker compose -f ring/compose.yml exec -T n1 cqlsh -e "CONSISTENCY QUORUM; SELECT event_id FROM gh.events_by_actor WHERE actor = 'github-actions[bot]' AND day = '2025-01-15' AND bucket IN (0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31) AND created_at >= '2025-01-15 15:00:00+0000' AND created_at < '2025-01-15 15:00:02+0000';"
<stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 172.28.70.11:9042 datacenter1>: Unavailable('Error from server: code=1000 [Unavailable exception] message="Cannot achieve consistency level for cl QUORUM. Requires 2, alive 1" info={\'consistency\': \'QUORUM\', \'required_replicas\': 2, \'alive_replicas\': 1}')})
Consistency level set to QUORUM.

$ docker compose -f ring/compose.yml exec -T n1 cqlsh --request-timeout=90 -e "CREATE TABLE gh.cap_probe (pk int PRIMARY KEY);"
<stdin>:1:NoHostAvailable: ('Unable to complete the operation against any hosts', {<Host: 172.28.70.11:9042 datacenter1>: <Error from server: code=0000 [Server error] message="group [2069e630-f625-11f1-a176-fc8a35d48e31] raft operation [read_barrier] timed out, there is no raft quorum, total voters count 3, alive voters count 1, dead voters [26978b8d-df9d-4eb0-9ac3-4ac2afbb2d3d,a0bc269f-0e02-40e6-a450-c3d391739d75]">})

$ docker compose -f ring/compose.yml start n2 n3
$ docker compose -f ring/compose.yml exec -T n1 nodetool status
Datacenter: datacenter1
=======================
Status=Up/Down/eXcluded
|/ State=Normal/Leaving/Joining/Moving
-- Address      Load       Tokens Owns Host ID                              Rack
UN 172.28.70.11 311.42 KiB 256    ?    cc46b89b-2dc4-4e11-91af-753b30ef40f7 rack1
UN 172.28.70.12 367.47 KiB 256    ?    6c9a36fa-beff-4dff-b73a-402643166f65 rack1
UN 172.28.70.13 480.65 KiB 256    ?    366fca74-290a-4625-8815-26a51a451e4f rack1
```

With `n2` and `n3` stopped, only 1 of the 3 replicas (`n1`) remained alive. On the **data plane**, consistency is tunable per request: `CONSISTENCY ONE` requires 1 replica, so `n1` satisfied the read locally and returned all 21 rows immediately (prioritising availability); `CONSISTENCY QUORUM` requires `floor(3/2) + 1 = 2` replicas, so `n1` knew at once that only 1 replica was reachable and failed fast with `UnavailableException` (`Requires 2, alive 1`, prioritising consistency). On the **control plane**, schema changes (`CREATE TABLE`) are coordinated via Raft group 0, which is strictly **CP** and requires a strict majority (2 of 3 voters) to complete its `read_barrier`. Rather than failing immediately, `n1` waited for a second voter to recover until ScyllaDB's 60-second Raft timeout expired and rejected the DDL with `there is no raft quorum`. This demonstrates the core architectural split: a CP control plane sitting on top of a tunable-consistency data plane.

## Stress

```text
$ docker run --rm --network itsm-lab7_ring scylladb/cassandra-stress:3.21.1 write n=30000 cl=QUORUM -schema "replication(strategy=NetworkTopologyStrategy,replication_factor=3)" -rate threads=32 fixed=1000/s -node 172.28.70.11 -mode native cql3

Results:
Op rate                   :      986 op/s  [WRITE: 986 op/s]
Partition rate            :      986 pk/s  [WRITE: 986 pk/s]
Row rate                  :      986 row/s [WRITE: 986 row/s]
Latency mean              :    0.7 ms [WRITE: 0.7 ms]
Latency median            :    0.5 ms [WRITE: 0.5 ms]
Latency 95th percentile   :    0.9 ms [WRITE: 0.9 ms]
Latency 99th percentile   :    3.8 ms [WRITE: 3.8 ms]
Latency 99.9th percentile :   25.1 ms [WRITE: 25.1 ms]
Latency max               :   61.0 ms [WRITE: 61.0 ms]
```

On this machine (Docker Desktop on Windows with 3 ScyllaDB nodes sharing local CPU/disk), the median write took `0.5 ms` and `p99` was `3.8 ms`, while `p99.9` jumped to `25.1 ms` and `max` reached `61.0 ms` (16x `p99`). Those slowest few writes out of 30,000 waited for transient background events on the host and containers: OS/hypervisor CPU scheduling preemption across three `--overprovisioned 1` ScyllaDB reactors plus the stress JVM, periodic commitlog segment flushes (`commitlog_sync_period_in_ms: 10000`), and minor memtable/SSTable disk I/O stalls. Using `-rate fixed=1000/s` (open-loop pacing) eliminates **coordinated omission**: unlike the default closed-loop rate or `throttle=`, `fixed=` measures each write's latency from the moment it was *scheduled* to start rather than when a previous stall cleared, so stalls visibly inflate `p99`, `p99.9`, and `max` instead of silently hiding behind delayed requests. Finally, `cl=QUORUM` on `replication_factor = 3` requires the coordinator to dispatch every write to all 3 replicas and wait for acknowledgements from at least 2 of them before replying to the client, trading slightly higher tail latency (compared to `LOCAL_ONE`) for strong durability and overlap with `QUORUM` reads (`W + R = 2 + 2 > 3`).
