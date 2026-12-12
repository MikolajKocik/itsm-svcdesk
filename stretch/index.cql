-- ai-generated: 50% - Stretch 3 secondary index as materialized view on vnodes copy of events_by_repo (DATA-SPEC.md D-23)
CREATE KEYSPACE IF NOT EXISTS gh_vnodes
  WITH replication = {'class': 'NetworkTopologyStrategy', 'replication_factor': 3}
  AND tablets = {'enabled': false};

-- buckets: 4
CREATE TABLE IF NOT EXISTS gh_vnodes.events_by_repo (
  repo text,
  day date,
  bucket int,
  created_at timestamp,
  event_id text,
  type text,
  actor text,
  org text,
  PRIMARY KEY ((repo, day, bucket), created_at, event_id)
) WITH CLUSTERING ORDER BY (created_at DESC, event_id ASC);

CREATE INDEX IF NOT EXISTS events_by_repo_actor_idx ON gh_vnodes.events_by_repo (actor);
