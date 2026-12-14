# Lab 07 · Ports, logs, volumes and signals: the four things every beginner runs into

**In one line:** I published a port and traced how outside traffic reaches the app inside, found where a container's output goes, proved that only volumes keep data, and measured why `docker stop` sometimes takes 10 seconds, which turned out to be a PID 1 rule in the kernel.

| | |
|---|---|
| **Module** | [06 Container internals](../../README.md) |
| **Builds on** | [Lab 01 namespaces (PID 1)](../lab-01-container-by-hand/README.md) · [Lab 02 exit 137](../lab-02-cgroups-oom-killer/README.md) · [Lab 03 overlayfs](../lab-03-overlayfs-container-files/README.md) · [Lab 04 networking and NAT](../lab-04-container-networking/README.md) |
| **Environment** | Ubuntu 24.04 playground with Docker 29.1.3, as root (`podman` uses the same commands) |
| **Time** | About 30 minutes |
| **Main commands** | `docker run -p / -v / --init`, `curl`, `ss`, `iptables -t nat`, `docker logs`, `docker volume`, `time docker stop` |

---

## 1. Problem statement

Four questions every beginner hits on day one:
1. The app inside a container listens on port 80. **How does a browser reach it?**
2. The app prints messages. **Where do they go?**
3. A container is deleted. **How can its data survive?**
4. `docker stop` (or deleting a pod) **sometimes takes 10 or 30 seconds. Why?**

## 2. Detailed description of the problem

| Topic | Plain meaning | Technical name |
|---|---|---|
| **Ports** | The container's port 80 is a door *inside its own flat* (its own network namespace, Lab 04). The server's port 80 is a different door. **Publishing** connects a server door to a container door | `-p 8080:80`, DNAT rule, `docker-proxy` |
| **Logs** | The app doesn't need to write a log file. Whatever it prints is caught by the runtime and saved | stdout / stderr, `docker logs`, `oc logs` |
| **Volumes** | A folder that lives **outside** the container and is plugged into it, so it isn't thrown away with the container's own layer (Lab 03) | `-v name:/path`, PersistentVolume in Kubernetes |
| **Signals** | Stopping a container is a two-step request: first a polite "please finish" (**SIGTERM**), then, after a grace period, a forced stop (**SIGKILL**) | grace period: 10 s in Docker/Podman, 30 s in Kubernetes (`terminationGracePeriodSeconds`) |

## 3. Lab setup with all commands

### Get a Linux machine (free, nothing to install)

Open **https://killercoda.com/playgrounds/scenario/ubuntu**. The Ubuntu playground has Docker.

### Part A: ports

```bash
docker run -d --name web nginx                                   # no port published
curl -s -o /dev/null -w "%{http_code}\n" --max-time 3 http://localhost:80 || echo "no answer on the server's port 80"
IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' web); echo $IP
curl -s -o /dev/null -w "%{http_code}\n" http://$IP:80           # the container's own private IP

docker run -d --name web2 -p 8080:80 nginx                       # server port 8080 → container port 80
curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080
ss -ltnp | grep 8080                                             # who is listening on 8080?
iptables -t nat -S DOCKER | grep 8080                            # the forwarding rule Docker added
```

> 💡 Wait a second after `docker run` before testing: "container started" doesn't mean "app ready" (see Observations).

### Part B: logs

```bash
docker logs web2 2>&1 | tail -3                                  # the app's output, both streams
docker inspect -f '{{.LogPath}}' web2                            # the file where the runtime saves it
tail -2 $(docker inspect -f '{{.LogPath}}' web2)
```

### Part C: volumes

```bash
# Without a volume
docker run --name temp alpine sh -c 'echo important > /data.txt'
docker rm temp
docker run --rm alpine cat /data.txt

# With a volume
docker volume create mydata
docker run --rm -v mydata:/data alpine sh -c 'echo important > /data/file.txt'
docker run --rm -v mydata:/data alpine cat /data/file.txt

# Where does it live, and is it overlay?
docker volume inspect -f '{{.Mountpoint}}' mydata
ls -l $(docker volume inspect -f '{{.Mountpoint}}' mydata)
docker run --rm -v mydata:/data alpine sh -c 'grep -E " / | /data " /proc/mounts'
```

### Part D: signals

```bash
time docker stop web2                                            # nginx
docker inspect -f '{{.State.ExitCode}}' web2

docker run -d --name sleeper alpine sleep 1000                   # sleep runs as PID 1
time docker stop sleeper
docker inspect -f '{{.State.ExitCode}}' sleeper

docker run -d --init --name sleeper2 alpine sleep 1000           # a tiny init runs as PID 1
time docker stop sleeper2
docker inspect -f '{{.State.ExitCode}}' sleeper2
```

### Clean up

```bash
docker rm -f web web2 sleeper sleeper2; docker volume rm mydata
```

## 4. My lab execution summary

**Part A: ports**

```text
root@ubuntu:~$ docker run -d --name web nginx
root@ubuntu:~$ curl -s -o /dev/null -w "%{http_code}\n" --max-time 3 http://localhost:80 || echo "no answer on the server's port 80"
000
no answer on the server's port 80
root@ubuntu:~$ echo $IP
172.17.0.2
root@ubuntu:~$ curl -s -o /dev/null -w "%{http_code}\n" http://$IP:80
200
root@ubuntu:~$ docker run -d --name web2 -p 8080:80 nginx
root@ubuntu:~$ curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080      # run immediately after docker run
000
root@ubuntu:~$ ss -ltnp | grep 8080
LISTEN 0  4096  0.0.0.0:8080  0.0.0.0:*  users:(("docker-proxy",pid=31745,fd=7))
LISTEN 0  4096     [::]:8080     [::]:*  users:(("docker-proxy",pid=31754,fd=7))
root@ubuntu:~$ iptables -t nat -S DOCKER | grep 8080
-A DOCKER ! -i docker0 -p tcp -m tcp --dport 8080 -j DNAT --to-destination 172.17.0.3:80
root@ubuntu:~$ curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080      # same test, a little later
200
```

**Part B: logs**

```text
root@ubuntu:~$ docker logs web2 | tail -3
2026/12/14 05:50:12 [notice] 1#1: using the "epoll" event method
2026/12/14 05:50:12 [notice] 1#1: nginx/1.31.11
...
2026/12/14 05:50:12 [notice] 1#1: start worker processes
/docker-entrypoint.sh: Configuration complete; ready for start up
172.17.0.1 - - [14/Dec/2026:05:52:45 +0000] "GET / HTTP/1.1" 200 896 "-" "curl/8.5.0" "-"
```

**Part C: volumes**

```text
root@ubuntu:~$ docker run --name temp alpine sh -c 'echo important > /data.txt'
root@ubuntu:~$ docker rm temp
root@ubuntu:~$ docker run --rm alpine cat /data.txt
cat: can't open '/data.txt': No such file or directory

root@ubuntu:~$ docker volume create mydata
root@ubuntu:~$ docker run --rm -v mydata:/data alpine sh -c 'echo important > /data/file.txt'
root@ubuntu:~$ docker run --rm -v mydata:/data alpine cat /data/file.txt
important

root@ubuntu:~$ docker volume inspect -f '{{.Mountpoint}}' mydata
/var/lib/docker/volumes/mydata/_data
root@ubuntu:~$ ls -l /var/lib/docker/volumes/mydata/_data
-rw-r--r-- 1 root root 10 Dec 14 05:55 file.txt
root@ubuntu:~$ docker run --rm -v mydata:/data alpine sh -c 'grep -E " / | /data " /proc/mounts'
overlay / overlay rw,relatime,lowerdir=/var/lib/docker/overlay2/l/DHU2...:/var/lib/docker/overlay2/l/MD7V...,upperdir=/var/lib/docker/overlay2/dc9b.../diff,workdir=/var/lib/docker/overlay2/dc9b.../work,nouserxattr 0 0
/dev/vda1 /data ext4 rw,relatime,discard,errors=remount-ro,commit=30 0 0
```

**Part D: signals**

```text
root@ubuntu:~$ time docker stop web2
real    0m0.133s
root@ubuntu:~$ docker inspect -f '{{.State.ExitCode}}' web2
0

root@ubuntu:~$ docker run -d --name sleeper alpine sleep 1000
root@ubuntu:~$ time docker stop sleeper
real    0m10.125s
root@ubuntu:~$ docker inspect -f '{{.State.ExitCode}}' sleeper
137

root@ubuntu:~$ docker run -d --init --name sleeper2 alpine sleep 1000
root@ubuntu:~$ time docker stop sleeper2
real    0m0.107s
root@ubuntu:~$ docker inspect -f '{{.State.ExitCode}}' sleeper2
143
```

## 5. Observations

1. Without `-p`, the server's port 80 gave **no answer** (`000`), but the container's own IP (`172.17.0.2:80`) answered **200**.
2. With `-p 8080:80`, Docker started **`docker-proxy`** listening on the server's port 8080 and added a **DNAT** rule: anything arriving at port 8080 goes to `172.17.0.3:80`.
3. The first test of `localhost:8080`, run straight after `docker run`, gave **`000`**. The same test a moment later gave **`200`**, and nginx's log showed it had still been starting up.
4. nginx's request log showed the request coming from **`172.17.0.1`** (the bridge's address), not from `localhost`.
5. `docker logs … | tail -3` printed **more than 3 lines**: nginx's notices go to **stderr** and bypassed the pipe; only **stdout** was filtered.
6. A file written without a volume was **gone** after the container was deleted. A file written to the volume was read by a **brand-new** container.
7. Inside the container, `/` was **overlay**, but `/data` (the volume) was a plain **ext4** mount of a folder under `/var/lib/docker/volumes/`.
8. `docker stop`: nginx stopped in **0.13 s** (exit 0). `sleep` took **10.1 s** (exit **137**). With `--init`, `sleep` stopped in **0.11 s** (exit **143**).

## 6. Lab results

| Check | Result |
|---|---|
| Unpublished port unreachable from the server's own port | ✅ `000` |
| Published port works, through `docker-proxy` and a DNAT rule | ✅ `200` (once nginx was ready) |
| App output captured as logs, both streams | ✅ `docker logs` |
| Data without a volume lost; data on a volume survives | ✅ |
| Volume is a plain disk mount, not overlay | ✅ `ext4` vs `overlay` |
| `sleep` as PID 1 ignores SIGTERM; `--init` fixes it | ✅ 10.1 s / 137 vs 0.11 s / 143 |

## 7. Detailed solution explanation (RCA)

**Ports: why `-p` is needed, and how it works**
The container's port 80 is inside its own network namespace (Lab 04), so it's a different door from the server's port 80. `-p 8080:80` makes Docker do two things: start a small **`docker-proxy`** listening on the server's port 8080 (this handles connections to `localhost`), and add a **DNAT** rule (**D**estination **NAT**) that rewrites the *destination* of packets arriving at port 8080 to the container's IP and port 80. This is the inward mirror of Lab 04's MASQUERADE, which rewrote the *source* of outgoing packets. In Kubernetes, the same job is done by **Services** (kube-proxy / OVN rules) and, from outside the cluster, by **NodePorts**, **Ingress** or **OpenShift Routes**.

**RCA: the first `curl` to port 8080 failed even though everything was set up**
**Symptom:** `000` straight after `docker run`, `200` a moment later. **Evidence:** the door (`docker-proxy`) and the rule (DNAT) both existed, and nginx's log showed its start-up lines. **Root cause:** **"container started" ≠ "app ready"**. `docker run` returns as soon as the process is started; nginx needed a fraction of a second more to begin listening. **Real-world match:** this is exactly why Kubernetes has **readiness probes**, so a pod receives traffic only after a check proves the app is listening.

**Logs: where they go**
The runtime connects the app's **stdout** and **stderr** to its caretaker process (the shim or conmon, Lab 05), which saves every line with a timestamp. `docker logs` / `oc logs` read that store; on Kubernetes nodes it's under `/var/log/pods/`. That's why container apps should **print to stdout/stderr** rather than write log files inside the container: files inside would sit in the writable layer and vanish with it (Lab 03). The extra lines from `| tail -3` came from **stderr**, which a pipe doesn't capture unless you add `2>&1`.

**Volumes: why data survives**
A volume is a folder **outside** the container's overlay layers, here `/var/lib/docker/volumes/mydata/_data`, **mounted directly** into the container. `/proc/mounts` proved it: `/` was `overlay`, `/data` was `ext4`. So the container's deletion throws away its writable layer but never touches the volume, and writes to a volume have **no copy-up cost**. In Kubernetes: `emptyDir` survives container restarts but not pod deletion; a **PersistentVolume** survives pod deletion.

**Signals: why `sleep` took 10 seconds**
`docker stop` sends **SIGTERM**, waits a grace period (10 s here, 30 s by default in Kubernetes), then sends **SIGKILL**.
- **nginx** handles SIGTERM, so it finished and exited cleanly: 0.13 s, exit 0.
- **`sleep` as PID 1:** the kernel gives PID 1 special protection, because on a normal host PID 1 is `systemd`, which must never die by accident. **For PID 1, the kernel skips the default action of a signal; a signal only has an effect if the program installed a handler for it.** `sleep` installs none, so SIGTERM did nothing. After 10 s, SIGKILL (which can't be ignored) stopped it: **128 + 9 = 137**.
- **With `--init`**, a tiny init program (`docker-init`, based on `tini`) is PID 1. It handles signals and forwards SIGTERM to `sleep`, which is now an ordinary process (PID 2), so the default action applies: **128 + 15 = 143**.

**137 does not always mean "out of memory"**
In Lab 02, 137 came from the **OOM killer**. Here, the same 137 came from the **grace-period SIGKILL**. In Kubernetes, check the termination **reason**: `OOMKilled` means memory; `Error` with 137 usually means the app didn't stop in time (or something else sent SIGKILL).

**Real-world match: "my pod takes 30 seconds to delete"**
The app runs as PID 1 and ignores SIGTERM. Common causes: a shell-form entrypoint (`sh -c "app"`), where the shell is PID 1 and doesn't forward signals; or an app with no SIGTERM handler. Fixes: handle SIGTERM in the app, use the exec form (`exec app` / JSON-array `CMD`), or run an init such as `tini`.

## 8. Learnings

- **Ports:** a container's port is inside its own network. Publishing (`-p`) = a proxy + a **DNAT** rule; in Kubernetes, Services, Ingress and Routes do this job.
- **"Started" ≠ "ready"**, hence readiness probes.
- **Logs:** apps should print to stdout/stderr; the runtime saves it; `docker logs` / `oc logs` read it. Use `2>&1` to filter both streams.
- **Volumes:** a plain mount from outside the container, not overlay, so data survives the container and avoids copy-up.
- **Stop = SIGTERM, then SIGKILL after a grace period.**
- **PID 1 ignores signals it has no handler for.** That's why a bare `sleep` took 10 s. An init (`--init` / `tini`) or a SIGTERM handler fixes it.
- **Exit 143 = stopped by SIGTERM (clean). Exit 137 = SIGKILL, from the OOM killer *or* from an expired grace period.** Check the reason.

### Test yourself (answer from memory, then check against the RCA)

1. Why couldn't the server's port 80 reach nginx without `-p`? What two things does `-p 8080:80` create?
2. Your first request to a new container fails and the next one works. What's the root cause, and what Kubernetes feature prevents it?
3. Where should a container app write its logs, and why not to a file inside the container?
4. Why did `/data` show `ext4` while `/` showed `overlay`, and what does that mean for the data?
5. Why did `sleep` take 10 seconds to stop, and why did `--init` fix it?
6. A pod shows exit code 137. Name two different causes and how you'd tell them apart.

### 60-second interview answer: "A pod takes 30 seconds to terminate. Why, and how do you fix it?"

> "Deleting a pod sends SIGTERM, waits `terminationGracePeriodSeconds` (30 by default), then sends SIGKILL. If it always takes the full 30 seconds, the app isn't exiting on SIGTERM. A very common reason is PID 1: the kernel doesn't apply default signal actions to PID 1, so a process with no SIGTERM handler, or a shell entrypoint that doesn't forward signals, simply ignores it. I reproduced this: `sleep` as PID 1 took 10.1 seconds and exited 137, while with `--init` it stopped in 0.1 seconds with 143. The fix is to handle SIGTERM in the app, use the exec form of the entrypoint, or run an init like tini. And I'd check the reason on any 137: `OOMKilled` means memory, while `Error` with 137 means it was force-killed after the grace period."
