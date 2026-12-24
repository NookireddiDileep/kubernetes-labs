# R14 — The Kubernetes ecosystem map: which tool solves which problem

> **Depth:** L1 → L3 · **Serves:** KCNA, CKA, platform-engineer interviews · **Status:** ✅ Written (map); each tool gets depth in its own note or lab

Kubernetes itself only does one job: it keeps the desired state of containers running. Everything a real platform also needs (packaging, GitOps, monitoring, logging, security, backup, autoscaling) comes from projects built around it. This note maps those projects to the problem each one solves, shows what OpenShift ships for the same job, and points to where each one is covered in my repos.

---

## 1. Plain-language picture

Think of Kubernetes as the **engine** of a car. It runs, but on its own it has no dashboard, no lights, no locks, no spare tyre and no service history. The ecosystem projects are those parts. A good platform team picks the few parts it really needs, fits them well, and knows how to fix each one at 3 a.m.

## 2. The map

| Problem | Upstream (CNCF) tool | What it does, in plain words | OpenShift ships | Covered in my repos |
|---|---|---|---|---|
| **Package an app** | Helm | Bundles many YAML files into one versioned, configurable "chart"; install, upgrade, roll back | Helm CLI and charts in the console are supported | [CE-010 Helm from scratch](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/core-engineering/CE-010-helm-from-scratch.md) |
| **Customise YAML per environment** | Kustomize | Patches a base set of YAML for dev/test/prod without templates | Built into `oc` (`oc apply -k`) | CE-010 (Helm with Kustomize); module 03 planned |
| **GitOps (Git is the source of truth)** | Argo CD, Flux | Watches a Git repo and keeps the cluster equal to it; drift is fixed automatically | **OpenShift GitOps** operator (Argo CD) | [GitOps labs](https://github.com/NookireddiDileep/openshift-lab-records/tree/main/gitops) (openshift-lab-records) |
| **Metrics and dashboards** | Prometheus, Grafana | Prometheus scrapes and stores numbers over time and fires alerts; Grafana draws dashboards | Built-in monitoring stack (Prometheus, Alertmanager, Thanos Querier), console dashboards, user-workload monitoring | R10 (planned) |
| **Telemetry standard (metrics, logs, traces)** | OpenTelemetry (OTel) | One vendor-neutral way to collect and ship telemetry from apps | Red Hat build of OpenTelemetry; Tempo for traces | R10 (planned) |
| **Logs** | Fluent Bit, Loki | Fluent Bit collects logs from every node; Loki stores and searches them cheaply | **OpenShift Logging**: Vector collector + LokiStack (Loki Operator) | R10 (planned) |
| **Pod networking (CNI)** | Cilium, Calico | Gives every pod an IP, connects pods across nodes, enforces NetworkPolicy | **OVN-Kubernetes** (default); Cilium/Calico as certified third-party CNIs | [R01 Networking](R01-networking-end-to-end.md) |
| **Container runtime** | containerd, CRI-O | The node-level program that actually pulls images and starts containers for the kubelet | **CRI-O** only | [Module 06 Container internals](../06-container-internals/README.md), [R13 Images and OCI](R13-container-images-and-oci.md) |
| **Service discovery (DNS)** | CoreDNS | Turns `my-svc.my-ns.svc` into a ClusterIP | CoreDNS, managed by the DNS Operator | [R01 Networking](R01-networking-end-to-end.md) |
| **Service mesh** | Istio | Sidecar or ambient proxies give mTLS, retries, traffic splitting and tracing between services | **OpenShift Service Mesh** (Istio-based) | Planned |
| **North-south traffic / API gateway** | Envoy Gateway (Gateway API) | Routes outside traffic into services by host, path, headers | Ingress Controller (HAProxy **Routes**) + Gateway API support in recent releases | [R01](R01-networking-end-to-end.md) (Ingress → Gateway API) |
| **Persistent storage** | Longhorn | Turns node disks into replicated block volumes for PVCs | **OpenShift Data Foundation** (Ceph/Rook), LVM Storage operator, cloud CSI drivers | R04 (planned) |
| **Backup and restore** | Velero | Backs up Kubernetes objects and volume data; restores or migrates them | **OADP** (OpenShift API for Data Protection, built on Velero) | Planned |
| **Event-driven autoscaling** | KEDA | Scales pods on queue length, Kafka lag, cron, etc. (down to zero) | **Custom Metrics Autoscaler** operator (built on KEDA) | R07 (planned) |
| **Node autoscaling** | Karpenter | Adds or removes nodes to fit pending pods (mostly on clouds) | Cluster Autoscaler + MachineAutoscaler (Machine API) | R07 (planned) |
| **TLS certificates** | cert-manager | Requests, renews and stores certificates (e.g. Let's Encrypt) as Secrets | cert-manager Operator for Red Hat OpenShift; service-ca operator for internal certs | Planned |
| **Policy (what is allowed)** | Kyverno | Admission rules written as YAML: block, mutate or generate resources | SCCs + Pod Security Admission built in; Gatekeeper via ACM; Kyverno from the community | R05 (planned) |
| **Runtime security** | Falco | Watches system calls and alerts on suspicious behaviour inside containers | **Advanced Cluster Security (ACS)** runtime detection | R05 (planned) |
| **Vulnerability scanning** | Trivy | Scans images, manifests and clusters for CVEs and misconfigurations | ACS image scanning; Clair in Quay | R05 (planned) |

**The big lesson in that last column:** almost every upstream tool has an OpenShift equivalent that is either the same project packaged as an operator (Argo CD → OpenShift GitOps, Velero → OADP, KEDA → Custom Metrics Autoscaler) or a Red Hat choice for the same job (OVN-Kubernetes, CRI-O, ODF, ACS, Vector). Learning the upstream tool teaches the concept; learning the OpenShift operator teaches how it is run in enterprises.

## 3. Grouped by platform layer

```
            ┌───────────────────────────────────────────────────┐
 Delivery   │ Helm · Kustomize · Argo CD / Flux                 │
            ├───────────────────────────────────────────────────┤
 Operate    │ Prometheus · Grafana · OTel · Fluent Bit · Loki   │
            │ Velero · KEDA · Karpenter                         │
            ├───────────────────────────────────────────────────┤
 Secure     │ cert-manager · Kyverno · Falco · Trivy            │
            ├───────────────────────────────────────────────────┤
 Connect    │ Cilium / Calico · CoreDNS · Istio · Envoy Gateway │
            ├───────────────────────────────────────────────────┤
 Run        │ Kubernetes API · containerd / CRI-O · Longhorn    │
            └───────────────────────────────────────────────────┘
```

Read it bottom-up: nothing above works if the layer below is broken. That is also the order to troubleshoot in.

## 4. Learning order: foundation first, tools when the workload needs them

More tools do not make a better platform; a team that can run and debug a small set confidently beats a team with twenty half-understood ones.

| Tier | Tools | Why this tier |
|---|---|---|
| **1. Foundation (know cold)** | containerd/CRI-O, CoreDNS, one CNI, Helm, Kustomize, Argo CD, Prometheus + Alertmanager, one logging stack | Every production cluster has these. Most incidents touch them |
| **2. Operations** | Velero/OADP, cert-manager, policy (Kyverno or Gatekeeper/SCC + PSA), image scanning | Needed before a cluster is trusted with real data and real users |
| **3. When the workload demands it** | KEDA, Karpenter, Istio, Envoy Gateway, Falco, OTel tracing | Add only for a clear need: event-driven scale, cloud cost, mTLS / traffic splitting, runtime threat detection |
| **4. AI workloads (next)** | GPU Operator, Kueue, KServe, DRA | Kubernetes as the AI platform; covered in [project-arohan-ai](https://github.com/NookireddiDileep/project-arohan-ai) |

## 5. Interview angle (L3)

1. **"Argo CD or Flux, and why?"** Both reconcile Git to cluster. Argo CD has a UI, app-of-apps and is what OpenShift GitOps ships; Flux is lighter and fully CRD-driven. Pick by team skills and platform support, not features.
2. **"Kyverno or Gatekeeper?"** Kyverno policies are plain YAML (easy for platform teams); Gatekeeper uses Rego (more powerful, steeper). On OpenShift, start with SCCs + Pod Security Admission, then add one policy engine.
3. **"Fluent Bit vs Loki — same thing?"** No. Fluent Bit (or Vector) is the **collector** on each node; Loki is the **store and query** backend. You need both halves.
4. **"Velero backs up etcd?"** No. Velero backs up Kubernetes **objects through the API** plus volume data. etcd snapshots are a separate control-plane backup; you need both.
5. **"Why not install everything on day one?"** Each tool adds CRDs, controllers, upgrades, CVEs and on-call knowledge. Every addition must earn its operating cost.

## 6. Labs

| Tool | Evidence |
|---|---|
| Helm, Kustomize | [CE-010](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/core-engineering/CE-010-helm-from-scratch.md) |
| Argo CD | [GitOps labs](https://github.com/NookireddiDileep/openshift-lab-records/tree/main/gitops) |
| containerd / CRI-O | [Module 06](../06-container-internals/README.md) |
| CoreDNS, CNI | [R01](R01-networking-end-to-end.md), Module 01 labs |
| Prometheus, Velero, KEDA, cert-manager, Kyverno, Trivy | Planned, with R04, R05, R07 and R10 |
