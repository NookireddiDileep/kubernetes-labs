# 🐧 Module 06 · Container internals: what a container really is on Linux

**In one line:** a container is not a small virtual machine. It's an ordinary program running on Linux, which the Linux kernel puts in a "room" so it can't see or use more than it's allowed to.

This module takes containers apart one piece at a time, builds each piece by hand with plain Linux commands, and then breaks it on purpose to see what happens. You don't need any container experience to follow it. If you can type commands into a Linux terminal, you can do every lab.

| | |
|---|---|
| **Status** | ✅ Complete · 7 labs + a 4-picture beginner path |
| **You need** | A Linux machine where you can be root (see [Lab environment](#lab-environment)) |
| **Level** | Beginner → expert: from "what is a container?" to "I can explain and fix every layer under a Kubernetes pod" |

---

## Picture path: start here if you're new

Four pictures, one idea each. Look at them in order before the labs; each takes a minute.

**1. Container vs virtual machine: the one difference that matters**

![Container vs virtual machine: VMs each carry their own kernel; containers are apps plus files sharing the host's one Linux kernel](images/01-container-vs-vm.png)

**2. The apartment building: a container in everyday words**

![The apartment building analogy: the building is the Linux kernel, each flat is a container; walls (namespaces), electricity meter (cgroups), furniture (image and overlayfs), front door and phone line (network), building rules (security), building manager (runtime)](images/02-apartment-building.png)

**3. A container's life story: from recipe to rubbish bin**

![A container's life: image in a registry, pull, create, running with ports and logs; then stopped, crashed or OOM-killed; deleted with its changes, while volumes keep data](images/03-life-story.png)

**4. The summary: one process + six things the kernel puts around it** (come back to this after the labs)

![Summary: the container is one normal program; around it walls, meter, files, network, security locks and the runtime that builds it, all on one shared kernel](images/04-container-anatomy.png)

---

## Start here: the apartment building picture

Imagine one large apartment building:

| In the building | In Linux | What it means |
|---|---|---|
| The building itself | The **Linux kernel** | The core of the operating system. There is only one, and every container shares it |
| One flat | One **container** | A program (a "process") living in its own private space |
| The walls of the flat | **Namespaces** | Control what the program can **see**: its own process list, its own files, its own network, its own hostname |
| The electricity meter | **cgroups** (control groups) | Control how much the program can **use**: CPU, memory. Go over the memory limit and the kernel stops the program |
| The furniture | The **container image** | The files the program runs from: the app, its libraries, its settings |
| The building rules | **Security features** (capabilities, seccomp, SELinux) | What the program is **allowed to do**, even if it thinks it's the boss ("root") inside its flat |
| The building manager | The **container runtime** (Podman, CRI-O, runc) | The software that builds the flat, moves the program in, and cleans up when it leaves |

**The key idea:** from outside, a container is just a normal Linux process. You can see it with `ps -ef` on the host like any other program. The "container" part is only the walls, the meter and the furniture that the kernel puts around it.

### How this compares to a virtual machine (VM)

| | Virtual machine | Container |
|---|---|---|
| Has its own kernel? | Yes, a full operating system inside | No, it shares the host's kernel |
| Starts in | Minutes | Under a second |
| Size | Gigabytes | Often megabytes |
| Isolation | Strong (separate kernel) | Good, but it shares the kernel, so security settings matter more |

---

## Why this matters for Kubernetes and OpenShift

Kubernetes and OpenShift don't run containers themselves. They tell a container runtime on each server ("node") what to start. So when something goes wrong with a pod, the real cause is often at this Linux level:

| What you see in Kubernetes | What really happened at the Linux level | Lab |
|---|---|---|
| `OOMKilled`, exit code 137 | The program used more memory than its cgroup allowed, so the kernel killed it | 02 |
| Files disappear when a pod restarts | They were written to the container's temporary layer, which is deleted with the container | 03 |
| Two pods can't talk to each other | Something is wrong with the virtual network cables, bridges or firewall rules | 04 |
| A pod keeps running after a runtime restart | A small helper process (conmon / shim) keeps it alive | 05 |
| `permission denied` even as root in a pod | A security feature blocked it | 06 |

---

## The labs

Each lab answers one question, in this order. Each one builds on the one before.

| # | Lab | The question it answers, in plain words | Main commands | Status |
|---|---|---|---|---|
| 01 | [A container by hand](labs/lab-01-container-by-hand/README.md) | Can I make a "container" myself, without Docker or Podman? | `unshare`, `nsenter`, `lsns` | ✅ |
| 02 | [Memory limits and the OOM killer](labs/lab-02-cgroups-oom-killer/README.md) | Who kills a container that uses too much memory, and why is the exit code 137? | files under `/sys/fs/cgroup`, `dmesg` | ✅ |
| 03 | [The container's files](labs/lab-03-overlayfs-container-files/README.md) | Where does a file I create inside a container actually live on the server, and where does it go when the container is deleted? | `mount -t overlay`, `ls -l` | ✅ |
| 04 | [Container networking from scratch](labs/lab-04-container-networking/README.md) | How does a container get its own IP address, and why can't two containers talk? | `ip netns`, `ip link`, `bridge`, `iptables` | ✅ |
| 05 | [Who does what: the runtimes](labs/lab-05-runtime-chain/README.md) | What exactly do Podman, conmon, runc, CRI-O and Kubernetes each do? | `docker`, `ps -ef --forest`, `lsns`, `nsenter` | ✅ |
| 06 | [Container security](labs/lab-06-container-security/README.md) | Why can't "root" inside a container do everything root on the host can? | `capsh`, `docker --cap-add/--privileged`, `unshare --user` | ✅ |
| 07 | [Ports, logs, volumes and signals](labs/lab-07-ports-logs-volumes-signals/README.md) | How does a browser reach the app inside, where does its output go, how does data survive, and why does `stop` sometimes take 10 seconds? | `docker run -p / -v / --init`, `docker logs`, `time docker stop` | ✅ |

**A lab counts as done when I can:**
1. Draw its part of the apartment picture from memory
2. Explain it in 60 seconds in plain words
3. Repeat the lab on a fresh machine without notes

---

## How each lab is written

Every lab has its own folder, `labs/lab-NN-<name>/`, and each lab page follows the same structure, in simple words:

1. **Problem statement**: what we're trying to find out
2. **Detailed description of the problem**: why it matters, with the background explained
3. **Lab setup with all commands**: every command, with a one-line explanation of what it does
4. **My lab execution summary**: the real output I got, trimmed
5. **Observations**: what I noticed
6. **Lab results**: what worked and what didn't
7. **Detailed solution explanation (RCA)**: the root cause, step by step
8. **Learnings**: what I got wrong at first, and a 60-second answer I could give in an interview

**My rule:** before each lab, I write down my own answer to the lab's question from memory. The lab then proves it or corrects it.

---

## Lab environment

Any Linux machine where you can become root works. Two easy options:

| Option | Good for | How |
|---|---|---|
| **Free browser playground** | Lab 01, a quick start with no setup | [Killercoda Ubuntu playground](https://killercoda.com/playgrounds/scenario/ubuntu): a root terminal in your browser for about an hour |
| **Rocky Linux 9 VM** (free, built to match Red Hat Enterprise Linux 9) | All labs, especially 05 and 06, where SELinux and Podman behave as they do on OpenShift servers | A small cloud VM, e.g. on Google Cloud (commands below) |

```bash
# Create a small Rocky Linux 9 VM on Google Cloud (run in Cloud Shell)
gcloud compute instances create container-lab \
  --zone=asia-south1-a --machine-type=e2-medium \
  --image-family=rocky-linux-9 --image-project=rocky-linux-cloud \
  --boot-disk-size=20GB

gcloud compute ssh container-lab --zone=asia-south1-a   # log in
sudo -i                                                 # become root
dnf install -y podman                                   # install Podman

# When you finish for the day, stop it so it costs almost nothing:
gcloud compute instances stop container-lab --zone=asia-south1-a
```

⚠️ Labs 02 and 04 break things on purpose. Use your own lab machine, never a shared or production server.

---

## Words you'll meet (jargon decoder)

| Word | Plain meaning |
|---|---|
| **Process** | A program that is running. Every process has a number, its PID |
| **Kernel** | The core of Linux that controls the hardware and every process |
| **Namespace** | A "wall" that gives a process its own private view of something (processes, files, network, hostname, users) |
| **cgroup** | A "meter and limit" on how much CPU, memory or disk I/O a group of processes can use |
| **OOM killer** | The part of the kernel that kills a process when memory runs out ("Out Of Memory") |
| **Image** | A packaged set of files a container runs from, built in layers |
| **Layer** | One set of file changes. An image is several layers stacked on top of each other |
| **overlayfs** | The Linux feature that stacks those layers so they look like one normal folder |
| **veth pair** | A virtual network cable with two ends: one inside the container, one on the host |
| **Bridge** | A virtual network switch on the host that connects many containers |
| **Runtime** | The software that actually creates and starts containers (runc, crun, CRI-O, containerd) |
| **conmon / shim** | A small helper that stays with each container to collect its logs and exit code |
| **Capabilities** | Root's powers split into small pieces, so a container can get some but not all |
| **seccomp** | A filter that blocks dangerous system calls (requests from a program to the kernel) |
| **SELinux** | A Red Hat security system that labels every file and process and only allows approved combinations |

---

## Where this connects (linked, not repeated)

| Lab | Related notes in my repos |
|---|---|
| 02 | Module 01: [Lab 07 requests and limits](../01-kubernetes-foundation/labs/lab-07-resource-management/README.md) and [Scenario 09 resource limits](../01-kubernetes-foundation/labs/lab-13-production-troubleshooting/scenario-09-resource-limits/README.md), the same OOMKill seen from the Kubernetes side |
| 03 | [R13 Container images and OCI](../reference/R13-container-images-and-oci.md): how images and layers are built |
| 04 | [R01 Networking end to end](../reference/R01-networking-end-to-end.md): how Kubernetes builds on container networking |
| 05 | [R13 §6 How Kubernetes pulls and runs an image](../reference/R13-container-images-and-oci.md) |
| 02, 05 | [Pod failure states decoder](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/reference/pod-failure-states-decoder.md) (openshift-lab-records) |
| 06 | OpenShift security (SCCs) builds on these features: [openshift-lab-records](https://github.com/NookireddiDileep/openshift-lab-records) |
| All | Theory behind every lab (processes, memory/OOM, cgroups and namespaces, networking), in interview depth | [Linux internals notes](https://github.com/NookireddiDileep/project-arohan-ai/tree/main/engineering/linux-internals) (project-arohan-ai) |

## Questions I should be able to answer after this module

1. What is the difference between a container and a VM?
2. A process inside a container shows PID 1. What is its PID on the host, and how do I find it?
3. My container exits with code 137. What happened, step by step, from the kernel up to `kubectl describe`?
4. Where does a container's data live on the host, and what happens to it when the container is deleted?
5. Two containers on the same server can't reach each other. What do I check, and in what order?
6. What do Podman, conmon, runc and CRI-O each do?
7. Why is "root inside a container" not the same as root on the host, and when can it become the same?
8. What changed between cgroup v1 and cgroup v2, and why does Kubernetes care?
