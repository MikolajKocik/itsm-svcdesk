<!-- ai-generated: 50% - Stretch 3 index-as-view transcript and explanation drafted with Gemini from ring output -->
# Secondary Index as a Materialized View (Stretch 3, D-23)

In ScyllaDB, a global secondary index is implemented under the hood as a **materialized view** named `<index_name>_index`. On a single-rack ring with replication factor 3, a tablets-enabled keyspace (`gh`) refuses materialized views and secondary indexes because it is not RF-rack-valid (`RF=3 vs. rack count=1`). Therefore, `stretch/index.cql` creates a vnodes keyspace `gh_vnodes` (`tablets = {'enabled': false}`), duplicates `events_by_repo` with the exact same columns and primary key `((repo, day, bucket), created_at, event_id)`, and creates a secondary index `events_by_repo_actor_idx` on the `actor` column.

## `system_schema.views` before applying `stretch/index.cql`

```text
$ docker compose -f ring/compose.yml exec -T n1 cqlsh -e "SELECT keyspace_name, view_name, base_table_name FROM system_schema.views;"

 keyspace_name | view_name | base_table_name
---------------+-----------+-----------------


(0 rows)
```

## `system_schema.views` after applying `stretch/index.cql`

```text
$ docker compose -f ring/compose.yml exec -T n1 cqlsh -e "SELECT keyspace_name, view_name, base_table_name FROM system_schema.views;"

 keyspace_name | view_name                      | base_table_name
---------------+--------------------------------+-----------------
     gh_vnodes | events_by_repo_actor_idx_index |  events_by_repo

(1 rows)
```

## Schema of the backing materialized view (`events_by_repo_actor_idx_index`)

```text
$ docker compose -f ring/compose.yml exec -T n1 cqlsh -e "SELECT column_name, kind, position, type FROM system_schema.columns WHERE keyspace_name = 'gh_vnodes' AND table_name = 'events_by_repo_actor_idx_index';"

 column_name | kind          | position | type
-------------+---------------+----------+-----------
       actor | partition_key |        0 |      text
      bucket |    clustering |        3 |       int
  created_at |    clustering |        4 | timestamp
         day |    clustering |        2 |      date
    event_id |    clustering |        5 |      text
   idx_token |    clustering |        0 |    bigint
        repo |    clustering |        1 |      text

(7 rows)
```

## Operational implication for the `actor` column

Inspecting `system_schema.columns` proves that creating `events_by_repo_actor_idx` on `actor` generates a hidden table partitioned solely by **`actor`** (`kind = partition_key, position = 0`), with the base table's token (`idx_token`) and primary key columns `(repo, day, bucket, created_at, event_id)` demoted to clustering keys. Even though the base table `events_by_repo` is safely bucketed by `(repo, day, bucket)` (`B = 4`) and stays well below the 1,000-row partition threshold, indexing `actor` reintroduces the exact hot-partition anti-pattern inside the backing view: every event for `github-actions[bot]` (10,792 rows in the practice slice, up to 12,000 in D-05) lands in a single unbucketed partition of `events_by_repo_actor_idx_index`, causing the database to convict the hidden view in `system.large_partitions` upon flush.
