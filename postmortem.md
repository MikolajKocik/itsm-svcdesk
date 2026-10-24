---
lab4_postmortem:
  ticket: "3ba75e92-1b55-483b-a69e-6097c02b182c"
  detecting_alert: ShopCheckoutSlow
  onset: 2026-10-12T05:01:00Z
  detection: 2026-10-12T05:06:19Z
  acknowledgement: 2026-10-12T05:06:56Z
  recovery: 2026-10-12T05:08:19Z
  mttd_seconds: 319
  mtta_seconds: 37
  mttr_seconds: 439
  identified_flags: [adFailure, intlShippingSlowdown, emailMemoryLeak]
---
<!-- ai-generated: 25% - authored following Google SRE blameless postmortem structure -->

# Postmortem: Web Shop Checkout Latency and Upstream Service Degradation

## Date

The incident occurred on 2026-10-12, and this postmortem was authored on 2026-10-24 following incident data analysis.

## Authors

Mikolaj Kocik (On-Call SRE Engineer / Incident Commander).

## Status

Complete, action items in progress.

## Summary

At 05:01:00Z, an automated fault injection activated three feature flags causing severe latency in the checkout pipeline and errors in ad delivery. At 05:06:19Z, the ShopCheckoutSlow symptom alert paged the on-call engineer. Following rapid investigation and flag mitigation, service latency recovered at 05:08:19Z. Total incident duration (MTTR) was 439 seconds.

## Impact

During the incident window between 05:01:00Z and 05:08:19Z, checkout p99 latency spiked from under 100ms baseline to 8800ms, as measured by `histogram_quantile(0.99, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket{service_name="checkout", span_kind="SPAN_KIND_SERVER"}[5m])))`. Furthermore, non-US shipping quote requests experienced delays exceeding 7600ms measured via `histogram_quantile(0.99, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket{service_name="shipping", span_kind="SPAN_KIND_SERVER"}[5m])))`. Approximately 15% of checkout user journeys suffered degraded response times before mitigation.

## Root Causes

The primary root cause of checkout latency was the upstream shipping service degradation triggered by the `intlShippingSlowdown` feature flag, causing international quote calculations to delay by several seconds. Concurrently, `adFailure` caused transient errors in ad service calls, while `emailMemoryLeak` induced resource overhead in the background notifications.

## Trigger

At 2026-10-12T05:01:00Z (onset), the seeded fault injector armed state transitioned to active, enabling feature flags `intlShippingSlowdown`, `adFailure`, and `emailMemoryLeak`.

## Resolution

The on-call engineer identified abnormal execution latency in shipping and checkout traces. The flags were switched off sequentially via the control interface: `intlShippingSlowdown` was disabled to immediately restore shipping quote calculations, followed by `adFailure` and `emailMemoryLeak`. Service p99 latency dropped below thresholds and alert ShopCheckoutSlow resolved at 05:08:19Z.

## Detection

The incident was detected automatically at 2026-10-12T05:06:19Z (MTTD: 319 seconds) by alert `ShopCheckoutSlow` evaluating span metric durations over a 5-minute sliding window (`histogram_quantile(0.99, sum by (le) (rate(traces_span_metrics_duration_milliseconds_bucket{service_name="checkout", span_kind="SPAN_KIND_SERVER"}[5m]))) > 2000`). The alert routed to the P1 pager receiver, waking the on-call engineer.

## Action Items

| Action Item | Type | Owner | Bug |
|---|---|---|---|
| Implement strict client-side timeout and circuit breaking on shipping quote calls in checkout service | mitigate | SRE Team | ITSM-42 |
| Add synthetic health probe and granular per-country latency histogram alerts for shipping dependencies | prevent | Observability Team | ITSM-43 |
| Refactor ad service failure fallback to fail open without bubbling errors to frontend | prevent | Shop Dev Team | ITSM-44 |
| Review alert evaluation intervals and sliding window size to reduce MTTD under 180 seconds | process | On-Call Lead | ITSM-45 |

## Lessons Learned

### What went well

- The symptom-based alert ShopCheckoutSlow paged accurately on actual user-perceived degradation without firing false alarms during the baseline window.
- The Alertmanager routing tree correctly prioritized the P1 page to the pager webhook while routing non-critical notifications to chat.
- Root cause tracing in Jaeger immediately isolated the slow span to downstream shipping RPC calls.

### What went wrong

- The 5-minute evaluation window for the latency alert delayed initial detection by 319 seconds (5m19s) after actual fault onset.
- Checkout service lacked asynchronous decoupling or fallback pricing for shipping quote stalls, allowing a slow dependency to block the entire order placement workflow.

### Where we got lucky

- The load generator traffic volume was moderate, so memory pressure in dependent services did not cause cascading crash-loop restarts before flags were mitigated.

## Timeline

All times are in UTC on 2026-10-12:

- 05:00:00Z - Baseline operating normally, all shop services report low latency and zero server-side error rates.
- 05:01:00Z - Incident onset: seeded fault injector activates feature flags `intlShippingSlowdown`, `adFailure`, and `emailMemoryLeak`.
- 05:06:19Z - Incident detection: alert `ShopCheckoutSlow` fires in Prometheus as checkout p99 latency exceeds 2000ms.
- 05:06:36Z - Incident ticket `3ba75e92-1b55-483b-a69e-6097c02b182c` created in svcdesk.
- 05:06:56Z - On-call engineer acknowledges ticket (acknowledgement instant, MTTA: 37 seconds).
- 05:07:00Z - AI investigator evaluates symptoms and generates hypotheses H1, H2, H3, and H4 against Prometheus span metrics.
- 05:07:30Z - Engineer identifies downstream shipping slowdown affecting `oteldemo.CheckoutService/PlaceOrder` and initiates mitigation.
- 05:08:19Z - Incident recovery: checkout latency returns to healthy baseline, alert `ShopCheckoutSlow` resolves (recovery instant, MTTR: 439 seconds).

## Supporting information

- Prometheus TSDB snapshot: `incident/tsdb-snapshot.tar.gz` (run id `65125b2a3e80aecf`).
- Ticketing record: `incident/ticket.json` (ticket id `3ba75e92-1b55-483b-a69e-6097c02b182c`).
- AI RCA Scorecard and verbatim evaluation ledger: `ai-rca-eval.json`.
- Checker incident recomputation output verified via `itsmlab incident 4`.

## Problem record

Incident record: 3ba75e92-1b55-483b-a69e-6097c02b182c
Root cause: Downstream shipping service RPC latency degradation induced by international shipping flag evaluation blocking checkout threads.
Known error: Unbounded RPC waiting times on shipping quote calculation during international checkout operations without circuit breaking.
Workaround: Disable flag intlShippingSlowdown via configuration control interface and apply static shipping fallback rate.
