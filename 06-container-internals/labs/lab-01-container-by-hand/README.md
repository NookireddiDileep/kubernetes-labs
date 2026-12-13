# Lab 01 · A container by hand, with no Docker or Podman

**In one line:** I built a simple "container" using only standard Linux commands, then looked at it from inside and from outside to see what a container really is.

| | |
|---|---|
| **Module** | [06 Container internals](../../README.md) |
| **Environment** | Ubuntu 24.04 playground (kernel 6.8, cgroup v2), as root |
| **Time** | About 30 minutes |
| **Main commands** | `unshare`, `ps`, `hostname`, `pgrep`, `lsns`, `nsenter` |

---

## 1. Problem statement

People say "a container is not a VM". So what is it? Can I make one myself, with no container software at all, and prove what it really is?

## 2. Detailed description of the problem

On a Kubernetes node, a container shows itself as **PID 1** and has its own hostname. But nobody installs a new operating system for each container. So where does that separate view come from?

The answer the lab tests is **namespaces**. A namespace is a "wall" the Linux kernel puts around a process so it gets its own private view of one thing:

| Namespace | What the process gets its own copy of |
|---|---|
| `pid` | Process list and numbering (it can be PID 1) |
| `uts` | Hostname |
| `mnt` | Mount table (which folders and filesystems it sees) |
| `net` | Network: interfaces, IP addresses, ports |
| `ipc` | Shared memory and message queues |
| `user` | User and group IDs (root inside can be a normal user outside) |
| `cgroup` | Its view of the resource-control groups |
| `time` | Some system clocks |

If containers are just processes behind walls, I should be able to:
1. Build the walls myself with `unshare`
2. See only my own processes from inside
3. Find the same process from outside with a normal, large PID
4. Walk back in through the walls from outside

## 3. Lab setup with all commands

### Get a Linux machine (free, nothing to install)

This lab used the free **Killercoda Ubuntu playground**, a real Ubuntu VM with a root terminal in your web browser.

1. Open **https://killercoda.com/playgrounds/scenario/ubuntu**
2. Sign in with GitHub or Google if asked. The terminal opens on the right, already logged in as `root`.
3. You'll need **two terminals**: one "inside the room" and one "outside" on the host. Use the **+** / tab button at the top of the terminal area to open a second one. Both terminals are on the same machine.
4. The session lasts about an hour, then the VM is deleted. That's fine for this lab, but copy your outputs before it ends.

> Any Linux machine where you can be root works the same way: a Rocky Linux / RHEL 9 VM, an Ubuntu VM, and so on. See [Lab environment](../../README.md#lab-environment).

**Terminal 1: check the machine, then build the room**

```bash
uname -r                          # kernel version: the one kernel every container shares
stat -fc %T /sys/fs/cgroup        # cgroup2fs = modern cgroups v2

unshare --pid --fork --mount-proc --uts bash
#   unshare       start a program in new namespaces
#   --pid         new process list: numbering starts at 1
#   --fork        start bash as a child, so it is born as PID 1 in the new namespace
#   --mount-proc  give the room its own /proc, so ps shows only the room's processes
#   --uts         new hostname
#   bash          the program placed in the room

echo $$                           # my own PID, as the room sees it
ps -ef                            # every process the room can see
hostname my-container             # change the hostname inside the room
hostname
```

> ⚠️ Type these one at a time. If you paste them all together, the lines after `unshare` are typed while the new bash is still starting, and get lost.

**Terminal 2: look in from outside (the host)**

```bash
hostname                          # the host's name: did it change?
pgrep -a unshare                  # find the unshare process and its real PID
pgrep -a -P <unshare-PID>         # its child = the room's bash, with its real PID
lsns -p <bash-PID>                # the namespaces (walls) of the room's bash
lsns -p $$                        # the namespaces of my normal host shell, to compare
nsenter -t <bash-PID> -u -p -m hostname   # enter the room's uts, pid and mount namespaces and run hostname inside
```

**Clean up**

```bash
exit                              # in terminal 1: leave the room; it disappears
pgrep -a unshare                  # in terminal 2: prints nothing = room is gone
```

## 4. My lab execution summary

**Machine check:** kernel `6.8.0-155-generic`, `cgroup2fs` (cgroups v2), running as `root`.

**Inside the room (terminal 1):**

```text
root@ubuntu:~$ echo $$
1
root@ubuntu:~$ ps -ef
UID          PID    PPID  C STIME TTY          TIME CMD
root           1       0  0 09:36 pts/1    00:00:00 bash
root           8       1  0 09:37 pts/1    00:00:00 ps -ef
root@ubuntu:~$ hostname my-container
root@ubuntu:~$ hostname
my-container
```

**Outside the room (terminal 2):**

```text
root@ubuntu:~$ hostname
ubuntu
root@ubuntu:~$ pgrep -a -P 18974
18975 bash

root@ubuntu:~$ lsns -p 18975          # the room's bash
        NS TYPE   NPROCS   PID USER COMMAND
4026531834 time      137     1 root /sbin/init
4026531835 cgroup    137     1 root /sbin/init
4026531837 user      137     1 root /sbin/init
4026531839 ipc       137     1 root /sbin/init
4026531840 net       137     1 root /sbin/init
4026532395 mnt         2 18974 root unshare --pid --fork --mount-proc --uts bash
4026532396 uts         2 18974 root unshare --pid --fork --mount-proc --uts bash
4026532397 pid         1 18975 root `-bash

root@ubuntu:~$ lsns -p $$             # my normal host shell
        NS TYPE   NPROCS PID USER COMMAND
4026531834 time      137   1 root /sbin/init
4026531835 cgroup    137   1 root /sbin/init
4026531836 pid       136   1 root /sbin/init
4026531837 user      137   1 root /sbin/init
4026531838 uts       130   1 root /sbin/init
4026531839 ipc       137   1 root /sbin/init
4026531840 net       137   1 root /sbin/init
4026531841 mnt       127   1 root /sbin/init

root@ubuntu:~$ nsenter -t 18975 -u -p -m hostname
my-container
```

**Clean up:** after `exit`, `pgrep -a unshare` printed nothing.

## 5. Observations

1. Inside the room, my shell was **PID 1** and `ps -ef` showed only **2 processes**. The host was running about 137.
2. Outside, the same bash was **PID 18975**. It's one process with two numbers, depending on which side of the wall you look from.
3. The hostname changed to `my-container` inside, but the host stayed `ubuntu`.
4. Comparing the two `lsns` outputs, only **3 namespaces were different** (`pid`, `uts`, `mnt`). The other 5 (`net`, `ipc`, `user`, `cgroup`, `time`) had the same numbers as the host, so they were shared.
5. The `mnt` and `uts` namespaces had **2 processes**, owned by `unshare` (PID 18974). The `pid` namespace had only **1**, the bash (PID 18975).
6. `nsenter` from outside printed `my-container`: I could step back into the room and run a command there.
7. The shell prompt kept showing `root@ubuntu` after the hostname change. The prompt is a label set when the shell started; the `hostname` command shows the real value.

## 6. Lab results

| Check | Result |
|---|---|
| Built a room without any container software | ✅ |
| Room sees only its own processes | ✅ 2 processes vs ~137 on the host |
| Room has its own hostname, host unaffected | ✅ |
| Same process found from outside with its real PID | ✅ PID 1 inside = PID 18975 outside |
| Entered the room from outside | ✅ `nsenter` |
| Room has its own network or memory limit | ❌ Not created in this lab (shared with the host), see Labs 02 and 04 |

## 7. Detailed solution explanation (RCA)

**Why did the room see only 2 processes, and why was bash PID 1?**
`--pid` created a new PID namespace. The kernel keeps a separate numbering for each PID namespace. The first process born in a new one gets number 1, and processes in it can only see other processes in the same namespace. `--mount-proc` was also needed: tools like `ps` read the `/proc` folder, so the room needed its own `/proc` showing its own namespace. Without it, `ps` would still have read the host's `/proc` and listed every host process.

**Why one process with two PIDs?**
A process is visible in its own PID namespace *and in every parent namespace above it*. The host can see everything, using its own numbering (18975). The room sees only itself, using the room's numbering (1). This is why, on a Kubernetes node, the main process of a container is PID 1 inside but has a normal PID in `ps -ef` on the node.

**Why did the hostname change only inside?**
`--uts` gave the room its own copy of the hostname. `hostname my-container` changed that copy only. The host's copy, in the original UTS namespace, was untouched.

**Why did `unshare` own the mnt and uts namespaces, but not the pid namespace? (the deeper point)**
`unshare` first moves *itself* into the new namespaces. That works for `mnt` and `uts`. But a process can never change its own PID, so a new PID namespace only applies to the **children** it creates next. That's why `--fork` is needed: `unshare` starts bash as a child, and that child is born as PID 1 in the new PID namespace. That's what `lsns` showed: mnt/uts had 2 processes (`unshare` + bash), and pid had 1 (bash only). Real container runtimes such as runc have to handle the same rule.

**Why was this not a "full" container?**
I only asked for 3 namespaces. The room still shared the host's network (`net`), so it had no IP of its own, and the host's cgroup, so it had no memory or CPU limit. A real runtime (Podman, CRI-O) also creates the network and IPC namespaces, applies a cgroup, gives the process its own root filesystem from an image, and adds security limits. Those are Labs 02–06.

**How does `kubectl exec` / `podman exec` work?**
The same way as my `nsenter` step: the runtime finds the container's main process on the node and starts a new process inside that process's namespaces.

## 8. Learnings

- **A container is a process, not a machine.** The isolation comes from the kernel's namespaces, not from a separate operating system.
- **Each namespace is a separate wall.** A container is a *chosen set* of walls, not all-or-nothing. In Kubernetes, all containers in one pod share some walls on purpose (network and IPC), which is why they can talk over `localhost`.
- **PID namespaces only affect children**, hence `--fork`. This is the reason a runtime starts the container process as a new child process.
- **`lsns` and `/proc/<pid>/ns/` are how you prove which walls a process has**, useful when debugging on a node.
- **`exec` = `nsenter`**: enter an existing process's namespaces.
- **Practical tip:** type interactive commands one at a time. Pasted lines after `unshare` were lost while the new shell started.

### Test yourself (answer from memory, then check against the RCA)

1. Why did the hostname change inside the room but not on the host?
2. Why is the same process PID 1 inside and PID 18975 outside?
3. Why does `unshare --pid` need `--fork`?
4. Which namespaces did this room *not* get, and what does that mean for it?

### 60-second interview answer: "What is a container, really?"

> "A container is a normal Linux process. The kernel gives it namespaces, which control what it can see: its own process list, hostname, mounts, network and so on. cgroups control what it can use, like CPU and memory, and it runs from an image filesystem. I proved this by hand with `unshare`: my shell was PID 1 inside the new namespace and PID 18975 on the host, the same process seen from two sides. `lsns` showed only the namespaces I asked for were new, and the rest were shared with the host. `nsenter` let me step back in, which is exactly how `kubectl exec` works."
