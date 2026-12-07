# Findings: `data\raw\OpenStack`

Milestone 2 report from run `20261207T105454Z-e41a` (`python -m logpulse detect`). Every number comes from code; every anomaly links to real log lines.

## Summary

Parsed 207,820 lines from 4 file(s) (format: openstack; parse rate 100.0%), from 2017-05-14 19:39:01.445000 to 2017-05-17 12:02:35.320000, across 3 service(s): nova-compute, nova-api, nova-scheduler. Levels: INFO 204,506, WARN 3,118, ERROR 194, FATAL 2. Key events: 196 errors, 3,118 warnings, 6,253 slow requests. 8 anomalies confirmed (0 need human review). Most affected: nova-compute (8). Earliest signal: A-0001 in nova-compute at 2017-05-14 21:00:00: p95_latency_ms 2.976e+04 vs baseline 2.106e+04 (z 8.3).

## How the Log Analysis Agent decides

- **Normal** = baseline, the quietest 35 % of the timeline: 2017-05-16 13:30:00 → 2017-05-17 12:10:00.
- **Windows** of 600 s per service. Four window detectors vote: D1 robust z-score (≥ 3.5 and beyond the baseline's 99.5th percentile) on error rate, volume, latency p95, 5xx and resources · D2 message types never seen in the baseline · D3 unusual mix of known message types (PCA) · D4 outlier (IsolationForest).
- **Sessions** (all events of one VM instance or HDFS block): D1 on its slowest operation and error count, D2, D3, and D5, a model of normal event order that flags events it does not expect.
- **An anomaly needs ≥ 2 detectors to agree, or D1 alone with z ≥ 6.0.** Volume spikes where nothing else moves and that last one window are labelled normal (S5). Fewer than 3 evidence lines → *needs human review*.

## What the agent did (from the run trace)

| step | ms | output |
|---|---|---|
| ingest | 7099 | {"files": 4, "formats": {"skipped": 1, "openstack": 3}, "events": 207820, "parse_rate": 1.0, "templates": 59} |
| windows_and_baseline | 398.6 | {"window_s": 600.0, "n_windows": 557, "baseline_start": "2017-05-16 13:30:00", "baseline_end": "2017-05-17 12:10:00", "n_sessions": 2069} |
| window_detectors_D1_D4 | 911.3 | {"D1": 26, "D2": 0, "D3": 1, "D4": 10} |
| session_detectors_D1_D2_D3_D5 | 197.5 | {"n_sessions": 2069, "baseline_sessions": 1314, "gapped_sessions": 1, "fired": {"D1": 5, "D2": 0, "D3": 2, "D5": 3}, "anomalies": 5} |
| fusion_spikes_evidence | 35.6 | {"confirmed": 8, "normal_spikes": 0} |
| findings | 4.7 | {"anomalies": 8} |


## Detector activity

- Window votes: {"D1": 26, "D2": 0, "D3": 1, "D4": 10} of 557 service-windows.
- Sessions: 2,069 (1,314 start in the baseline; 1 span a collection gap and are judged on D1 only). Votes: {"D1": 5, "D2": 0, "D3": 2, "D5": 3}.
- Confirmed anomalies: **8** (3 window, 5 session); normal spikes: 0.

## All confirmed anomalies

| id | scope | service | start | detectors | severity | strongest signal | review |
|---|---|---|---|---|---|---|---|
| A-0001 | window | nova-compute | 2017-05-14 21:00:00 | D1 | medium | p95_latency_ms 2.976e+04 vs baseline 2.106e+04 (z 8.3) | no |
| A-0002 | session | nova-compute | 2017-05-14 21:07:37 | D1 | high | max_latency_ms 4.281e+04 vs baseline 2.054e+04 (z 21.7) | no |
| A-0003 | session | nova-compute | 2017-05-14 21:08:40 | D1 | medium | max_latency_ms 3.032e+04 vs baseline 2.054e+04 (z 9.5) | no |
| A-0004 | window | nova-compute | 2017-05-14 21:40:00 | D1 | high | p95_latency_ms 3.165e+04 vs baseline 2.106e+04 (z 10.1) | no |
| A-0005 | session | nova-compute | 2017-05-14 21:42:42 | D1 | high | max_latency_ms 5.159e+04 vs baseline 2.054e+04 (z 30.2) | no |
| A-0006 | session | nova-compute | 2017-05-14 21:44:37 | D1 | medium | max_latency_ms 2.761e+04 vs baseline 2.054e+04 (z 6.9) | no |
| A-0007 | session | nova-compute | 2017-05-14 21:46:48 | D1 | high | max_latency_ms 3.212e+04 vs baseline 2.054e+04 (z 11.3) | no |
| A-0008 | window | nova-compute | 2017-05-16 16:30:00 | D1, D4 | medium | error_rate 0.0375 vs baseline 0 (z 3.8) | no |


## Top anomalies with evidence

### A-0005 · high · nova-compute · 2017-05-14 21:42:42 → 2017-05-14 21:43:56

Session: `a445709b-6ad0-40ec-8860-bec60b6ca0c2`

- **D1**: max_latency_ms 5.159e+04 vs baseline 2.054e+04 (z 30.2)

Evidence (file:line):

```text
openstack_abnormal.log:16633  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.319 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Attempting claim: memory 2048 MB, disk 20 GB,
openstack_abnormal.log:16634  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.320 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Total memory: 64172 MB, used: 512.00 MB
openstack_abnormal.log:16635  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.321 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] memory limit: 96258.00 MB, free: 95746.00 MB
openstack_abnormal.log:16728  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:33.762 2931 INFO nova.compute.manager [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Took 50.72 seconds to spawn the instance on 
openstack_abnormal.log:16731  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:33.901 2931 INFO nova.compute.manager [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Took 51.59 seconds to build instance.
openstack_abnormal.log:16785  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:56.880 2931 INFO nova.compute.manager [-] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] VM Stopped (Lifecycle Event)
```

### A-0002 · high · nova-compute · 2017-05-14 21:07:37 → 2017-05-14 21:08:42

Session: `544fd51c-4edc-4780-baae-ba1d80a0acfc`

- **D1**: max_latency_ms 4.281e+04 vs baseline 2.054e+04 (z 21.7)

Evidence (file:line):

```text
openstack_abnormal.log:11901  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.102 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Attempting claim: memory 2048 MB, disk 20 GB,
openstack_abnormal.log:11902  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.103 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Total memory: 64172 MB, used: 512.00 MB
openstack_abnormal.log:11903  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.103 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] memory limit: 96258.00 MB, free: 95746.00 MB
openstack_abnormal.log:11980  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:19.736 2931 INFO nova.compute.manager [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Took 41.81 seconds to spawn the instance on 
openstack_abnormal.log:11983  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:19.900 2931 INFO nova.compute.manager [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Took 42.81 seconds to build instance.
openstack_abnormal.log:12035  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:42.508 2931 INFO nova.compute.manager [-] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] VM Stopped (Lifecycle Event)
```

### A-0008 · medium · nova-compute · 2017-05-16 16:30:00 → 2017-05-16 16:40:00

- **D1**: error_rate 0.0375 vs baseline 0 (z 3.8)
- **D4**: isolation-forest outlier; top features: error_rate, T42, T56

Evidence (file:line):

```text
openstack_normal2.log:10142  nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Error during ComputeManager._run_image_cache_manager_pass
openstack_normal2.log:10143  nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task Traceback (most recent call last):
openstack_normal2.log:10144  nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task   File "/usr/lib/python2.7/dist-packages/oslo_service/periodic_task.py", line 220, in run_periodic_tasks
openstack_normal2.log:10145  nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task     task(self, context)
openstack_normal2.log:10146  nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task   File "/usr/lib/python2.7/dist-packages/nova/compute/manager.py", line 6743, in _run_image_cache_manager_pass
openstack_normal2.log:10147  nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task     self.driver.manage_image_cache(context, filtered_instances)
```

### A-0007 · high · nova-compute · 2017-05-14 21:46:48 → 2017-05-14 21:47:43

Session: `1643649d-2f42-4303-bfcd-7798baec19f9`

- **D1**: max_latency_ms 3.212e+04 vs baseline 2.054e+04 (z 11.3)

Evidence (file:line):

```text
openstack_abnormal.log:17164  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.622 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Attempting claim: memory 2048 MB, disk 20 GB,
openstack_abnormal.log:17165  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.624 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Total memory: 64172 MB, used: 512.00 MB
openstack_abnormal.log:17166  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.624 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] memory limit: 96258.00 MB, free: 95746.00 MB
openstack_abnormal.log:17234  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:20.593 2931 INFO nova.compute.manager [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Took 31.27 seconds to spawn the instance on 
openstack_abnormal.log:17237  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:20.726 2931 INFO nova.compute.manager [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Took 32.12 seconds to build instance.
openstack_abnormal.log:17281  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:43.028 2931 INFO nova.compute.manager [-] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] VM Stopped (Lifecycle Event)
```

### A-0004 · high · nova-compute · 2017-05-14 21:40:00 → 2017-05-14 21:50:00

- **D1**: p95_latency_ms 3.165e+04 vs baseline 2.106e+04 (z 10.1)

Evidence (file:line):

```text
openstack_abnormal.log:16728  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:33.762 2931 INFO nova.compute.manager [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Took 50.72 seconds to spawn the instance on 
openstack_abnormal.log:16731  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:33.901 2931 INFO nova.compute.manager [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Took 51.59 seconds to build instance.
openstack_abnormal.log:16935  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:45:04.509 2931 INFO nova.compute.manager [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Took 26.69 seconds to spawn the instance on 
openstack_abnormal.log:16938  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:45:04.641 2931 INFO nova.compute.manager [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Took 27.61 seconds to build instance.
openstack_abnormal.log:17234  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:20.593 2931 INFO nova.compute.manager [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Took 31.27 seconds to spawn the instance on 
openstack_abnormal.log:17237  nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:20.726 2931 INFO nova.compute.manager [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Took 32.12 seconds to build instance.
```

### A-0003 · medium · nova-compute · 2017-05-14 21:08:40 → 2017-05-14 21:09:33

Session: `ae651dff-c7ad-43d6-ac96-bbcd820ccca8`

- **D1**: max_latency_ms 3.032e+04 vs baseline 2.054e+04 (z 9.5)

Evidence (file:line):

```text
openstack_abnormal.log:12024  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.907 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Attempting claim: memory 2048 MB, disk 20 GB,
openstack_abnormal.log:12025  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.908 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Total memory: 64172 MB, used: 512.00 MB
openstack_abnormal.log:12026  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.908 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] memory limit: 96258.00 MB, free: 95746.00 MB
openstack_abnormal.log:12086  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:09:11.081 2931 INFO nova.compute.manager [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Took 29.46 seconds to spawn the instance on 
openstack_abnormal.log:12089  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:09:11.213 2931 INFO nova.compute.manager [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Took 30.32 seconds to build instance.
openstack_abnormal.log:12138  nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:09:33.816 2931 INFO nova.compute.manager [-] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] VM Stopped (Lifecycle Event)
```

## Early-warning signals

The first confirmed anomaly of each service in the timeline, i.e. the earliest point where its behaviour left the baseline:

| service | first anomaly | at | signal | detectors |
|---|---|---|---|---|
| nova-compute | A-0001 | 2017-05-14 21:00:00 | p95_latency_ms 2.976e+04 vs baseline 2.106e+04 (z 8.3) | D1 |


## Affected services

| service | anomalies | first | last |
|---|---|---|---|
| nova-compute | 8 | 2017-05-14 21:00:00 | 2017-05-16 16:30:00 |


## Volume spikes classified as normal (S5)

_none_

## Inputs for Day 2 (correlation and prediction)

- Keys that link events across services: 90,406 request ids, 2,069 instance ids, 0 block ids.
- Services with confirmed anomalies: nova-compute.
- Metrics present for trends: p95_latency_ms, ram_pct, disk_pct, vcpu_pct.

## Charts

![anomalies_timeline.png](charts/anomalies_timeline.png)
![signals_with_anomalies.png](charts/signals_with_anomalies.png)
