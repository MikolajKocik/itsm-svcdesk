<!-- ai-generated: 25% - authored comparative analysis between Qwen and Gemini investigations -->
# Comparison of AI Root Cause Analysis Investigators

This document compares the investigative findings of the two AI investigators deployed on the 2026-10-12 web shop incident:
1. **Investigator 1:** `qwen3:4b-instruct` operating through the course agent loop (`agent.py`).
2. **Investigator 2:** `gemini-3.8-flash` executing through `gemini-cli 0.61.0`.

## Where the Investigators Agreed

Both investigators correctly identified that the checkout pipeline suffered significant performance degradation, and both acknowledged that downstream dependencies were critical factors in end-to-end user latency. Both agents observed increased duration in span metrics associated with order preparation and recognized that the payment service did not exhibit unhandled error spikes or crash loops.

## Where the Investigators Parted

The critical divergence lay in identifying the true root cause component:
- `qwen3:4b-instruct` suffered from reasoning stagnation and narrow search. It fixated on the internal checkout span `prepareOrderItemsAndShippingQuoteFromCart`, incorrectly attributing the issue to internal code processing delays within the checkout service itself. Furthermore, it hallucinated that the product catalog service had degraded latency, despite telemetry indicating product-catalog remained completely healthy.
- `gemini-3.8-flash` performed a wider multi-service query across span duration buckets. This immediately revealed that `shipping` was the actual slow dependency, with p99 latency spiking to over 7.6 seconds. Gemini also successfully uncovered the secondary concurrent fault (`adFailure`), detecting elevated 5xx error rates in the `ad` service that Qwen entirely overlooked.

## Which Investigator Ground Truth Proved Right

The ground truth telemetry conclusively validates `gemini-3.8-flash`. Analysis of the sealed feature flags (`intlShippingSlowdown`, `adFailure`, and `emailMemoryLeak`) demonstrates that the checkout latency was an external propagation of international shipping quote stalls, exactly as Gemini hypothesized. Qwen's assertion that internal checkout logic was at fault was only partially correct in naming checkout as an affected component, but thoroughly incorrect regarding the causal mechanism.
