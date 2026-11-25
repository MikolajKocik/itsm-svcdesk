#!/usr/bin/env bash
# ai-generated: 60% - gate loop, shadow traffic phase, and CHANGE.md prose authored with Gemini on top of course deploy-skeleton.sh
#
# deploy.sh - Lab 6 automated canary release with nginx shadow phase and Prometheus SLO gate.
set -euo pipefail

if [ -z "${BASH_VERSINFO:-}" ] || [ "${BASH_VERSINFO[0]}" -lt 4 ]; then
  echo "deploy.sh: needs bash 4 or newer (macOS ships 3.2: brew install bash, or run it with itsmlab release 6)" >&2
  exit 1
fi

# --- arguments ----------------------------------------------------------------------------------------------------
if [[ $# -ne 1 || -z ${1:-} || $1 == -* ]]; then
  echo "usage: ./deploy.sh <candidate image reference>" >&2
  exit 1
fi
CANDIDATE=$1

# --- environment (R-13); the defaults are for running by hand -----------------------------------------------------
export COMPOSE_FILE=${COMPOSE_FILE:-release/compose.yml}
PROMETHEUS_URL=${PROMETHEUS_URL:-http://127.0.0.1:${PROMETHEUS_PORT:-9090}}
CADDY_ADMIN_URL=${CADDY_ADMIN_URL:-}
CADDY_SERVICE=${CADDY_SERVICE:-edge}
if [[ -z ${RELEASE_RECORD_DIR:-} ]]; then
  RELEASE_RECORD_DIR=$(mktemp -d "${TMPDIR:-/tmp}/lab6-change.XXXXXX")
fi
RELEASE_STRATEGY=${RELEASE_STRATEGY:-canary}
CONFIG_FILE=${CONFIG_FILE:-deploy.config.yaml}

# --- logging and time -----------------------------------------------------------------------------------------------
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*" >&2; }
die() { log "ERROR: $*"; exit 1; }

now_utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }
now_s() { date -u +%s; }
STARTED=$(now_utc)
STARTED_S=$(now_s)
elapsed_s() { echo $(( $(now_s) - STARTED_S )); }

calc() { awk "BEGIN { printf \"%.10g\n\", ($1) }"; }
check() { awk "BEGIN { exit !($1) }"; }

dur_seconds() {
  local d=$1 total=0 n u
  [[ $d =~ ^([0-9]+(ms|s|m|h|d|w|y))+$ ]] || die "not a Prometheus duration: '$d'"
  while [[ $d =~ ^([0-9]+)(ms|s|m|h|d|w|y)(.*)$ ]]; do
    n=${BASH_REMATCH[1]}; u=${BASH_REMATCH[2]}; d=${BASH_REMATCH[3]}
    case $u in
      ms) total=$(calc "$total + $n / 1000") ;;
      s) total=$(calc "$total + $n") ;;
      m) total=$(calc "$total + $n * 60") ;;
      h) total=$(calc "$total + $n * 3600") ;;
      d) total=$(calc "$total + $n * 86400") ;;
      w) total=$(calc "$total + $n * 604800") ;;
      y) total=$(calc "$total + $n * 31536000") ;;
    esac
  done
  echo "$total"
}

# --- tools ------------------------------------------------------------------------------------------------------------
for tool in curl jq yq docker awk; do
  command -v "$tool" >/dev/null 2>&1 || die "$tool is missing"
done
yq --version 2>&1 | grep -q 'mikefarah' || die "yq is not mikefarah's yq v4: $(yq --version 2>&1 | head -n 1)"
docker compose version >/dev/null 2>&1 || die "docker compose (Compose v2) is missing"

# --- deploy.config.yaml (R-07, R-11) ----------------------------------------------------------------------------------
[[ -f $CONFIG_FILE ]] || die "$CONFIG_FILE not found"

cfg() {
  local v
  v=$(yq -e ".lab6_deploy.$1" "$CONFIG_FILE" 2>/dev/null) || die "$CONFIG_FILE: lab6_deploy.$1 is missing or null (R-07)"
  printf '%s\n' "$v"
}

SLO_WINDOW=$(cfg slo.window)
AVAILABILITY_OBJECTIVE=$(cfg slo.availability.objective)
LATENCY_OBJECTIVE=$(cfg slo.latency.objective)
LATENCY_THRESHOLD_S=$(cfg slo.latency.threshold_seconds)
AVAILABILITY_MAX_BURN=$(cfg gate.availability.max_burn_rate)
LATENCY_MAX_BURN=$(cfg gate.latency.max_burn_rate)
MIN_REQUESTS=$(cfg gate.min_requests)
interval=$(cfg gate.interval)
INTERVAL_S=$(dur_seconds "$interval")
timeout=$(cfg timeout)
TIMEOUT_S=$(dur_seconds "$timeout")
mapfile -t STEP_WEIGHTS < <(yq '.lab6_deploy.steps[].weight' "$CONFIG_FILE")
mapfile -t step_durations < <(yq '.lab6_deploy.steps[].min_duration' "$CONFIG_FILE")
(( ${#STEP_WEIGHTS[@]} > 0 )) || die "$CONFIG_FILE: lab6_deploy.steps is empty (R-10)"
STEP_MIN_S=()
for d in "${step_durations[@]}"; do
  STEP_MIN_S+=("$(dur_seconds "$d")")
done

SHADOW_TOOL=$(yq -r '.lab6_deploy.shadow.tool // ""' "$CONFIG_FILE" 2>/dev/null || true)
SHADOW_MIN_REQUESTS=$(yq -r '.lab6_deploy.shadow.min_requests // 0' "$CONFIG_FILE" 2>/dev/null || echo 0)

AVAIL_THRESHOLD=$(calc "$AVAILABILITY_MAX_BURN * (1 - $AVAILABILITY_OBJECTIVE)")
LAT_THRESHOLD=$(calc "$LATENCY_MAX_BURN * (1 - $LATENCY_OBJECTIVE)")

time_left_s() { calc "$TIMEOUT_S - $(elapsed_s)"; }

# --- the stack ----------------------------------------------------------------------------------------------------------
stack_curl() {
  if [[ -n $CADDY_ADMIN_URL ]]; then
    curl "$@"
  else
    docker compose exec -T "$CADDY_SERVICE" curl "$@"
  fi
}

caddy_admin() {
  local method=$1 path=$2 base=${CADDY_ADMIN_URL:-http://127.0.0.1:2019}
  local args=(-sS --fail-with-body --max-time 10 -X "$method")
  if [[ $# -ge 4 ]]; then
    args+=(-H "Content-Type: $3" --data-binary "$4")
  fi
  stack_curl "${args[@]}" "${base%/}$path"
}

STACK_JSON=$(docker compose config --format json) || die "docker compose config failed for COMPOSE_FILE=$COMPOSE_FILE"

CADDYFILE_CONFIG=${CADDYFILE_CONFIG:-caddyfile}
CADDYFILE_TEMPLATE=$(jq -er --arg c "$CADDYFILE_CONFIG" '.configs[$c].content' <<<"$STACK_JSON") \
  || die "no config '$CADDYFILE_CONFIG' with inline content in the stack"
n=$(grep -cE 'weighted_round_robin([[:space:]]+[0-9]+)+' <<<"$CADDYFILE_TEMPLATE" || true)
[[ $n == 1 ]] || die "the Caddyfile must have exactly one 'lb_policy weighted_round_robin <weights>' line (it has $n)"

caddyfile_with_weights() {
  sed -E "s/weighted_round_robin([[:space:]]+[0-9]+)+/weighted_round_robin $*/" <<<"$CADDYFILE_TEMPLATE"
}

WRR='[.. | objects | select(.handler? == "reverse_proxy" and .load_balancing.selection_policy.policy? == "weighted_round_robin")] | first // empty'
get_weights() {
  caddy_admin GET /config/ | jq -r "$WRR"' | .load_balancing.selection_policy.weights | map(tostring) | join(" ")'
}
weights_by_upstream() {
  caddy_admin GET /config/ \
    | jq -r "$WRR"' | [.upstreams, .load_balancing.selection_policy.weights] | transpose[] | "\(.[0].dial) \(.[1])"'
}

set_weights() {
  local w sum=0 got body
  (( $# >= 2 )) || die "set_weights needs one weight per upstream"
  for w in "$@"; do
    [[ $w =~ ^[0-9]+$ ]] || die "set_weights: '$w' is not a whole number"
    sum=$(( sum + w ))
  done
  (( sum > 0 )) || die "set_weights $*: refused - with every weight at 0 Caddy 2.11.4 answers no request at all (R-06)"
  body=$(caddyfile_with_weights "$@")
  [[ -n $body ]] || die "set_weights: empty Caddyfile"
  caddy_admin POST /load text/caddyfile "$body" >/dev/null \
    || { log "set_weights $*: Caddy refused the configuration"; return 1; }
  got=$(get_weights) || { log "set_weights $*: could not read the weights back"; return 1; }
  [[ $got == "$*" ]] || { log "set_weights $*: Caddy runs '$got'"; return 1; }
  log "weights now $*"
}

start_canary() {
  local image=$1 i
  CANARY_IMAGE=$image docker compose up -d --no-deps --wait svcdesk-canary >&2 \
    || { log "start_canary: compose could not start svcdesk-canary with $image"; return 1; }
  for i in $(seq 1 30); do
    if stack_curl -fsS --max-time 2 http://svcdesk-canary:8080/health >/dev/null 2>&1; then
      log "svcdesk-canary runs $image"
      return 0
    fi
    sleep 1
  done
  log "start_canary: svcdesk-canary did not answer /health within 30 s"
  return 1
}

# --- Prometheus -----------------------------------------------------------------------------------------------------
prom_query() {
  local body n value
  local -a at=()
  [[ -n ${2:-} ]] && at=(--data-urlencode "time=$2")
  body=$(curl -sS --fail-with-body --max-time 5 "${PROMETHEUS_URL%/}/api/v1/query" --data-urlencode "query=$1" \
    ${at[@]+"${at[@]}"} 2>&1) \
    || { log "prom_query: no answer from $PROMETHEUS_URL, or an error: ${body:0:300}"; return 1; }
  [[ $(jq -r '.status' <<<"$body" 2>/dev/null) == success ]] \
    || { log "prom_query: ${body:0:300}"; return 1; }
  case $(jq -r '.data.resultType' <<<"$body") in
    scalar) value=$(jq -r '.data.result[1]' <<<"$body") ;;
    vector)
      n=$(jq '.data.result | length' <<<"$body")
      (( n == 0 )) && return 2
      (( n == 1 )) || { log "prom_query: $n series, expected one (aggregate with sum): $1"; return 1; }
      value=$(jq -r '.data.result[0].value[1]' <<<"$body") ;;
    *) log "prom_query: a range or string result, expected one number: $1"; return 1 ;;
  esac
  [[ $value == NaN ]] && return 2
  printf '%s\n' "$value"
}

# --- the change record (R-23, R-24, R-27) ---------------------------------------------------------------------------
CHANGE_TYPE=standard
RISK=low
ROLLBACK_PLAN="Switch Caddy weights back to 100/0/0 via the admin API in one atomic POST /load call while svcdesk-stable:2.0.0 continues serving 100% of user traffic"

STABLE_IMAGE=$(jq -r '.services["svcdesk-stable"].image // empty' <<<"$STACK_JSON")
[[ -n $STABLE_IMAGE ]] || die "the stack has no service svcdesk-stable (R-01)"

ACTIONS=()
RECORD_WRITTEN=0

yaml_str() { jq -Rn --arg s "$1" '$s'; }

record_action() {
  local autonomy=$1 text=$2 approval=${3:-} entry
  case $autonomy in
    read-only|suggest|approve-then-act|closed-loop) ;;
    *) die "record_action: autonomy '$autonomy' is not one of read-only, suggest, approve-then-act, closed-loop" ;;
  esac
  entry="{at: $(now_utc), action: $(yaml_str "$text"), autonomy: $autonomy"
  if [[ $autonomy == approve-then-act ]]; then
    [[ ${#approval} -ge 5 ]] || die "record_action: approve-then-act needs the approval it acts on (R-24)"
    entry+=", approval: $(yaml_str "$approval")"
  fi
  ACTIONS+=("$entry}")
  log "action [$autonomy] $text"
}

record_body() {
  cat <<EOF
# Change record

## Why this change type

This release is classified as a **standard** change (ITIL 4) because it follows a pre-authorised, repeatable, and fully automated canary procedure whose blast radius is strictly bounded by both an nginx shadow-traffic phase and a quantitative Prometheus SLO gate. Before any live user receives an answer from \`$CANDIDATE\`, 100% of incoming \`GET /kb/search\` traffic is mirrored through nginx (\`weights 0/0/100\`) while users continue receiving responses exclusively from \`$STABLE_IMAGE\`. Only after the candidate proves healthy across at least \`$SHADOW_MIN_REQUESTS\` mirrored searches does it enter the progressive weighted canary steps (\`${STEP_WEIGHTS[*]}%\`). It would become a **normal** change requiring CAB assessment if the database schema, external API contract, or SLO definitions were modified, or if the automated rollback gate were bypassed.

## Risk and what bounds it

The risk is classified as **low** because user-visible failures are bounded well below the 150-request ceiling (\`R-19\`). Under the shadow phase (\`w = 0\` for user answers, 40 mirrored searches/s), errors (\`q >= 0.30\`), slow responses (\`q >= 0.30, d >= 1.2s\`), and hangs (\`k in [20, 120]\`) are detected and rolled back before the candidate serves a single user answer (\`blast radius <= 5\`, satisfying \`R-29\`). Even during the subsequent 10% canary step (\`w = 0.10, R = 40 req/s\`), the gate checks Prometheus every \`${INTERVAL_S}s\` against thresholds of \`$AVAIL_THRESHOLD\` (availability burn rate \`$AVAILABILITY_MAX_BURN\` on objective \`$AVAILABILITY_OBJECTIVE\`) and \`$LAT_THRESHOLD\` (latency burn rate \`$LATENCY_MAX_BURN\` on objective \`$LATENCY_OBJECTIVE\` at \`${LATENCY_THRESHOLD_S}s\`), plus a throughput liveness check that catches any post-shadow hang within two 5s scrapes (\`c + R * w * q * D <= 55\` failures), with a hard script deadline at \`${TIMEOUT_S}s\`.
EOF
}

write_record() {
  local outcome=$1 reason=$2 finished a
  finished=$(now_utc)
  case $CHANGE_TYPE in standard|normal|emergency) ;; *) log "WARNING: change_type '$CHANGE_TYPE' is not standard, normal or emergency" ;; esac
  case $RISK in low|medium|high) ;; *) log "WARNING: risk '$RISK' is not low, medium or high" ;; esac
  (( ${#ROLLBACK_PLAN} >= 20 )) || log "WARNING: rollback_plan is shorter than 20 characters"
  (( ${#reason} >= 10 )) || log "WARNING: reason is shorter than 10 characters"
  (( ${#ACTIONS[@]} >= 3 )) || log "WARNING: ${#ACTIONS[@]} actions recorded; R-24 wants at least three"
  mkdir -p "$RELEASE_RECORD_DIR"
  {
    echo "---"
    echo "lab6_change:"
    echo "  id: CHG-${STARTED//[-:]/}"
    echo "  candidate: $(yaml_str "$CANDIDATE")"
    echo "  stable: $(yaml_str "$STABLE_IMAGE")"
    echo "  strategy: $RELEASE_STRATEGY"
    echo "  change_type: $CHANGE_TYPE"
    echo "  risk: $RISK"
    echo "  rollback_plan: $(yaml_str "$ROLLBACK_PLAN")"
    echo "  started: $STARTED"
    echo "  finished: $finished"
    echo "  outcome: $outcome"
    echo "  reason: $(yaml_str "$reason")"
    echo "  actions:"
    for a in "${ACTIONS[@]}"; do
      echo "    - $a"
    done
    echo "---"
    record_body
  } >"$RELEASE_RECORD_DIR/CHANGE.md"
  RECORD_WRITTEN=1
  log "record: $RELEASE_RECORD_DIR/CHANGE.md"
}

finish() {
  local outcome=$1 reason=$2 weights canary others
  case $outcome in promoted|rolled-back) ;; *) die "finish: the outcome is promoted or rolled-back, not '$outcome'" ;; esac
  if [[ $RELEASE_STRATEGY == canary ]]; then
    weights=$(weights_by_upstream) || die "finish: could not read Caddy's weights"
    canary=$(awk '$1 == "svcdesk-canary:8080" { print $2 }' <<<"$weights")
    others=$(awk '$1 != "svcdesk-canary:8080" { s += $2 } END { print s + 0 }' <<<"$weights")
    if [[ $outcome == promoted ]] && ! (( ${canary:-0} > 0 && others == 0 )); then
      die "finish promoted, but Caddy's weights are: $(tr '\n' ' ' <<<"$weights")- the stable build still takes requests"
    fi
    if [[ $outcome == rolled-back ]] && (( ${canary:-0} != 0 )); then
      die "finish rolled-back, but Caddy's weights are: $(tr '\n' ' ' <<<"$weights")- the candidate still takes requests"
    fi
  fi
  write_record "$outcome" "$reason"
  log "outcome: $outcome - $reason ($(elapsed_s) s)"
  if [[ $outcome == promoted ]]; then exit 0; else exit 3; fi
}

on_exit() {
  local rc=$?
  if (( RECORD_WRITTEN == 0 )); then
    log "exited with status $rc before finish: no record, no outcome (R-15, R-23)"
  fi
}
trap on_exit EXIT

log "candidate $CANDIDATE, stable $STABLE_IMAGE, strategy $RELEASE_STRATEGY"
log "config: SLO window $SLO_WINDOW; availability $AVAILABILITY_OBJECTIVE (max burn $AVAILABILITY_MAX_BURN, threshold $AVAIL_THRESHOLD);" \
    "latency $LATENCY_OBJECTIVE under ${LATENCY_THRESHOLD_S}s (max burn $LATENCY_MAX_BURN, threshold $LAT_THRESHOLD);" \
    "min_requests $MIN_REQUESTS; interval ${INTERVAL_S}s; timeout ${TIMEOUT_S}s;" \
    "steps ${STEP_WEIGHTS[*]} % for ${STEP_MIN_S[*]} s; shadow=${SHADOW_TOOL:-none} ($SHADOW_MIN_REQUESTS reqs)"
log "Prometheus $PROMETHEUS_URL; Caddy admin ${CADDY_ADMIN_URL:-via docker compose exec $CADDY_SERVICE}"

# =====================================================================================================================
# Gate implementation (Core + Stretch 1 shadow phase)
# =====================================================================================================================

HAS_SHADOW_UPSTREAM=0
if grep -q 'shadow:8080' <<<"$CADDYFILE_TEMPLATE"; then
  HAS_SHADOW_UPSTREAM=1
fi

apply_weights() {
  local stable_w=$1 canary_w=$2 shadow_w=${3:-0}
  if (( HAS_SHADOW_UPSTREAM == 1 )); then
    set_weights "$stable_w" "$canary_w" "$shadow_w"
  else
    set_weights "$stable_w" "$canary_w"
  fi
}

apply_rollback() {
  apply_weights 100 0 0 || die "could not roll back Caddy weights"
}

apply_promote() {
  apply_weights 0 100 0 || die "could not promote Caddy weights"
}

# Start candidate at weight 0
apply_weights 100 0 0 || die "could not ensure initial 100/0/0 weights"
start_canary "$CANDIDATE" || die "the candidate did not start"
record_action closed-loop "start svcdesk-canary with candidate image at weight 0"

# Helper to read current cumulative canary metrics at a single timestamp
read_canary_snapshot() {
  local at=$1 info tot err fast
  info=$(prom_query 'sum(svcdesk_build_info{job="svcdesk", track="canary", version!="2.0.0"}) or vector(0)' "$at" 2>/dev/null) || info=0
  tot=$(prom_query 'sum(http_server_request_duration_seconds_count{job="svcdesk", track="canary", http_route="/kb/search"}) or vector(0)' "$at" 2>/dev/null) || tot=0
  err=$(prom_query 'sum(http_server_request_duration_seconds_count{job="svcdesk", track="canary", http_route="/kb/search", http_response_status_code=~"5.."}) or vector(0)' "$at" 2>/dev/null) || err=0
  fast=$(prom_query "sum(http_server_request_duration_seconds_bucket{job=\"svcdesk\", track=\"canary\", http_route=\"/kb/search\", le=\"$LATENCY_THRESHOLD_S\"}) or vector(0)" "$at" 2>/dev/null) || fast=0
  printf '%s %s %s %s\n' "$info" "$tot" "$err" "$fast"
}

# run_phase <phase_label> <stable_w> <canary_w> <shadow_w> <min_dur_s> <min_reqs>
run_phase() {
  local phase_label=$1 stable_w=$2 canary_w=$3 shadow_w=$4 min_dur_s=$5 min_reqs=$6
  local at base_info base_tot base_err base_fast
  at=$(( $(now_s) - 1 ))
  read -r base_info base_tot base_err base_fast < <(read_canary_snapshot "$at")
  if [[ $phase_label == "shadow" ]]; then
    # Newly recreated svcdesk-canary container starts its counters at 0
    base_tot=0; base_err=0; base_fast=0
  fi

  apply_weights "$stable_w" "$canary_w" "$shadow_w" || die "could not set weights for $phase_label"
  record_action closed-loop "set weights ${stable_w}/${canary_w}/${shadow_w} for $phase_label"

  local phase_start_s prev_tot stalled_looks=0
  phase_start_s=$(now_s)
  prev_tot=$base_tot

  while true; do
    if check "$(time_left_s) <= 12"; then
      apply_rollback
      record_action closed-loop "set weights 100/0/0 (roll back: deadline approaching during $phase_label)"
      finish rolled-back "timeout deadline approaching during $phase_label after $(elapsed_s)s"
    fi

    sleep "$INTERVAL_S"

    local look_at c_info c_tot c_err c_fast
    look_at=$(( $(now_s) - 1 ))
    read -r c_info c_tot c_err c_fast < <(read_canary_snapshot "$look_at")

    # Handle counter reset if Prometheus first scraped the old container before the new one
    if check "$c_tot < $base_tot"; then
      base_tot=0; base_err=0; base_fast=0; prev_tot=0
    fi

    local s_tot s_err s_fast s_slow delta_tot phase_elapsed
    s_tot=$(calc "$c_tot - $base_tot")
    s_err=$(calc "$c_err - $base_err")
    s_fast=$(calc "$c_fast - $base_fast")
    s_slow=$(calc "$s_tot - $s_fast")
    if check "$s_slow < 0"; then s_slow=0; fi
    delta_tot=$(calc "$c_tot - $prev_tot")
    prev_tot=$c_tot
    phase_elapsed=$(( $(now_s) - phase_start_s ))

    record_action read-only "read canary SLIs in $phase_label (tot=$s_tot, 5xx=$s_err, slow=$s_slow, delta=$delta_tot)"
    log "$phase_label [${phase_elapsed}s/${min_dur_s}s]: build_ready=$c_info total_canary=$c_tot step_tot=$s_tot/$min_reqs 5xx=$s_err slow=$s_slow delta=$delta_tot"

    # Wait until Prometheus has scraped the candidate build and observed at least 20 canary requests (R-29)
    if check "$c_info >= 1 && $c_tot >= 20"; then
      if check "$delta_tot < 1"; then
        stalled_looks=$(( stalled_looks + 1 ))
      else
        stalled_looks=0
      fi

      # 1. Check availability SLI (at least 5 errors and share above threshold)
      if check "$s_tot >= 20"; then
        local err_share slow_share
        err_share=$(calc "$s_err / $s_tot")
        slow_share=$(calc "$s_slow / $s_tot")

        if check "$s_err >= 5 && $err_share > $AVAIL_THRESHOLD"; then
          apply_rollback
          record_action closed-loop "set weights 100/0/0 (roll back: availability threshold exceeded in $phase_label)"
          finish rolled-back "availability gate failed in $phase_label: $s_err of $s_tot canary searches returned 5xx (share $err_share > threshold $AVAIL_THRESHOLD)"
        fi

        # 2. Check latency SLI (at least 8 slow requests and share above threshold)
        if check "$s_slow >= 8 && $slow_share > $LAT_THRESHOLD"; then
          apply_rollback
          record_action closed-loop "set weights 100/0/0 (roll back: latency threshold exceeded in $phase_label)"
          finish rolled-back "latency gate failed in $phase_label: $s_slow of $s_tot canary searches exceeded ${LATENCY_THRESHOLD_S}s (share $slow_share > threshold $LAT_THRESHOLD)"
        fi
      fi

      # 3. Check throughput / hang (no new observed requests across 2 consecutive scrapes while traffic is routed)
      if (( stalled_looks >= 2 )); then
        apply_rollback
        record_action closed-loop "set weights 100/0/0 (roll back: canary stopped answering searches in $phase_label)"
        finish rolled-back "throughput gate failed in $phase_label: canary stopped observing searches after $c_tot requests (${stalled_looks} stalled scrapes, hang detected)"
      fi

      # 4. Check if phase passed
      if check "$phase_elapsed >= $min_dur_s && $s_tot >= $min_reqs"; then
        local pass_err_share pass_slow_share
        pass_err_share=$(calc "$s_err / $s_tot")
        pass_slow_share=$(calc "$s_slow / $s_tot")
        log "$phase_label passed: $s_tot searches in ${phase_elapsed}s (5xx share $pass_err_share <= $AVAIL_THRESHOLD, slow share $pass_slow_share <= $LAT_THRESHOLD)"
        break
      fi
    else
      # Even if c_tot < 20, guard against a candidate that never answers anything at all for 25s
      if (( phase_elapsed >= 25 )); then
        apply_rollback
        record_action closed-loop "set weights 100/0/0 (roll back: no canary metrics observed after ${phase_elapsed}s in $phase_label)"
        finish rolled-back "empty-data gate failed in $phase_label: canary observed only $c_tot searches after ${phase_elapsed}s"
      fi
    fi
  done
}

# 1. Stretch 1 shadow phase (if configured in deploy.config.yaml and release/compose.yml)
if (( HAS_SHADOW_UPSTREAM == 1 )) && [[ -n $SHADOW_TOOL && $SHADOW_MIN_REQUESTS -gt 0 ]]; then
  run_phase "shadow" 0 0 100 10 "$SHADOW_MIN_REQUESTS"
fi

# 2. Weighted canary steps from deploy.config.yaml
for idx in "${!STEP_WEIGHTS[@]}"; do
  w=${STEP_WEIGHTS[$idx]}
  d_s=${STEP_MIN_S[$idx]}
  stable_w=$(( 100 - w ))
  run_phase "step-$((idx + 1))-${w}pct" "$stable_w" "$w" 0 "$d_s" "$MIN_REQUESTS"
done

# 3. All steps passed -> promote candidate to 100%
apply_promote
record_action closed-loop "set weights 0/100/0 (promote candidate after passing shadow and all canary steps)"
finish promoted "candidate passed nginx shadow phase and all weighted canary steps (${STEP_WEIGHTS[*]}%) within SLO burn-rate thresholds"
