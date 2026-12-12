-- ai-generated: 40% - query-first ScyllaDB schema drafted with Gemini against DATA-SPEC.md D-03..D-11
CREATE KEYSPACE IF NOT EXISTS gh
  WITH replication = {'class': 'NetworkTopologyStrategy', 'replication_factor': 3};

-- B = 4 buckets: at D-05 bound (1,500 events/repo), ~375 rows/bucket (std dev ~17), well below 1,000.
CREATE TABLE IF NOT EXISTS gh.events_by_repo (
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

-- B = 32 buckets: at D-05 bound (12,000 events/actor), ~375 rows/bucket (std dev ~19), well below 1,000.
CREATE TABLE IF NOT EXISTS gh.events_by_actor (
  actor text,
  day date,
  bucket int,
  created_at timestamp,
  event_id text,
  type text,
  repo text,
  org text,
  PRIMARY KEY ((actor, day, bucket), created_at, event_id)
) WITH CLUSTERING ORDER BY (created_at DESC, event_id ASC);

-- At most 4 lifecycle phases per ticket (created, acknowledged, resolved, closed); no bucket needed.
CREATE TABLE IF NOT EXISTS gh.events_by_ticket (
  ticket_id text,
  at timestamp,
  phase text,
  priority text,
  state text,
  day date,
  PRIMARY KEY ((ticket_id), at, phase)
) WITH CLUSTERING ORDER BY (at ASC, phase ASC);
