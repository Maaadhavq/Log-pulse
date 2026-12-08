# LogPulse Root Cause Analysis & Prevention Report (OPENSTACK)

- **Generated (UTC):** `2026-12-08 10:10:29 UTC`
- **Source Mode:** `logpulse_incidents`
- **Anomalous Units / Entities Analyzed:** `8`
- **Correlated Incidents:** `3`
- **Unknown / Insufficient Evidence:** `0`

---

## 1. Consolidated Prevention & Mitigation Plan

| Priority | Measure | Target Component | Incidents | Blocks | Category |
| :--- | :--- | :--- | ---: | ---: | :--- |
| **IMMEDIATE** | Relieve Hypervisor / Image-Cache Bottlenecks Causing Slow VM Spawns (`PREV_OS_HYPERVISOR_LATENCY_TUNING`) | `nova.compute.claims, nova.compute.manager, nova.virt.libvirt.imagecache` | 2 | 7 | `capacity_and_performance` |
| **IMMEDIATE** | Resolve ComputeManager / Libvirt Driver Errors & Periodic Task Failures (`PREV_OS_COMPUTE_SERVICE_RECOVERY`) | `oslo_service.periodic_task` | 1 | 1 | `reliability` |

### 1.1 [IMMEDIATE] Relieve Hypervisor / Image-Cache Bottlenecks Causing Slow VM Spawns
- **Target Component:** `nova.compute.claims, nova.compute.manager, nova.virt.libvirt.imagecache`
- **Action:** Pre-warm Glance base images on compute hosts, inspect concurrent `nova-compute` build slots (`max_concurrent_builds`), and check host disk/CPU I/O wait during image creation and VM spawn. [RCA Finding: Triggered by OPENSTACK_EXTREME_LATENCY across 2 incident(s) (I-001, I-002).]
- **Verification:** Confirm VM spawn/build duration returns below training baseline (~20s median, <30s p99.5).

### 1.2 [IMMEDIATE] Resolve ComputeManager / Libvirt Driver Errors & Periodic Task Failures
- **Target Component:** `oslo_service.periodic_task`
- **Action:** Inspect `nova-compute` / `libvirtd` / `oslo_service` tracebacks on the affected hypervisor, verify storage-attach and RabbitMQ RPC responsiveness, and restart unhealthy compute worker threads if stuck. [RCA Finding: Triggered by OPENSTACK_COMPUTE_ERROR_TIMEOUT across 1 incident(s) (I-003).]
- **Verification:** Confirm zero `ERROR` tracebacks or hypervisor timeout events in `nova-compute` logs.

---

## 2. Incident Root Cause Investigations

### 2.1 I-001 — Abnormal VM Spawn / Build Latency Above Baseline

- **Confidence:** `HIGH` (`0.95`) | **Risk:** `HIGH`
- **Unit / Entity ID(s):** `A-0001, 544fd51c-4edc-4780-baae-ba1d80a0acfc, ae651dff-c7ad-43d6-ac96-bbcd820ccca8`
- **Time Span:** `2017-05-14T21:00:00` → `2017-05-14T21:10:00` (duration: `600.0s`)
- **Components / Services:** `nova.compute.claims, nova.compute.manager, nova.virt.libvirt.imagecache`
- **Endpoints / IPs:** `N/A`
- **Event Sequence:** `OTHER -> SPAWN_TIMING -> BUILD_TIMING -> SLOW_SPAWN -> SLOW_BUILD`
- **Correlation:** 

> [I-001] Primary Root Cause: Abnormal VM Spawn / Build Latency Above Baseline (confidence=HIGH, score=0.95). Units=3, Events=30, Matched Rules=1. Matched 3 VM timing event(s) (max observed=42.81s) exceeding normal hypervisor spawn/build baseline. Unit(s): A-0001, 544fd51c-4edc-4780-baae-ba1d80a0acfc, ae651dff-c7ad-43d6-ac96-bbcd820ccca8.

**Matched Domain Investigation Rules:**
- `OPENSTACK_EXTREME_LATENCY` (**OpenStack extreme VM spawn/build latency**): Matched 3 VM timing event(s) (max observed=42.81s) exceeding normal hypervisor spawn/build baseline.

**Ranked Root Cause Candidates:**

| Rank | Candidate | Confidence | Score | Explanation |
| ---: | :--- | :--- | ---: | :--- |
| #1 | Abnormal VM Spawn / Build Latency Above Baseline | HIGH | 0.95 | Matched 3 VM timing event(s) (max observed=42.81s) exceeding normal hypervisor spawn/build baseline. Unit(s): A-0001, 544fd51c-4edc-4780-baae-ba1d80a0acfc, ae651dff-c7ad-43d6-ac96-bbcd820ccca8. |

**Recommended Prevention Measures (Incident-Specific):**
- **[IMMEDIATE] Relieve Hypervisor / Image-Cache Bottlenecks Causing Slow VM Spawns:** Pre-warm Glance base images on compute hosts, inspect concurrent `nova-compute` build slots (`max_concurrent_builds`), and check host disk/CPU I/O wait during image creation and VM spawn. [RCA Finding: Rule `OPENSTACK_EXTREME_LATENCY` matched 3 event(s) on A-0001, 544fd51c-4edc-4780-baae-ba1d80a0acfc, ae651dff-c7ad-43d6-ac96-bbcd820ccca8. Observed in `openstack_abnormal.log:11980`: "nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:19.736 2931 INFO nova.compute.manager [req-d6143bd4-9784-4e95-a...".] *(Verify: Confirm VM spawn/build duration returns below training baseline (~20s median, <30s p99.5).)*

**Preserved Original Log Evidence:**

```text
[openstack_abnormal.log:10950] 2017-05-14T21:00:30.347000 | WARN | nova.virt.libvirt.imagecache | [T21] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:00:30.347 2931 WARNING nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Unknown base file: /var/lib/nova/instances/_base/a489c868f0c37da93b76227c91bb03908ac0e742
[openstack_abnormal.log:10976] 2017-05-14T21:00:47.662000 | WARN | nova.compute.manager | [T4] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:00:47.662 2931 WARNING nova.compute.manager [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] While synchronizing instance power states, found 1 instances in the database and 0 instances on the hypervisor.
[openstack_abnormal.log:11296] 2017-05-14T21:03:05.962000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:03:05.962 2931 INFO nova.compute.manager [req-9b3eb55f-3008-48e4-875c-a04de37dc0f5 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: f15c5e04-169c-4484-8041-c4d4d86a7d2b] Took 21.19 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:11300] 2017-05-14T21:03:06.117000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:03:06.117 2931 INFO nova.compute.manager [req-9b3eb55f-3008-48e4-875c-a04de37dc0f5 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: f15c5e04-169c-4484-8041-c4d4d86a7d2b] Took 21.95 seconds to build instance.
[openstack_abnormal.log:11492] 2017-05-14T21:04:28.854000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:04:28.854 2931 INFO nova.compute.manager [req-733cf700-78d9-40a4-8234-913e9cf277eb 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 9c06017f-fd04-47f4-9c83-7bf35b6d5e9b] Took 21.13 seconds to build instance.
[openstack_abnormal.log:11777] 2017-05-14T21:06:35.010000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:06:35.010 2931 INFO nova.compute.manager [req-1248a858-d5ef-4713-9283-eceb80fd7626 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 95bcbad0-0f31-4cfe-a4cb-c41a24c03d87] Took 21.77 seconds to build instance.
[openstack_abnormal.log:11901] 2017-05-14T21:07:37.102000 | INFO | nova.compute.claims | [T24] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.102 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
[openstack_abnormal.log:11902] 2017-05-14T21:07:37.103000 | INFO | nova.compute.claims | [T25] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.103 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Total memory: 64172 MB, used: 512.00 MB
[openstack_abnormal.log:11903] 2017-05-14T21:07:37.103000 | INFO | nova.compute.claims | [T26] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.103 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] memory limit: 96258.00 MB, free: 95746.00 MB
[openstack_abnormal.log:11904] 2017-05-14T21:07:37.104000 | INFO | nova.compute.claims | [T27] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.104 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Total disk: 15 GB, used: 0.00 GB
[openstack_abnormal.log:11905] 2017-05-14T21:07:37.105000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.105 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] disk limit not specified, defaulting to unlimited
[openstack_abnormal.log:11906] 2017-05-14T21:07:37.105000 | INFO | nova.compute.claims | [T29] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.105 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Total vcpu: 16 VCPU, used: 0.00 VCPU
[openstack_abnormal.log:11907] 2017-05-14T21:07:37.106000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:07:37.106 2931 INFO nova.compute.claims [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] vcpu limit not specified, defaulting to unlimited
[openstack_abnormal.log:11980] 2017-05-14T21:08:19.736000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:19.736 2931 INFO nova.compute.manager [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Took 41.81 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:11980] 2017-05-14T21:08:19.736000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:19.736 2931 INFO nova.compute.manager [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Took 41.81 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:11983] 2017-05-14T21:08:19.900000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:19.900 2931 INFO nova.compute.manager [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Took 42.81 seconds to build instance.
[openstack_abnormal.log:11983] 2017-05-14T21:08:19.900000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:19.900 2931 INFO nova.compute.manager [req-d6143bd4-9784-4e95-a0c8-83fba00530b6 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] Took 42.81 seconds to build instance.
[openstack_abnormal.log:12024] 2017-05-14T21:08:40.907000 | INFO | nova.compute.claims | [T24] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.907 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
[openstack_abnormal.log:12025] 2017-05-14T21:08:40.908000 | INFO | nova.compute.claims | [T25] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.908 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Total memory: 64172 MB, used: 512.00 MB
[openstack_abnormal.log:12026] 2017-05-14T21:08:40.908000 | INFO | nova.compute.claims | [T26] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.908 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] memory limit: 96258.00 MB, free: 95746.00 MB
[openstack_abnormal.log:12027] 2017-05-14T21:08:40.909000 | INFO | nova.compute.claims | [T27] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.909 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Total disk: 15 GB, used: 0.00 GB
[openstack_abnormal.log:12028] 2017-05-14T21:08:40.909000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.909 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] disk limit not specified, defaulting to unlimited
[openstack_abnormal.log:12029] 2017-05-14T21:08:40.910000 | INFO | nova.compute.claims | [T29] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.910 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Total vcpu: 16 VCPU, used: 0.00 VCPU
[openstack_abnormal.log:12030] 2017-05-14T21:08:40.910000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:40.910 2931 INFO nova.compute.claims [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] vcpu limit not specified, defaulting to unlimited
[openstack_abnormal.log:12035] 2017-05-14T21:08:42.508000 | INFO | nova.compute.manager | [T3] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:08:42.508 2931 INFO nova.compute.manager [-] [instance: 544fd51c-4edc-4780-baae-ba1d80a0acfc] VM Stopped (Lifecycle Event)
[openstack_abnormal.log:12086] 2017-05-14T21:09:11.081000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:09:11.081 2931 INFO nova.compute.manager [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Took 29.46 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:12086] 2017-05-14T21:09:11.081000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:09:11.081 2931 INFO nova.compute.manager [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Took 29.46 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:12089] 2017-05-14T21:09:11.213000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:09:11.213 2931 INFO nova.compute.manager [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Took 30.32 seconds to build instance.
[openstack_abnormal.log:12089] 2017-05-14T21:09:11.213000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:09:11.213 2931 INFO nova.compute.manager [req-16d20912-7091-4f34-98c5-c48af9cfb809 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] Took 30.32 seconds to build instance.
[openstack_abnormal.log:12138] 2017-05-14T21:09:33.816000 | INFO | nova.compute.manager | [T3] nova-compute.log.2017-05-14_21:27:09 2017-05-14 21:09:33.816 2931 INFO nova.compute.manager [-] [instance: ae651dff-c7ad-43d6-ac96-bbcd820ccca8] VM Stopped (Lifecycle Event)
```

### 2.2 I-002 — Abnormal VM Spawn / Build Latency Above Baseline

- **Confidence:** `HIGH` (`0.95`) | **Risk:** `HIGH`
- **Unit / Entity ID(s):** `A-0004, a445709b-6ad0-40ec-8860-bec60b6ca0c2, d7d68893-c44f-4e7c-8d4b-0e7801d62776, 1643649d-2f42-4303-bfcd-7798baec19f9`
- **Time Span:** `2017-05-14T21:40:00` → `2017-05-14T21:50:00` (duration: `600.0s`)
- **Components / Services:** `nova.compute.claims, nova.compute.manager, nova.virt.libvirt.imagecache`
- **Endpoints / IPs:** `N/A`
- **Event Sequence:** `OTHER -> SLOW_SPAWN -> SLOW_BUILD -> SPAWN_TIMING -> BUILD_TIMING`
- **Correlation:** 

> [I-002] Primary Root Cause: Abnormal VM Spawn / Build Latency Above Baseline (confidence=HIGH, score=0.95). Units=4, Events=40, Matched Rules=1. Matched 4 VM timing event(s) (max observed=51.59s) exceeding normal hypervisor spawn/build baseline. Unit(s): A-0004, a445709b-6ad0-40ec-8860-bec60b6ca0c2, d7d68893-c44f-4e7c-8d4b-0e7801d62776, 1643649d-2f42-4303-bfcd-7798baec19f9.

**Matched Domain Investigation Rules:**
- `OPENSTACK_EXTREME_LATENCY` (**OpenStack extreme VM spawn/build latency**): Matched 4 VM timing event(s) (max observed=51.59s) exceeding normal hypervisor spawn/build baseline.

**Ranked Root Cause Candidates:**

| Rank | Candidate | Confidence | Score | Explanation |
| ---: | :--- | :--- | ---: | :--- |
| #1 | Abnormal VM Spawn / Build Latency Above Baseline | HIGH | 0.95 | Matched 4 VM timing event(s) (max observed=51.59s) exceeding normal hypervisor spawn/build baseline. Unit(s): A-0004, a445709b-6ad0-40ec-8860-bec60b6ca0c2, d7d68893-c44f-4e7c-8d4b-0e7801d62776, 1643649d-2f42-4303-bfcd-7798baec19f9. |

**Recommended Prevention Measures (Incident-Specific):**
- **[IMMEDIATE] Relieve Hypervisor / Image-Cache Bottlenecks Causing Slow VM Spawns:** Pre-warm Glance base images on compute hosts, inspect concurrent `nova-compute` build slots (`max_concurrent_builds`), and check host disk/CPU I/O wait during image creation and VM spawn. [RCA Finding: Rule `OPENSTACK_EXTREME_LATENCY` matched 4 event(s) on A-0004, a445709b-6ad0-40ec-8860-bec60b6ca0c2, d7d68893-c44f-4e7c-8d4b-0e7801d62776. Observed in `openstack_abnormal.log:16728`: "nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:33.762 2931 INFO nova.compute.manager [req-5b5b0c22-ccce-41fc-8...".] *(Verify: Confirm VM spawn/build duration returns below training baseline (~20s median, <30s p99.5).)*

**Preserved Original Log Evidence:**

```text
[openstack_abnormal.log:16331] 2017-05-14T21:40:30.275000 | WARN | nova.virt.libvirt.imagecache | [T21] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:40:30.275 2931 WARNING nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Unknown base file: /var/lib/nova/instances/_base/a489c868f0c37da93b76227c91bb03908ac0e742
[openstack_abnormal.log:16334] 2017-05-14T21:40:35.303000 | WARN | nova.virt.libvirt.imagecache | [T21] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:40:35.303 2931 WARNING nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Unknown base file: /var/lib/nova/instances/_base/a489c868f0c37da93b76227c91bb03908ac0e742
[openstack_abnormal.log:16424] 2017-05-14T21:41:10.363000 | WARN | nova.virt.libvirt.imagecache | [T21] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:41:10.363 2931 WARNING nova.virt.libvirt.imagecache [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Unknown base file: /var/lib/nova/instances/_base/a489c868f0c37da93b76227c91bb03908ac0e742
[openstack_abnormal.log:16633] 2017-05-14T21:42:42.319000 | INFO | nova.compute.claims | [T24] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.319 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
[openstack_abnormal.log:16634] 2017-05-14T21:42:42.320000 | INFO | nova.compute.claims | [T25] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.320 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Total memory: 64172 MB, used: 512.00 MB
[openstack_abnormal.log:16635] 2017-05-14T21:42:42.321000 | INFO | nova.compute.claims | [T26] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.321 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] memory limit: 96258.00 MB, free: 95746.00 MB
[openstack_abnormal.log:16636] 2017-05-14T21:42:42.322000 | INFO | nova.compute.claims | [T27] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.322 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Total disk: 15 GB, used: 0.00 GB
[openstack_abnormal.log:16637] 2017-05-14T21:42:42.324000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.324 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] disk limit not specified, defaulting to unlimited
[openstack_abnormal.log:16638] 2017-05-14T21:42:42.324000 | INFO | nova.compute.claims | [T29] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.324 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Total vcpu: 16 VCPU, used: 0.00 VCPU
[openstack_abnormal.log:16639] 2017-05-14T21:42:42.325000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:42:42.325 2931 INFO nova.compute.claims [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] vcpu limit not specified, defaulting to unlimited
[openstack_abnormal.log:16728] 2017-05-14T21:43:33.762000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:33.762 2931 INFO nova.compute.manager [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Took 50.72 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:16728] 2017-05-14T21:43:33.762000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:33.762 2931 INFO nova.compute.manager [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Took 50.72 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:16731] 2017-05-14T21:43:33.901000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:33.901 2931 INFO nova.compute.manager [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Took 51.59 seconds to build instance.
[openstack_abnormal.log:16731] 2017-05-14T21:43:33.901000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:33.901 2931 INFO nova.compute.manager [req-5b5b0c22-ccce-41fc-8438-ceb520b5a8c2 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] Took 51.59 seconds to build instance.
[openstack_abnormal.log:16785] 2017-05-14T21:43:56.880000 | INFO | nova.compute.manager | [T3] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:43:56.880 2931 INFO nova.compute.manager [-] [instance: a445709b-6ad0-40ec-8860-bec60b6ca0c2] VM Stopped (Lifecycle Event)
[openstack_abnormal.log:16875] 2017-05-14T21:44:37.040000 | INFO | nova.compute.claims | [T24] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:44:37.040 2931 INFO nova.compute.claims [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
[openstack_abnormal.log:16876] 2017-05-14T21:44:37.041000 | INFO | nova.compute.claims | [T25] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:44:37.041 2931 INFO nova.compute.claims [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Total memory: 64172 MB, used: 512.00 MB
[openstack_abnormal.log:16877] 2017-05-14T21:44:37.042000 | INFO | nova.compute.claims | [T26] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:44:37.042 2931 INFO nova.compute.claims [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] memory limit: 96258.00 MB, free: 95746.00 MB
[openstack_abnormal.log:16878] 2017-05-14T21:44:37.043000 | INFO | nova.compute.claims | [T27] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:44:37.043 2931 INFO nova.compute.claims [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Total disk: 15 GB, used: 0.00 GB
[openstack_abnormal.log:16879] 2017-05-14T21:44:37.044000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:44:37.044 2931 INFO nova.compute.claims [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] disk limit not specified, defaulting to unlimited
[openstack_abnormal.log:16880] 2017-05-14T21:44:37.044000 | INFO | nova.compute.claims | [T29] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:44:37.044 2931 INFO nova.compute.claims [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Total vcpu: 16 VCPU, used: 0.00 VCPU
[openstack_abnormal.log:16881] 2017-05-14T21:44:37.045000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:44:37.045 2931 INFO nova.compute.claims [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] vcpu limit not specified, defaulting to unlimited
[openstack_abnormal.log:16935] 2017-05-14T21:45:04.509000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:45:04.509 2931 INFO nova.compute.manager [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Took 26.69 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:16935] 2017-05-14T21:45:04.509000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:45:04.509 2931 INFO nova.compute.manager [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Took 26.69 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:16938] 2017-05-14T21:45:04.641000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:45:04.641 2931 INFO nova.compute.manager [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Took 27.61 seconds to build instance.
[openstack_abnormal.log:16938] 2017-05-14T21:45:04.641000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:45:04.641 2931 INFO nova.compute.manager [req-f9361a00-2b5e-4384-8f0f-8321342ef004 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] Took 27.61 seconds to build instance.
[openstack_abnormal.log:16992] 2017-05-14T21:45:26.729000 | INFO | nova.compute.manager | [T3] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:45:26.729 2931 INFO nova.compute.manager [-] [instance: d7d68893-c44f-4e7c-8d4b-0e7801d62776] VM Stopped (Lifecycle Event)
[openstack_abnormal.log:17038] 2017-05-14T21:45:46.217000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:45:46.217 2931 INFO nova.compute.manager [req-0dd9ba07-db35-4cad-8502-2ca3f74d377f 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 9f9aa39d-178d-4d17-9d1a-9632f2f33055] Took 21.41 seconds to build instance.
[openstack_abnormal.log:17164] 2017-05-14T21:46:48.622000 | INFO | nova.compute.claims | [T24] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.622 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Attempting claim: memory 2048 MB, disk 20 GB, vcpus 1 CPU
[openstack_abnormal.log:17165] 2017-05-14T21:46:48.624000 | INFO | nova.compute.claims | [T25] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.624 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Total memory: 64172 MB, used: 512.00 MB
[openstack_abnormal.log:17166] 2017-05-14T21:46:48.624000 | INFO | nova.compute.claims | [T26] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.624 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] memory limit: 96258.00 MB, free: 95746.00 MB
[openstack_abnormal.log:17167] 2017-05-14T21:46:48.625000 | INFO | nova.compute.claims | [T27] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.625 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Total disk: 15 GB, used: 0.00 GB
[openstack_abnormal.log:17168] 2017-05-14T21:46:48.625000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.625 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] disk limit not specified, defaulting to unlimited
[openstack_abnormal.log:17169] 2017-05-14T21:46:48.626000 | INFO | nova.compute.claims | [T29] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.626 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Total vcpu: 16 VCPU, used: 0.00 VCPU
[openstack_abnormal.log:17170] 2017-05-14T21:46:48.626000 | INFO | nova.compute.claims | [T28] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:46:48.626 2931 INFO nova.compute.claims [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] vcpu limit not specified, defaulting to unlimited
[openstack_abnormal.log:17234] 2017-05-14T21:47:20.593000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:20.593 2931 INFO nova.compute.manager [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Took 31.27 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:17234] 2017-05-14T21:47:20.593000 | INFO | nova.compute.manager | [T12] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:20.593 2931 INFO nova.compute.manager [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Took 31.27 seconds to spawn the instance on the hypervisor.
[openstack_abnormal.log:17237] 2017-05-14T21:47:20.726000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:20.726 2931 INFO nova.compute.manager [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Took 32.12 seconds to build instance.
[openstack_abnormal.log:17237] 2017-05-14T21:47:20.726000 | INFO | nova.compute.manager | [T13] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:20.726 2931 INFO nova.compute.manager [req-1f32a51e-24e0-4848-9e29-14127a9a6d9a 113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] Took 32.12 seconds to build instance.
[openstack_abnormal.log:17281] 2017-05-14T21:47:43.028000 | INFO | nova.compute.manager | [T3] nova-compute.log.2017-05-14_21:56:26 2017-05-14 21:47:43.028 2931 INFO nova.compute.manager [-] [instance: 1643649d-2f42-4303-bfcd-7798baec19f9] VM Stopped (Lifecycle Event)
```

### 2.3 I-003 — OpenStack ComputeManager / Hypervisor Error or Timeout

- **Confidence:** `HIGH` (`0.95`) | **Risk:** `MEDIUM`
- **Unit / Entity ID(s):** `A-0008`
- **Time Span:** `2017-05-16T16:30:00` → `2017-05-16T16:40:00` (duration: `600.0s`)
- **Components / Services:** `oslo_service.periodic_task`
- **Endpoints / IPs:** `N/A`
- **Event Sequence:** `COMPUTE_ERROR -> OTHER`
- **Correlation:** 

> [I-003] Primary Root Cause: OpenStack ComputeManager / Hypervisor Error or Timeout (confidence=HIGH, score=0.95). Units=1, Events=10, Matched Rules=1. Matched 10 compute/hypervisor error, traceback, or timeout event(s). Unit(s): A-0008.

**Matched Domain Investigation Rules:**
- `OPENSTACK_COMPUTE_ERROR_TIMEOUT` (**OpenStack compute/hypervisor error or timeout**): Matched 10 compute/hypervisor error, traceback, or timeout event(s).

**Ranked Root Cause Candidates:**

| Rank | Candidate | Confidence | Score | Explanation |
| ---: | :--- | :--- | ---: | :--- |
| #1 | OpenStack ComputeManager / Hypervisor Error or Timeout | HIGH | 0.95 | Matched 10 compute/hypervisor error, traceback, or timeout event(s). Unit(s): A-0008. |

**Recommended Prevention Measures (Incident-Specific):**
- **[IMMEDIATE] Resolve ComputeManager / Libvirt Driver Errors & Periodic Task Failures:** Inspect `nova-compute` / `libvirtd` / `oslo_service` tracebacks on the affected hypervisor, verify storage-attach and RabbitMQ RPC responsiveness, and restart unhealthy compute worker threads if stuck. [RCA Finding: Rule `OPENSTACK_COMPUTE_ERROR_TIMEOUT` matched 10 event(s) on A-0008. Observed in `openstack_normal2.log:10142`: "nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task [req-addc1839-2e...".] *(Verify: Confirm zero `ERROR` tracebacks or hypervisor timeout events in `nova-compute` logs.)*

**Preserved Original Log Evidence:**

```text
[openstack_normal2.log:10142] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T40] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task [req-addc1839-2ed5-4778-b57e-5854eb7b8b09 - - - - -] Error during ComputeManager._run_image_cache_manager_pass
[openstack_normal2.log:10143] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T41] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task Traceback (most recent call last):
[openstack_normal2.log:10144] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T42] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task   File "/usr/lib/python2.7/dist-packages/oslo_service/periodic_task.py", line 220, in run_periodic_tasks
[openstack_normal2.log:10145] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T43] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task     task(self, context)
[openstack_normal2.log:10146] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T42] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task   File "/usr/lib/python2.7/dist-packages/nova/compute/manager.py", line 6743, in _run_image_cache_manager_pass
[openstack_normal2.log:10147] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T44] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task     self.driver.manage_image_cache(context, filtered_instances)
[openstack_normal2.log:10148] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T42] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task   File "/usr/lib/python2.7/dist-packages/nova/virt/libvirt/driver.py", line 7139, in manage_image_cache
[openstack_normal2.log:10149] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T45] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task     self.image_cache_manager.update(context, all_instances)
[openstack_normal2.log:10150] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T42] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task   File "/usr/lib/python2.7/dist-packages/nova/virt/libvirt/imagecache.py", line 674, in update
[openstack_normal2.log:10151] 2017-05-16T16:30:35.360000 | ERROR | oslo_service.periodic_task | [T46] nova-compute.log.1.2017-05-17_12:02:35 2017-05-16 16:30:35.360 2931 ERROR oslo_service.periodic_task     self._age_and_verify_cached_images(context, all_instances, base_dir)
```
