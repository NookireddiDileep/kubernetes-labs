# Lab 05 · Who does what: the runtime chain, and finding Labs 01–04 inside a real container

**In one line:** I started a real container with Docker, traced the chain of programs that created it and keeps it alive, then found on the host every piece I had built by hand in Labs 01–04 (its namespaces, its cgroup, its overlay mount, its network cable), and proved the container survives a restart of its runtime.

| | |
|---|---|
| **Module** | [06 Container internals](../../README.md) |
| **Builds on** | [Lab 01 namespaces](../lab-01-container-by-hand/README.md) · [Lab 02 cgroups](../lab-02-cgroups-oom-killer/README.md) · [Lab 03 overlayfs](../lab-03-overlayfs-container-files/README.md) · [Lab 04 networking](../lab-04-container-networking/README.md) |
| **Related** | [R13 §6 How Kubernetes pulls and runs an image](../../../reference/R13-container-images-and-oci.md) |
| **Environment** | Ubuntu 24.04 playground with Docker 29.1.3 (containerd + runc), as root |
| **Time** | About 30 minutes |
| **Main commands** | `docker run/inspect/update/exec`, `ps --forest`, `lsns`, `/proc/<pid>/cgroup`, `/proc/<pid>/mounts`, `nsenter`, `iptables` |

---

## 1. Problem statement

In Labs 01–04 I was the container runtime. In real life, several programs do that job. **Which program does what? Where do my hand-built pieces show up in a real container? And why can the runtime restart without killing the containers?**

## 2. Detailed description of the problem

A container runtime is a **chain of programs**, each with one job, like a building company:

| Program | Building-company role | Its job |
|---|---|---|
| `docker` (CLI) | The customer | Sends the request ("run nginx") |
| `dockerd` | Reception desk | Takes the request; manages images, networks, volumes |
| `containerd` | Project manager | Manages container lifecycles; Kubernetes can talk to it directly |
| `containerd-shim-runc-v2` | Caretaker who stays with each flat | One per container: keeps it running, holds its exit code and output |
| `runc` | The builder | Creates the namespaces, cgroup and mounts, starts the app, **then exits** |

**On Kubernetes and OpenShift**, the chain is: kubelet → CRI-O (or containerd) → conmon (CRI-O's caretaker) or containerd-shim → runc / crun. The jobs are the same.

## 3. Lab setup with all commands

### Get a Linux machine (free, nothing to install)

Open **https://killercoda.com/playgrounds/scenario/ubuntu**. The Ubuntu playground has Docker installed. Any Linux machine with Docker works the same way.

### Step 1: is Docker here?

```bash
docker version --format '{{.Server.Version}}'
systemctl is-active docker containerd
```

### Step 2: start a real container and get its real PID

```bash
docker run -d --name web nginx                       # -d = run in the background
docker ps
PID=$(docker inspect -f '{{.State.Pid}}' web); echo $PID   # nginx's real PID on the host
```

### Step 3: the chain of processes

```bash
ps -ef --forest | grep -E "containerd-shim|nginx" | grep -v grep   # process tree
ps -o pid,ppid,cmd -p $(ps -o ppid= -p $PID)                       # nginx's parent, and the parent's parent
pgrep -a runc                                                      # is runc still running?
```

### Step 4: the walls (Lab 01)

```bash
lsns -p $PID
```

### Step 5: the meter (Lab 02)

```bash
cat /proc/$PID/cgroup                                  # which cgroup nginx is in
CG=/sys/fs/cgroup$(cut -d: -f3 /proc/$PID/cgroup)      # that cgroup's folder
cat $CG/memory.max                                     # current limit
docker update --memory 100m --memory-swap 100m web     # ask Docker for a 100 MB limit
cat $CG/memory.max                                     # what Docker wrote
```

### Step 6: the files (Lab 03)

```bash
head -1 /proc/$PID/mounts                              # the container's "/" as the kernel sees it
docker exec web sh -c 'echo hello > /tmp/hello.txt'    # write a file inside the container
UPPER=$(grep -o 'upperdir=[^,]*' /proc/$PID/mounts | head -1 | cut -d= -f2)
ls -l $UPPER/tmp                                       # find it in the writable layer on the host
```

### Step 7: the cable (Lab 04)

```bash
docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' web   # container IP
ip link show master docker0                    # host ends of the cables plugged into Docker's switch
nsenter -t $PID -n ip addr show eth0           # enter only the container's network namespace
iptables -t nat -S POSTROUTING | grep -i masq  # Docker's NAT rule
```

### Step 8: does the container survive a containerd restart?

```bash
systemctl restart containerd
sleep 3
ps -o pid,ppid,cmd -p $PID
docker ps
```

### Step 9: clean up

```bash
docker rm -f web
```

## 4. My lab execution summary

**Steps 1–2**

```text
root@ubuntu:~$ docker version --format '{{.Server.Version}}'
29.1.3
root@ubuntu:~$ systemctl is-active docker containerd
active
active
root@ubuntu:~$ docker run -d --name web nginx
Unable to find image 'nginx:latest' locally
latest: Pulling from library/nginx
40748add9f4f: Pull complete
df7e987f4725: Pull complete
0f46490caf80: Pull complete
5dfd90f4cd43: Pull complete
c745cb659b7c: Pull complete
36f6fd318124: Pull complete
b13b36941fe7: Pull complete
Status: Downloaded newer image for nginx:latest
048a1a586e72650d2b7e8881de9d17c9c7ac1ca43cfc9dc78583680715a09c1a
root@ubuntu:~$ PID=$(docker inspect -f '{{.State.Pid}}' web); echo $PID
7021
```

**Step 3: the chain**

```text
root@ubuntu:~$ ps -ef --forest | grep -E "containerd-shim|nginx" | grep -v grep
root        6998       1  0 23:17 ?   00:00:00 /usr/bin/containerd-shim-runc-v2 -namespace moby -id 048a1a586e72... -address /run/containerd/containerd.sock
root        7021    6998  0 23:17 ?   00:00:00  \_ nginx: master process nginx -g daemon off;
message+    7073    7021  0 23:17 ?   00:00:00      \_ nginx: worker process
root@ubuntu:~$ ps -o pid,ppid,cmd -p $(ps -o ppid= -p $PID)
    PID    PPID CMD
   6998       1 /usr/bin/containerd-shim-runc-v2 -namespace moby -id 048a1a586e72...
root@ubuntu:~$ pgrep -a runc
root@ubuntu:~$
```

**Step 4: the walls**

```text
root@ubuntu:~$ lsns -p $PID
        NS TYPE   NPROCS   PID USER COMMAND
4026531834 time      136     1 root /sbin/init
4026531837 user      136     1 root /sbin/init
4026532399 mnt         2  7021 root nginx: master process nginx -g daemon off;
4026532400 uts         2  7021 root nginx: master process nginx -g daemon off;
4026532401 ipc         2  7021 root nginx: master process nginx -g daemon off;
4026532402 pid         2  7021 root nginx: master process nginx -g daemon off;
4026532403 cgroup      2  7021 root nginx: master process nginx -g daemon off;
4026532404 net         2  7021 root nginx: master process nginx -g daemon off;
```

**Step 5: the meter**

```text
root@ubuntu:~$ cat /proc/$PID/cgroup
0::/system.slice/docker-048a1a586e72650d2b7e8881de9d17c9c7ac1ca43cfc9dc78583680715a09c1a.scope
root@ubuntu:~$ cat $CG/memory.max
max
root@ubuntu:~$ docker update --memory 100m --memory-swap 100m web
web
root@ubuntu:~$ cat $CG/memory.max
104857600
```

**Step 6: the files** (lower layers shortened)

```text
root@ubuntu:~$ head -1 /proc/$PID/mounts
overlay / overlay rw,relatime,lowerdir=/var/lib/docker/overlay2/l/PEY4...:/var/lib/docker/overlay2/l/LJ6F...:(8 lower layers in total),upperdir=/var/lib/docker/overlay2/14943a8d.../diff,workdir=/var/lib/docker/overlay2/14943a8d.../work,nouserxattr 0 0
root@ubuntu:~$ docker exec web sh -c 'echo hello > /tmp/hello.txt'
root@ubuntu:~$ ls -l $UPPER/tmp
total 4
-rw-r--r-- 1 root root 6 Dec 13 23:27 hello.txt
```

**Step 7: the cable**

```text
root@ubuntu:~$ docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' web
172.17.0.2
root@ubuntu:~$ ip link show master docker0
4: vethf23165e@if2: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1454 qdisc noqueue master docker0 state UP mode DEFAULT group default
root@ubuntu:~$ nsenter -t $PID -n ip addr show eth0
2: eth0@if4: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1454 qdisc noqueue state UP group default
    inet 172.17.0.2/16 brd 172.17.255.255 scope global eth0
root@ubuntu:~$ iptables -t nat -S POSTROUTING | grep -i masq
-A POSTROUTING -s 172.17.0.0/16 ! -o docker0 -j MASQUERADE
```

**Step 8: containerd restarted**

```text
root@ubuntu:~$ systemctl restart containerd
root@ubuntu:~$ ps -o pid,ppid,cmd -p $PID
    PID    PPID CMD
   7021    6998 nginx: master process nginx -g daemon off;
root@ubuntu:~$ docker ps
CONTAINER ID   IMAGE     COMMAND                  CREATED         STATUS         PORTS     NAMES
048a1a586e72   nginx     "/docker-entrypoint.…"   9 minutes ago   Up 9 minutes   80/tcp    web
```

## 5. Observations

1. nginx's parent was **`containerd-shim-runc-v2`** (PID 6998), and **the shim's parent was PID 1 (systemd), not containerd**.
2. **No `runc` process** was running.
3. The shim's command line showed `-namespace moby` (Docker's area inside containerd) and the full container ID.
4. The real container had **6 new namespaces** (`mnt`, `uts`, `ipc`, `pid`, `cgroup`, `net`). Only `user` and `time` were shared with the host. My Lab 01 room had 3.
5. The nginx worker ran as host user `message+`. That's UID 101, the UID nginx uses inside its image, which on this host happens to be the `messagebus` user.
6. The container's cgroup was `/system.slice/docker-<id>.scope`. `docker update --memory 100m` changed its `memory.max` from `max` to **`104857600`**, the same value I wrote by hand in Lab 02.
7. The container's `/` was an **overlay** mount with **8 `lowerdir`s** (the 7 image layers pulled, plus Docker's init layer), one `upperdir` and one `workdir`. The file written with `docker exec` appeared in `upperdir/tmp` on the host.
8. The container's `eth0@if4` and the host's `vethf23165e@if2` (plugged into `docker0`) are the two ends of one veth cable. Docker's NAT rule had the same shape as the one I wrote in Lab 04.
9. After `systemctl restart containerd`, nginx kept **the same PID (7021) and the same parent (6998)**, and `docker ps` still showed it up for 9 minutes.

## 6. Lab results

| Check | Result |
|---|---|
| Traced the chain: shim → nginx, shim parented to PID 1 | ✅ |
| Showed runc exits after creating the container | ✅ no runc process |
| Found the namespaces (Lab 01) | ✅ 6 new, user and time shared |
| Found the cgroup and saw Docker write the limit (Lab 02) | ✅ `max` → `104857600` |
| Found the overlay mount and the writable layer (Lab 03) | ✅ `hello.txt` in `upperdir` |
| Found the veth, bridge and NAT rule (Lab 04) | ✅ `eth0@if4` ↔ `vethf23165e@if2` on `docker0` |
| Container survived a containerd restart | ✅ same PID and parent |

## 7. Detailed solution explanation (RCA)

**Who does what**
- `docker` sends the request to **`dockerd`**, which prepares the image, network and volumes and asks **`containerd`** to create the container.
- containerd starts a **shim** for that container. The shim calls **`runc`**.
- runc reads the container's specification (an OCI `config.json`), creates the namespaces, cgroup and mounts (everything from Labs 01–04), starts the app as the first process inside, and **exits**. That's why `pgrep runc` found nothing.
- The **shim stays** for the container's whole life. It's the app's parent: it collects the exit code when the app stops, keeps its output streams, and is how containerd talks to the container.

**Why the shim's parent is PID 1, and why that matters**
The shim **detaches from containerd** when it starts, so the kernel hands it to PID 1. Nothing in the container depends on containerd or dockerd staying up. In Step 8, containerd restarted and nginx kept running with the same PID and parent. On a Kubernetes node, the same design means **the container runtime can be restarted or upgraded without restarting every pod**. CRI-O does the same with **conmon**: one conmon per container, which survives a CRI-O restart.

**Why 6 namespaces and not 8**
Docker creates `mnt`, `uts`, `ipc`, `pid`, `net` and `cgroup` for every container. It doesn't create a `user` namespace unless configured to, so **UIDs inside the container are the same numbers as on the host**. That's why the nginx worker (UID 101 in the image) showed up as the host's UID 101, `messagebus`. It's also why "root in a container" is real root on the host unless other protections apply, which is the subject of Lab 06.

**Docker didn't invent anything new**
- `docker run --memory` = write a number into the container cgroup's `memory.max` (Lab 02).
- The container's filesystem = an overlay mount of read-only image layers + one writable `upperdir` (Lab 03). Docker adds a small init layer for files it manages such as `/etc/hosts` and `/etc/resolv.conf`.
- Container networking = a network namespace, a veth pair, a bridge (`docker0`), a default route and a MASQUERADE rule (Lab 04). The `@ifN` suffix shows each end's partner: `eth0@if4` pairs with host interface 4, and `vethf23165e@if2` with the container's interface 2.

**How to find a container's pieces on any node**
Get the container's host PID, then:

| Piece | Command |
|---|---|
| Namespaces | `lsns -p <PID>` |
| cgroup and limits | `cat /proc/<PID>/cgroup`, then `memory.max`, `memory.events` in that folder |
| Root filesystem | `head -1 /proc/<PID>/mounts` (or `findmnt -N <PID> /`) |
| Network | `nsenter -t <PID> -n ip addr`, and the host-side veth with `ip link` |

On an OpenShift/CRI-O node, get the PID with `crictl inspect <container-id>` and the same commands apply.

## 8. Learnings

- **runc builds and leaves; the shim stays.** No runc process is normal for a running container.
- **The shim belongs to PID 1, not the runtime**, so containers survive runtime restarts. CRI-O's conmon does the same.
- **A real container is a set of 6 namespaces + a cgroup + an overlay root + a veth on a bridge.** All four are the pieces I built by hand.
- **`docker run --memory`, `docker exec` and Docker networking are thin layers over kernel features**: a number in `memory.max`, `nsenter`, and veth + bridge + NAT.
- **Without a user namespace, container UIDs are host UIDs.**
- **The host PID unlocks everything.** From it, I can see a container's namespaces, cgroup, mounts and network with standard Linux tools, with no container tools needed.

### Test yourself (answer from memory, then check against the RCA)

1. After a container starts, which processes remain, and which one exits?
2. Why is the shim's parent PID 1, and what does that let you do safely on a node?
3. A real Docker container had 6 new namespaces. Which two were shared with the host, and what is the security effect of one of them?
4. `docker update --memory 100m` changed which file, to what value?
5. Given only a container's host PID, how do you find its cgroup, root filesystem and IP address?

### 60-second interview answer: "What happens when you run a container, and what keeps it alive?"

> "The client asks the daemon (dockerd, or the kubelet via CRI), which asks containerd or CRI-O. That starts a small per-container caretaker, the containerd shim or conmon, which calls runc. runc reads the OCI spec, creates the namespaces (mnt, uts, ipc, pid, net, cgroup), puts the process in a cgroup with its limits, mounts the overlay root filesystem, starts the app, and exits. The shim stays as the app's parent and holds its exit code and output. Because the shim is reparented to PID 1, the runtime can restart without killing containers. I proved that by restarting containerd: nginx kept the same PID and parent. On the host, I found every piece with standard tools from the container's PID: `lsns`, `/proc/<pid>/cgroup` where `docker update --memory` had written `104857600`, the overlay line in `/proc/<pid>/mounts`, and the veth pair on `docker0` with Docker's MASQUERADE rule."
