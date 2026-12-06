# Reading list: 25 Kubernetes concepts (external blogs)

A curated list of 25 short blogs, one per Kubernetes concept, shared by **Govardhana Miriyala Kannaiyan** on LinkedIn. I keep it here as outside reading, mapped to the notes and labs in this repo, so I read a concept and then practise it.

The links are LinkedIn short links (`lnkd.in`) copied from the original post; they redirect to the author's blog.

| # | Concept | Blog | Practise it here |
|---|---|---|---|
| 1 | Kubernetes architecture | [link](https://lnkd.in/gmRDrusm) | [Architecture note](../01-kubernetes-foundation/ARCHITECTURE.md) |
| 2 | Pod lifecycle | [link](https://lnkd.in/g9cbpma4) | [Architecture note](../01-kubernetes-foundation/ARCHITECTURE.md), [lab 01](../01-kubernetes-foundation/labs/lab-01-first-deployment/README.md) |
| 3 | etcd setup | [link](https://lnkd.in/guD6EeuY) | Module 04 (planned) |
| 4 | etcd locks | [link](https://lnkd.in/gYbtKsK2) | Module 04 (planned) |
| 5 | CrashLoopBackOff | [link](https://lnkd.in/gyKyBRt2) | [Lab 13](../01-kubernetes-foundation/labs/lab-13-production-troubleshooting/README.md), [pod failure states decoder](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/reference/pod-failure-states-decoder.md) |
| 6 | OOMKilled | [link](https://lnkd.in/gznwimNr) | [Lab 07](../01-kubernetes-foundation/labs/lab-07-resource-management/README.md), [lab 13](../01-kubernetes-foundation/labs/lab-13-production-troubleshooting/README.md) |
| 7 | ImagePullBackOff | [link](https://lnkd.in/gzCTSWRG) | [Lab 13](../01-kubernetes-foundation/labs/lab-13-production-troubleshooting/README.md), [pod failure states decoder](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/reference/pod-failure-states-decoder.md) |
| 8 | CreateContainerConfigError | [link](https://lnkd.in/g6Z5TdBt) | [Lab 03](../01-kubernetes-foundation/labs/lab-03-configmaps/README.md), [lab 04](../01-kubernetes-foundation/labs/lab-04-secrets/README.md) |
| 9 | CreateContainerError | [link](https://lnkd.in/gG_2nHb7) | [Pod failure states decoder](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/reference/pod-failure-states-decoder.md) |
| 10 | RunContainerError | [link](https://lnkd.in/ggQcqi5t) | [Pod failure states decoder](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/reference/pod-failure-states-decoder.md) |
| 11 | Node disk pressure | [link](https://lnkd.in/gu9eFiRw) | [Lab 13](../01-kubernetes-foundation/labs/lab-13-production-troubleshooting/README.md) |
| 12 | Node NotReady | [link](https://lnkd.in/gksPqZYF) | [Lab 13](../01-kubernetes-foundation/labs/lab-13-production-troubleshooting/README.md) |
| 13 | Pod Disruption Budget | [link](https://lnkd.in/gNZNxewk) | Module 04 upgrades (planned) |
| 14 | RBAC | [link](https://lnkd.in/g2Pr_aA5) | [Lab 10](../01-kubernetes-foundation/labs/lab-10-rbac/README.md) |
| 15 | DNS optimisation | [link](https://lnkd.in/gmNkjZeV) | [R01 networking: CoreDNS and ndots](R01-networking-end-to-end.md) |
| 16 | Kubernetes controllers | [link](https://lnkd.in/gZ6pkzMt) | [Architecture note](../01-kubernetes-foundation/ARCHITECTURE.md) |
| 17 | pod.yaml breakdown | [link](https://lnkd.in/g7yhk_tS) | [Lab 01](../01-kubernetes-foundation/labs/lab-01-first-deployment/README.md) |
| 18 | Kubernetes upgrades | [link](https://lnkd.in/g3nwTgwA) | Module 04 (planned) |
| 19 | KEDA vs Karpenter | [link](https://lnkd.in/gED3Vypc) | Autoscaling note (planned) |
| 20 | Operator vs Helm | [link](https://lnkd.in/gSeg56ME) | Extensibility note (planned) |
| 21 | Air-gapped Kubernetes | [link](https://lnkd.in/gxxqWdEE) | Cluster lifecycle note (planned) |
| 22 | QoS classes | [link](https://lnkd.in/gr_QU8BN) | [Lab 07](../01-kubernetes-foundation/labs/lab-07-resource-management/README.md) |
| 23 | Kubernetes CI/CD | [link](https://lnkd.in/gpk_Et74) | GitOps labs (planned) |
| 24 | Deployment strategies | [link](https://lnkd.in/gdU_8A38) | [Lab 01](../01-kubernetes-foundation/labs/lab-01-first-deployment/README.md) |
| 25 | Security contexts | [link](https://lnkd.in/gNQizuFy) | Security module (planned) |

**How to use it:** read one blog, then do (or redo) the linked lab and write down one thing that surprised me. Items marked "planned" are topics this repo will cover later.
