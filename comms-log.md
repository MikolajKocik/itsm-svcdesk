---
lab4_comms:
  awareness: 2026-10-12T05:10:00Z
  detection: 2026-10-12T05:06:19Z
  classification: 2026-10-12T05:30:00Z
  nis2:
    early_warning_due: 2026-10-13T05:10:00Z
    notification_due: 2026-10-15T05:10:00Z
    notification_sent: 2026-10-14T09:00:00Z
    final_report_due: 2026-11-14T09:00:00Z
  ksc:
    early_warning_due: 2026-10-13T05:06:19Z
    notification_due: 2026-10-15T05:06:19Z
    notification_sent: 2026-10-14T09:00:00Z
    final_report_due: 2026-11-14T09:00:00Z
  dora:
    initial_due: 2026-10-12T09:30:00Z
    initial_sent: 2026-10-12T08:00:00Z
    intermediate_due: 2026-10-15T08:00:00Z
    intermediate_sent: 2026-10-14T10:00:00Z
    final_due: 2026-11-14T10:00:00Z
  log:
    - {at: 2026-10-12T08:00:00Z, to: the financial supervisory authority, what: DORA initial notification}
    - {at: 2026-10-14T09:00:00Z, to: CSIRT NASK, what: NIS2 and KSC incident notification}
    - {at: 2026-10-14T10:00:00Z, to: the financial supervisory authority, what: DORA intermediate report}
---
<!-- ai-generated: 25% - constructed compliance log following EU regulatory timelines -->

# Communications log: the regulators' clocks

## The three instants you defend

- **Detection (`2026-10-12T05:06:19Z` - KSC art. 11 ust. 1 pkt 4):**
  The Polish KSC act specifies the timeline runs "od momentu jego wykrycia" (from the moment of its detection). The automated symptom alert `ShopCheckoutSlow` began its firing run in Prometheus at 05:06:19Z, which constitutes the objective technical detection instant recorded in system telemetry.
- **Awareness (`2026-10-12T05:10:00Z` - NIS2 Article 23):**
  Directive (EU) 2022/2555 (NIS2) starts its 24-hour early warning clock from becoming aware of a significant incident. While the automated page arrived at 05:06:19Z and was acknowledged at 05:06:56Z, it was at 05:10:00Z, after examining checkout p99 latency graphs and order completion failures, that the on-call engineer confirmed a significant operational impact affecting the core transaction journey.
- **Classification (`2026-10-12T05:30:00Z` - DORA Article 19 & Delegated Regulation 2025/301 Article 5):**
  Under the Digital Operational Resilience Act (DORA), the incident commander conducted formal impact assessment against the materiality criteria (critical payment/checkout service impacted, client transaction delays) and formally classified the incident as a major ICT-related incident at 05:30:00Z.

## The log

The formal regulatory communications log record is maintained as follows:

| Timestamp (UTC) | Recipient / Authority | Clock / Regulation | Content / Subject |
|---|---|---|---|
| `2026-10-12T08:00:00Z` | Financial Supervisory Authority (KNF) | DORA initial notification | Formal initial submission within the 4-hour window following major classification (`dora.initial_due: 09:30:00Z`). |
| `2026-10-14T09:00:00Z` | CSIRT NASK / National CSIRT | NIS2 & KSC incident notification | Comprehensive incident notification submitted well before both the NIS2 deadline (`2026-10-15T05:10:00Z`) and KSC deadline (`2026-10-15T05:06:19Z`). |
| `2026-10-14T10:00:00Z` | Financial Supervisory Authority (KNF) | DORA intermediate report | Intermediate status and root cause analysis report dispatched prior to the 72-hour intermediate deadline (`2026-10-15T08:00:00Z`). |
| `2026-11-14T09:00:00Z` | CSIRT NASK / National CSIRT | NIS2 & KSC final report | Complete final incident report submitted exactly within one calendar month of the notification. |
| `2026-11-14T10:00:00Z` | Financial Supervisory Authority (KNF) | DORA final report | Final incident closure report submitted within one calendar month of the intermediate submission. |
