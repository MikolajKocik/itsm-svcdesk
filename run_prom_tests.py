import os
import subprocess
import json

alert_yml = """
groups:
  - name: test
    rules:
      - alert: KbSearchErrorsBurnFast
        expr: |
          sum(rate(http_server_request_duration_seconds_count{job="svcdesk", http_route="/kb/search", http_response_status_code=~"5.."}[1h]))
            /
          sum(rate(http_server_request_duration_seconds_count{job="svcdesk", http_route="/kb/search"}[1h]))
            > 14.4 * (1 - 0.99)
          and
          sum(rate(http_server_request_duration_seconds_count{job="svcdesk", http_route="/kb/search", http_response_status_code=~"5.."}[5m]))
            /
          sum(rate(http_server_request_duration_seconds_count{job="svcdesk", http_route="/kb/search"}[5m]))
            > 14.4 * (1 - 0.99)
        labels:
          service: svcdesk
          slo: availability
          severity: P1
        annotations:
          summary: "Fast burn on availability"

      - alert: KbSearchErrorsBurnSlow
        expr: |
          sum(rate(http_server_request_duration_seconds_count{job="svcdesk", http_route="/kb/search", http_response_status_code=~"5.."}[6h]))
            /
          sum(rate(http_server_request_duration_seconds_count{job="svcdesk", http_route="/kb/search"}[6h]))
            > 6 * (1 - 0.99)
          and
          sum(rate(http_server_request_duration_seconds_count{job="svcdesk", http_route="/kb/search", http_response_status_code=~"5.."}[30m]))
            /
          sum(rate(http_server_request_duration_seconds_count{job="svcdesk", http_route="/kb/search"}[30m]))
            > 6 * (1 - 0.99)
        labels:
          service: svcdesk
          slo: availability
          severity: P2
        annotations:
          summary: "Slow burn on availability"
"""

test_yml_template = """
rule_files:
  - alerts_test_tmp.yml

evaluation_interval: 1m

tests:
  - interval: 1m
    input_series:
      - series: 'http_server_request_duration_seconds_count{job="svcdesk", instance="svcdesk:8080", http_request_method="GET", http_route="/kb/search", http_response_status_code="200"}'
        values: '{good_values}'
      - series: 'http_server_request_duration_seconds_count{job="svcdesk", instance="svcdesk:8080", http_request_method="GET", http_route="/kb/search", http_response_status_code="502"}'
        values: '{bad_values}'
    alert_rule_test:
      - eval_time: {eval_time1}m
        alertname: {alertname}
        exp_alerts: []
      - eval_time: {eval_time2}m
        alertname: {alertname}
        exp_alerts:
          - exp_labels:
              service: svcdesk
              slo: availability
              severity: {severity}
            exp_annotations:
              summary: "{summary}"
"""

with open("prometheus/alerts_test_tmp.yml", "w") as f:
    f.write(alert_yml)

# BurnFast: L=1h. 0 until t0=70m. Then 2B (28.8%) for L+30m (90m).
good_v = '0+600x70 42427+427x90'
bad_v = '0x70 173+173x90'
with open("prometheus/alerts_test_run_fast.yml", "w") as f:
    f.write(test_fast)

print("Run tests for Fast")
"""
