# Lab 06 · Container security: why "root" in a container usually isn't all-powerful, and when it is

**In one line:** I showed that root inside a container is still UID 0, then tested each lock that holds it back (capabilities, seccomp, AppArmor), removed them all with `--privileged` and read the host's own disk, and finally used a user namespace to be root with every capability while still being refused on the host.

| | |
|---|---|
| **Module** | [06 Container internals](../../README.md) |
| **Builds on** | [Lab 05](../lab-05-runtime-chain/README.md): a Docker container had no user namespace, so its UIDs were host UIDs |
| **Environment** | Ubuntu 24.04 playground with Docker 29.1.3, as root. Ubuntu uses **AppArmor**; RHEL and OpenShift nodes use **SELinux** for the same job |
| **Time** | About 30 minutes |
| **Main commands** | `/proc/self/status`, `capsh --decode`, `docker run --cap-add / --security-opt / --privileged / -v`, `unshare --user` |

---

## 1. Problem statement

A container's root user is **UID 0, the same as root on the host** (Lab 05). So what stops it from rebooting the server, changing the network or reading the host's disks? And what happens when those protections are removed?

## 2. Detailed description of the problem

Several **separate locks** protect the host. Each blocks different things, and **every one has to say yes** for an action to go through:

| Lock | Plain meaning | What it blocks |
|---|---|---|
| **Capabilities** | Root's master key cut into about 41 small keys. A container gets only some of them | Changing the network, mounting, loading kernel modules, rebooting, changing the clock… |
| **seccomp** | A list of forbidden requests (system calls) a program may make to the kernel | Dangerous or rarely needed kernel calls |
| **AppArmor** (Ubuntu) / **SELinux** (RHEL, OpenShift) | Labels on every process and file, plus rules for which may touch which | Actions the other locks would allow, but the label policy doesn't |
| **no_new_privs** | "You may never gain more power than you started with" | Gaining privileges through setuid programs |
| **User namespace** | Root inside is mapped to an ordinary user outside | Everything on the host, even with every capability inside |

**On OpenShift**, **SCCs (Security Context Constraints)** decide which of these locks a pod gets. The default, **`restricted-v2`**, drops **all** capabilities (only `NET_BIND_SERVICE` may be added back), uses the runtime's default seccomp profile, sets `allowPrivilegeEscalation: false` (no_new_privs), applies SELinux labels, forbids `privileged` and `hostPath`, and runs every pod as a **random non-root UID**.

## 3. Lab setup with all commands

### Get a Linux machine (free, nothing to install)

Open **https://killercoda.com/playgrounds/scenario/ubuntu**. The Ubuntu playground has Docker. Part B4 reads the host's disk from a container and Part C changes a kernel setting, so **only do this on a throwaway machine**.

### Part A: capabilities

```bash
grep CapEff /proc/self/status                                  # host root's effective capabilities (a bitmap)
capsh --decode=$(grep CapEff /proc/self/status | awk '{print $2}')   # turn the bitmap into names
docker run --rm alpine sh -c 'id; grep CapEff /proc/self/status'     # container root's capabilities
capsh --decode=<number-from-the-container>
docker run --rm alpine hostname test-name                      # needs cap_sys_admin
docker run --rm --cap-add SYS_ADMIN alpine sh -c 'hostname test-name && hostname'   # give just that key
```

### Part B: seccomp, AppArmor and `--privileged`

```bash
docker info --format '{{.SecurityOptions}}'                    # which locks Docker uses
docker run --rm alpine grep -E 'Seccomp|NoNewPrivs' /proc/self/status
docker run --rm alpine cat /proc/self/attr/current             # the AppArmor profile

docker run --rm --cap-add SYS_ADMIN alpine mount -t tmpfs none /mnt                 # key given, will it mount?
docker run --rm --cap-add SYS_ADMIN --security-opt apparmor=unconfined alpine sh -c 'mount -t tmpfs none /mnt && echo MOUNTED'

docker run --rm alpine sh -c 'ls /dev | wc -l'                 # devices a normal container sees
docker run --rm --privileged alpine sh -c 'grep -E "CapEff|Seccomp:" /proc/self/status; cat /proc/self/attr/current; ls /dev | wc -l'

DISK=$(findmnt -n -o SOURCE /); echo $DISK                     # the host's main disk
docker run --rm --privileged alpine sh -c "mount $DISK /mnt && cat /mnt/etc/hostname && ls /mnt/root"
```

### Part C: the user namespace

```bash
# Container root writing into a shared host folder (like a Kubernetes hostPath)
docker run --rm -v /etc:/host-etc alpine sh -c 'echo hi > /host-etc/from-container.txt'
ls -l /etc/from-container.txt

# Ubuntu 24.04 blocks user namespaces for normal users by default; relax it on this throwaway machine
sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
useradd -m demo                                               # an ordinary user

# As demo: become root inside a user namespace, then try to write to the host's /etc
su - demo -c 'id; unshare --user --map-root-user sh -c "id; cat /proc/self/uid_map; grep CapEff /proc/self/status; touch /etc/from-userns.txt"'
```

### Clean up

```bash
rm /etc/from-container.txt
userdel -r demo
sysctl -w kernel.apparmor_restrict_unprivileged_userns=1
```

## 4. My lab execution summary

**Part A: capabilities**

```text
root@ubuntu:~$ grep CapEff /proc/self/status
CapEff: 000001ffffffffff
root@ubuntu:~$ capsh --decode=000001ffffffffff
0x000001ffffffffff=cap_chown,cap_dac_override,cap_dac_read_search,cap_fowner,cap_fsetid,cap_kill,cap_setgid,cap_setuid,cap_setpcap,cap_linux_immutable,cap_net_bind_service,cap_net_broadcast,cap_net_admin,cap_net_raw,cap_ipc_lock,cap_ipc_owner,cap_sys_module,cap_sys_rawio,cap_sys_chroot,cap_sys_ptrace,cap_sys_pacct,cap_sys_admin,cap_sys_boot,cap_sys_nice,cap_sys_resource,cap_sys_time,cap_sys_tty_config,cap_mknod,cap_lease,cap_audit_write,cap_audit_control,cap_setfcap,cap_mac_override,cap_mac_admin,cap_syslog,cap_wake_alarm,cap_block_suspend,cap_audit_read,cap_perfmon,cap_bpf,cap_checkpoint_restore

root@ubuntu:~$ docker run --rm alpine sh -c 'id; grep CapEff /proc/self/status'
uid=0(root) gid=0(root) groups=0(root),...
CapEff: 00000000a80425fb
root@ubuntu:~$ capsh --decode=00000000a80425fb
0x00000000a80425fb=cap_chown,cap_dac_override,cap_fowner,cap_fsetid,cap_kill,cap_setgid,cap_setuid,cap_setpcap,cap_net_bind_service,cap_net_raw,cap_sys_chroot,cap_mknod,cap_audit_write,cap_setfcap

root@ubuntu:~$ docker run --rm alpine hostname test-name
hostname: sethostname: Operation not permitted
root@ubuntu:~$ docker run --rm --cap-add SYS_ADMIN alpine sh -c 'hostname test-name && hostname'
test-name
```

**Part B: seccomp, AppArmor, `--privileged`**

```text
root@ubuntu:~$ docker info --format '{{.SecurityOptions}}'
[name=apparmor name=seccomp,profile=builtin name=cgroupns]
root@ubuntu:~$ docker run --rm alpine grep -E 'Seccomp|NoNewPrivs' /proc/self/status
NoNewPrivs:     0
Seccomp:        2
Seccomp_filters:        1
root@ubuntu:~$ docker run --rm alpine cat /proc/self/attr/current
docker-default (enforce)

root@ubuntu:~$ docker run --rm --cap-add SYS_ADMIN alpine mount -t tmpfs none /mnt
mount: mounting none on /mnt failed: Permission denied
root@ubuntu:~$ docker run --rm --cap-add SYS_ADMIN --security-opt apparmor=unconfined alpine sh -c 'mount -t tmpfs none /mnt && echo MOUNTED'
MOUNTED

root@ubuntu:~$ docker run --rm alpine sh -c 'ls /dev | wc -l'
15
root@ubuntu:~$ docker run --rm --privileged alpine sh -c 'grep -E "CapEff|Seccomp:" /proc/self/status; cat /proc/self/attr/current; ls /dev | wc -l'
CapEff: 000001ffffffffff
Seccomp:        0
unconfined
180

root@ubuntu:~$ DISK=$(findmnt -n -o SOURCE /); echo $DISK
/dev/vda1
root@ubuntu:~$ docker run --rm --privileged alpine sh -c "mount $DISK /mnt && cat /mnt/etc/hostname && ls /mnt/root"
ubuntu
filesystem
```

**Part C: the user namespace**

```text
root@ubuntu:~$ docker run --rm -v /etc:/host-etc alpine sh -c 'echo hi > /host-etc/from-container.txt'
root@ubuntu:~$ ls -l /etc/from-container.txt
-rw-r--r-- 1 root root 3 Dec 14 00:03 /etc/from-container.txt

root@ubuntu:~$ sysctl -w kernel.apparmor_restrict_unprivileged_userns=0
kernel.apparmor_restrict_unprivileged_userns = 0
root@ubuntu:~$ useradd -m demo
root@ubuntu:~$ su - demo -c 'id; unshare --user --map-root-user sh -c "id; cat /proc/self/uid_map; grep CapEff /proc/self/status; touch /etc/from-userns.txt"'
uid=1001(demo) gid=1001(demo) groups=1001(demo)
uid=0(root) gid=0(root) groups=0(root)
         0       1001          1
CapEff: 000001ffffffffff
touch: cannot touch '/etc/from-userns.txt': Permission denied
```

## 5. Observations

1. Container root was **UID 0**, but had **14 capabilities** against host root's **41**. Missing included `cap_sys_admin`, `cap_net_admin`, `cap_sys_module`, `cap_sys_boot`, `cap_sys_time`, `cap_sys_ptrace` and `cap_dac_read_search`.
2. Changing the hostname failed (`Operation not permitted`) until `--cap-add SYS_ADMIN`.
3. Docker's default locks: **seccomp filtering** (`Seccomp: 2`), **AppArmor `docker-default` enforcing**, and a private cgroup namespace. **`NoNewPrivs` was 0**: Docker doesn't set it by default.
4. With `SYS_ADMIN` given, `mount` **still failed** (`Permission denied`). It only worked once AppArmor was also switched off.
5. `--privileged` gave **all 41 capabilities**, **seccomp off** (`0`), **AppArmor `unconfined`**, and **180 devices** in `/dev` instead of 15.
6. A privileged container **mounted the host's disk** (`/dev/vda1`) and read the host's hostname and `/root` folder.
7. A container with the host's `/etc` shared in wrote a file there owned by **real `root`** on the host.
8. In a user namespace, the ordinary user `demo` (UID 1001) became **root with all 41 capabilities**, with UID map `0 → 1001`, yet writing to the host's `/etc` was **denied**.

## 6. Lab results

| Check | Result |
|---|---|
| Container root is UID 0 but has fewer capabilities | ✅ 14 of 41 |
| Missing capability blocks an action; adding it allows it | ✅ hostname |
| Locks stack: capability given, AppArmor still denies | ✅ mount denied, then allowed when unconfined |
| `--privileged` removes every lock | ✅ 41 caps, seccomp 0, unconfined, 180 devices |
| Privileged container reaches the host's disk | ✅ `/dev/vda1` mounted, host files read |
| Container root writes shared host files as real root | ✅ file owned by `root` |
| User namespace: root with all capabilities, still powerless on the host | ✅ `Permission denied` |

## 7. Detailed solution explanation (RCA)

**Why UID 0 isn't all-powerful: capabilities**
Linux doesn't give root its powers by UID alone. It checks **capabilities**, about 41 separate keys. Docker gives containers 14 of them by default and keeps back the dangerous ones. `sethostname()` needs `cap_sys_admin`, so it failed until that one key was added. `cap_sys_admin` is a huge catch-all, so adding it to fix one small thing gives far more than intended. OpenShift's `restricted-v2` drops **all** capabilities by default.

**Why `mount` still failed with the capability: locks stack**
After the capability check, **AppArmor's `docker-default` profile** also checks the action, and its rules deny `mount`. Each lock is checked separately and all must allow it. **Debugging rule:** if an action fails even though the capability is there, look next at AppArmor/SELinux and seccomp. On RHEL/OpenShift nodes, SELinux denials are recorded in the audit log (`ausearch -m avc -ts recent`).

**What `--privileged` really does**
It removes every lock at once: all capabilities, no seccomp, no AppArmor/SELinux confinement, and **every host device** in `/dev`. With the host's disk device visible and `cap_sys_admin` available, mounting `/dev/vda1` gave full access to the host's files. A privileged container's root **is** the host's root. In Kubernetes, `privileged: true` is the single most dangerous pod setting, which is why OpenShift only allows it through the `privileged` SCC, for system components such as storage drivers, network plugins and node agents.

**Why sharing host folders is dangerous without a user namespace**
Without a user namespace, container UID 0 is host UID 0 (Lab 05). A shared host folder (`-v`, or a Kubernetes `hostPath`) can therefore be written as real root, as the `root`-owned file in `/etc` showed. OpenShift's `restricted-v2` forbids `hostPath` and runs pods as a random non-root UID, so even if a folder were shared, it couldn't be written as root.

**Why the user namespace made root harmless**
The UID map `0 1001 1` means "UID 0 inside is UID 1001 outside". Inside, the process had all 41 capabilities, but **capabilities in a user namespace only apply to things that namespace owns**. The host's `/etc` belongs to the real root outside. When the write reached it, the kernel checked it as UID 1001 and refused. This is how rootless Podman works, and it's what Kubernetes user-namespaced pods (`hostUsers: false`) use: root inside the pod, an unprivileged UID on the node.

**`no_new_privs`**
`NoNewPrivs: 0` means a program in the container could still gain privileges, for example by running a setuid binary. Kubernetes' `allowPrivilegeEscalation: false`, which `restricted-v2` enforces, sets it to 1.

## 8. Learnings

- **Root's power = its capabilities, not its UID.** A container's root has 14 of 41 by default; OpenShift `restricted-v2` gives none.
- **Security locks stack:** capabilities, seccomp, AppArmor/SELinux, no_new_privs. Every one must allow an action. If adding a capability doesn't fix it, check the next lock.
- **`--privileged` = all locks off + all host devices = host root.** I proved it by mounting the host's disk from a container.
- **No user namespace + a shared host folder = writing host files as real root.**
- **A user namespace makes root harmless outside**: all capabilities inside, an ordinary UID to the host.
- **OpenShift SCCs are policy over these same kernel features.** `restricted-v2` = drop all capabilities, default seccomp, SELinux labels, no privilege escalation, no privileged, no `hostPath`, random non-root UID.

### Test yourself (answer from memory, then check against the RCA)

1. Container root is UID 0. Why can't it change the hostname by default?
2. You add `SYS_ADMIN` and `mount` still fails. What do you check next, on Ubuntu and on RHEL/OpenShift?
3. Name four things `--privileged` changes, and how I used it to reach the host.
4. In the user namespace I had all 41 capabilities. Why couldn't I write to `/etc`?
5. Which `restricted-v2` settings would have stopped each attack in this lab?

### 60-second interview answer: "Is root in a container the same as root on the host?"

> "By UID, yes, unless a user namespace is used. But root's power comes from capabilities, and a container gets only about 14 of 41. Seccomp filters system calls, AppArmor or SELinux adds label rules, and no_new_privs stops privilege gains, and every lock has to allow an action. I tested each: the hostname change failed without `SYS_ADMIN`; with it, mount was still blocked by AppArmor. Then `--privileged` removed everything (41 caps, seccomp off, unconfined, 180 devices), and I mounted the host's disk from inside the container. That's why OpenShift's `restricted-v2` SCC drops all capabilities, blocks privilege escalation, forbids privileged and `hostPath`, and runs pods as a random non-root UID. Finally, with a user namespace I was root with all 41 capabilities, yet couldn't write the host's `/etc`, because UID 0 inside mapped to 1001 outside. That's the model behind rootless Podman and user-namespaced pods."
