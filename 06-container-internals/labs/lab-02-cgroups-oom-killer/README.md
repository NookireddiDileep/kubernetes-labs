# Lab 02 · Memory limits and the OOM killer: where exit code 137 comes from

**In one line:** I created a memory "meter" (a cgroup) by hand, gave it a 100 MB limit, pushed a program past it, and caught the Linux kernel killing it, which gives exactly the exit code 137 that Kubernetes shows as `OOMKilled`.

| | |
|---|---|
| **Module** | [06 Container internals](../../README.md) |
| **Builds on** | [Lab 01: a container by hand](../lab-01-container-by-hand/README.md) (walls = namespaces; this lab adds the meter = cgroups) |
| **Environment** | Ubuntu 24.04 playground (kernel 6.8, cgroup v2), as root |
| **Time** | About 30 minutes |
| **Main commands** | files under `/sys/fs/cgroup`, `python3`, `echo $?`, `dmesg` |

---

## 1. Problem statement

When a pod is `OOMKilled` with exit code 137, **who actually kills it**: Kubernetes, the container runtime, or Linux? And **why 137**?

## 2. Detailed description of the problem

In Lab 01, the "room" had walls (namespaces) but **no limit on what it could use**, so it could take all of the host's memory. Real containers get a limit through **cgroups** (control groups).

A cgroup is like an **electricity meter with a fuse**:
- You put processes into it.
- You write a limit into a file.
- **The Linux kernel** counts what they use and enforces the limit.

In cgroups v2, everything is plain **files and folders under `/sys/fs/cgroup`**:

| File | What it does |
|---|---|
| `memory.max` | The hard memory limit ("max" = no limit) |
| `memory.swap.max` | How much swap is allowed |
| `cgroup.procs` | The list of processes in this cgroup. Write a PID here to move that process in |
| `memory.current` / `memory.peak` | Memory in use now / highest ever |
| `memory.events` | A log of counters: how often the limit was hit, OOM events, kills |

When Kubernetes sees `resources.limits.memory: 100Mi`, the container runtime writes that number into `memory.max` for the container's cgroup. **This lab does the same thing by hand.**

## 3. Lab setup with all commands

### Get a Linux machine (free, nothing to install)

Open **https://killercoda.com/playgrounds/scenario/ubuntu**, sign in if asked, and you get a root terminal in your browser for about an hour. Any Linux machine with cgroup v2 where you are root works the same way; see [Lab environment](../../README.md#lab-environment).

> ⚠️ Type commands one at a time. Run `echo $?` **immediately** after the command you want the exit code of.

### Step 1: look at the meters that already exist

```bash
cat /sys/fs/cgroup/cgroup.controllers   # which kinds of meters this kernel offers
cat /proc/self/cgroup                   # which cgroup my shell is in right now
```

### Step 2: create a meter

```bash
mkdir /sys/fs/cgroup/lab02              # making a folder = creating a cgroup
ls /sys/fs/cgroup/lab02 | head -30      # the kernel filled in the control files
cat /sys/fs/cgroup/lab02/memory.max     # "max" = no limit yet
```

### Step 3: set the limit

```bash
echo 100M > /sys/fs/cgroup/lab02/memory.max      # limit: 100 MB
echo 0 > /sys/fs/cgroup/lab02/memory.swap.max    # no swap, so the process can't escape to disk
cat /sys/fs/cgroup/lab02/memory.max              # shows the limit in bytes
```

### Step 4: put a shell behind the meter

```bash
bash                                             # start a child shell; only this one goes under the limit
echo $$ > /sys/fs/cgroup/lab02/cgroup.procs      # move this shell into the cgroup
cat /proc/self/cgroup                            # confirm
```

### Step 5: use memory within the limit

```bash
python3 -c "x = b'a' * (50*1024*1024); print('used 50 MB, still alive')"
echo $?                                          # exit code of the last command
```

### Step 6: go over the limit

```bash
python3 -c "x = b'a' * (300*1024*1024); print('used 300 MB')"
echo $?
```

### Step 7: collect the evidence

```bash
cat /sys/fs/cgroup/lab02/memory.events   # the meter's own record
cat /sys/fs/cgroup/lab02/memory.peak     # the highest memory reached
dmesg | tail -5                          # the kernel's log
```

### Step 8: clean up

```bash
exit                                     # leave the limited shell; the cgroup is now empty
rmdir /sys/fs/cgroup/lab02               # remove the cgroup (only works when it's empty)
```

## 4. My lab execution summary

**Steps 1–4: existing meters, new meter, limit, shell moved in**

```text
root@ubuntu:~$ cat /sys/fs/cgroup/cgroup.controllers
cpuset cpu io memory hugetlb pids rdma misc
root@ubuntu:~$ cat /proc/self/cgroup
0::/system.slice/ssh.service
root@ubuntu:~$ mkdir /sys/fs/cgroup/lab02
root@ubuntu:~$ ls /sys/fs/cgroup/lab02 | head -30
cgroup.controllers
cgroup.events
cgroup.freeze
cgroup.kill
...
cgroup.procs
...
cpu.max
...
io.max
root@ubuntu:~$ cat /sys/fs/cgroup/lab02/memory.max
max
root@ubuntu:~$ echo 100M > /sys/fs/cgroup/lab02/memory.max
root@ubuntu:~$ echo 0 > /sys/fs/cgroup/lab02/memory.swap.max
root@ubuntu:~$ cat /sys/fs/cgroup/lab02/memory.max
104857600
root@ubuntu:~$ bash
root@ubuntu:~$ echo $$ > /sys/fs/cgroup/lab02/cgroup.procs
root@ubuntu:~$ cat /proc/self/cgroup
0::/lab02
```

**Steps 5–6: within the limit, then over it**

```text
root@ubuntu:~$ python3 -c "x = b'a' * (50*1024*1024); print('used 50 MB, still alive')"
used 50 MB, still alive
root@ubuntu:~$ echo $?
0
root@ubuntu:~$ python3 -c "x = b'a' * (300*1024*1024); print('used 300 MB')"
Killed
root@ubuntu:~$ echo $?
137
```

**Step 7: the evidence**

```text
root@ubuntu:~$ cat /sys/fs/cgroup/lab02/memory.events
low 0
high 0
max 35
oom 1
oom_kill 1
oom_group_kill 0
root@ubuntu:~$ cat /sys/fs/cgroup/lab02/memory.peak
104857600
root@ubuntu:~$ dmesg | tail -5
[ 4367.752074] [  pid  ]   uid  tgid total_vm      rss rss_anon rss_file rss_shmem pgtables_bytes swapents oom_score_adj name
[ 4367.752077] [  21447]     0 21447     1148      960      128      832         0    53248        0             0 bash
[ 4367.752083] [  44862]     0 44862    81388    27072    25472     1600         0   278528        0             0 python3
[ 4367.752090] oom-kill:constraint=CONSTRAINT_MEMCG,nodemask=(null),cpuset=lab02,mems_allowed=0,oom_memcg=/lab02,task_memcg=/lab02,task=python3,pid=44862,uid=0
[ 4367.752117] Memory cgroup out of memory: Killed process 44862 (python3) total-vm:325552kB, anon-rss:101888kB, file-rss:6400kB, shmem-rss:0kB, UID:0 pgtables:272kB oom_score_adj:0
```

**Step 8:** `exit`, then `rmdir /sys/fs/cgroup/lab02` succeeded with no output, which shows the cgroup was empty and has been removed.

## 5. Observations

1. My login shell was already in a cgroup, `/system.slice/ssh.service`, created by systemd. **Every process on Linux is always in some cgroup.**
2. `mkdir` alone created a full set of control files. The kernel creates them, not me.
3. `100M` was stored as `104857600` bytes (100 × 1024 × 1024).
4. I moved only the *shell* into `lab02`, but `cat /proc/self/cgroup` (a new process started by that shell) also showed `/lab02`. **Child processes inherit their parent's cgroup.**
5. 50 MB ran normally (exit `0`). 300 MB printed `Killed` and exit code **`137`**; it never reached its `print`.
6. `memory.events`: the limit was hit **35 times** (`max 35`) before **one** OOM event and **one** kill.
7. `memory.peak` was **exactly** the limit: the process never got one byte more.
8. `dmesg` named the killer and the reason: `Memory cgroup out of memory: Killed process 44862 (python3)`, with `constraint=CONSTRAINT_MEMCG`.
9. The kernel's table listed both processes in the cgroup. It killed `python3` (about 27,000 pages ≈ 106 MB), and my `bash` (960 pages) **survived**.
10. Python's virtual size was about 318 MB (`total-vm`), but its real memory (`anon-rss`) was only about 99.5 MB when it died.

## 6. Lab results

| Check | Result |
|---|---|
| Created a cgroup and set a 100 MB memory limit by hand | ✅ |
| Process within the limit runs normally | ✅ 50 MB, exit 0 |
| Process over the limit is killed | ✅ 300 MB, `Killed`, exit 137 |
| Proved who killed it | ✅ The Linux kernel (`dmesg`) |
| Proved why | ✅ The cgroup's own limit (`CONSTRAINT_MEMCG`, `oom_memcg=/lab02`), not a full machine |
| Cleaned up | ✅ `rmdir` succeeded |

## 7. Detailed solution explanation (RCA)

**Who killed the process?**
The **Linux kernel's OOM ("Out Of Memory") killer**. There was no Kubernetes and no container runtime in this lab, only a folder and the kernel, and the kill still happened. In Kubernetes it's the same: the kernel kills, and Kubernetes only **reports** it.

**Why was it killed?**
The process tried to use 300 MB inside a cgroup limited to 100 MB. Each time it reached the limit, the kernel first tried to **reclaim** memory (free caches) instead of killing straight away; `max 35` counts those attempts. When reclaim couldn't free enough, the kernel declared an OOM event and killed a process to get back under the limit.

**Why exit code 137?**
The OOM killer always sends **SIGKILL**, which is **signal number 9**. A process killed by SIGKILL can't clean up or refuse. When a process is killed by a signal, the shell reports **128 + the signal number**: 128 + 9 = **137**.

**How did the kernel choose which process to kill?**
It looks only at processes **inside the cgroup that hit its limit**, and picks the one using the most memory (its "OOM score"). Python used about 106 MB, bash a few KB, so python died and bash survived. In a real container, the biggest process is usually the main app, so the container stops. If a small helper process is chosen instead, the container may keep running while partly broken.

**`CONSTRAINT_MEMCG`: why it matters**
It means the limit that was hit was a **memory cgroup's** limit, not the whole machine running out. In Kubernetes:
- **Pod hits its own `limits.memory`** → `CONSTRAINT_MEMCG` → container `OOMKilled`, exit 137. Fix the limit or the app's memory use.
- **The whole node runs out of memory** → kubelet **evicts** pods (`Evicted`), or the kernel kills processes node-wide. Fix node capacity or requests.

**Virtual vs real memory**
`total-vm` (about 318 MB) is the address space the program *reserved*; `anon-rss` (about 99.5 MB) is memory it actually *used*. **Limits apply to real memory.** That's why a process can show a large virtual size and still be within its limit.

**The full chain in Kubernetes**

```
resources.limits.memory: 100Mi                  (pod YAML)
  → kubelet → CRI-O / containerd → runc writes 104857600 into memory.max
  → app goes over the limit → kernel reclaims, fails → OOM killer sends SIGKILL (9)
  → process exits with 128 + 9 = 137
  → runtime sees oom_kill in memory.events → kubelet reports "OOMKilled", exit code 137
```

This lab did the bottom half by hand. The top half, seen from Kubernetes, is in module 01: [Lab 07 requests and limits](../../../01-kubernetes-foundation/labs/lab-07-resource-management/README.md) and [Scenario 09 resource limits](../../../01-kubernetes-foundation/labs/lab-13-production-troubleshooting/scenario-09-resource-limits/README.md).

## 8. Learnings

- **cgroups are just files.** A folder is a cgroup, a number in `memory.max` is a limit, a PID in `cgroup.procs` puts a process under it.
- **The kernel enforces limits and kills.** Kubernetes and runtimes only write the limits and report the result.
- **137 = 128 + 9 = killed by SIGKILL.** With `OOMKilled`, that SIGKILL came from the kernel's OOM killer.
- **Children inherit the cgroup**, so a runtime only needs to place the container's first process.
- **`memory.events` and `dmesg` are the evidence.** On a node: `oom_kill` in the container's `memory.events`, and `Memory cgroup out of memory` in `dmesg` / `journalctl -k`.
- **Check `CONSTRAINT_MEMCG` first.** It separates "my pod hit its own limit" from "the node ran out of memory".
- **Limits apply to real memory (RSS), not virtual size.**

### Test yourself (answer from memory, then check against the RCA)

1. Who killed python, and which line of evidence proves it?
2. Why is the exit code 137 and not some other number?
3. Why did bash survive when it was in the same cgroup?
4. A pod shows `OOMKilled`. Is the node out of memory? How would you tell?

### 60-second interview answer: "Your container exits with 137. Walk me through it."

> "137 is 128 plus 9, so the process got SIGKILL. With `OOMKilled`, that kill came from the Linux kernel's OOM killer, not from Kubernetes. The runtime had written the pod's memory limit into the container cgroup's `memory.max`. When the app went over it, the kernel tried to reclaim memory, failed, and killed the biggest process in that cgroup. I reproduced this by hand with a 100 MB cgroup: a 300 MB allocation printed `Killed`, exit 137, `memory.events` showed `oom_kill 1`, and `dmesg` showed `Memory cgroup out of memory` with `CONSTRAINT_MEMCG`, meaning the pod's own limit, not the node. Then I'd check whether the limit is too low or the app is leaking, using `memory.peak` and the app's metrics."
