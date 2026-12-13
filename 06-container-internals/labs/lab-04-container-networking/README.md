# Lab 04 · Container networking from scratch: cables, a switch, and the road to the internet

**In one line:** I built two "containers" with their own private networks, connected them with virtual cables and a virtual switch, broke the connection in three different ways, diagnosed each from the evidence, and finally gave them internet access, the same way Docker, Podman and many Kubernetes network plugins do.

| | |
|---|---|
| **Module** | [06 Container internals](../../README.md) |
| **Builds on** | [Lab 01](../lab-01-container-by-hand/README.md): my first room shared the host's network (no `net` namespace). This lab gives each room its own |
| **Related** | [R01 Networking end to end](../../../reference/R01-networking-end-to-end.md) covers how Kubernetes (CNI, Services, DNS) builds on this |
| **Environment** | Ubuntu 24.04 playground, as root |
| **Time** | About 45 minutes |
| **Main commands** | `ip netns`, `ip link`, `ip addr`, `ip route`, `bridge link`, `sysctl`, `iptables` |

---

## 1. Problem statement

How does a container get its own IP address, how do two containers on the same server talk to each other, how does a container reach the internet, and **why does each of these sometimes fail?**

## 2. Detailed description of the problem

A real container gets a **network namespace**: a private, **completely empty** network stack with its own interfaces, IP addresses, routing table and firewall rules. Nothing is connected at the start. Something (the container runtime or a Kubernetes CNI plugin) has to wire it up.

Linux has two virtual devices for that:

| Real world | Linux | What it does |
|---|---|---|
| A network cable | **veth pair** | A virtual cable with two ends. What goes in one end comes out the other. One end goes inside the container, the other stays on the host |
| A network switch | **bridge** | A virtual switch on the host. Each container's cable plugs into it, so containers on the same server can reach each other |

To reach the internet, three more things are needed:

| Piece | Plain meaning |
|---|---|
| **Default route** (gateway) | "Anything I have no specific route for, send to this address", here the host's bridge |
| **IP forwarding** (`net.ipv4.ip_forward=1`) | Lets the host pass along packets that aren't meant for itself, so it acts as a router |
| **NAT / MASQUERADE** | Container IPs like `10.10.0.2` are private, and the internet can't send replies to them. The host rewrites outgoing packets to use its own IP and translates replies back |

What I built:

```
   [ red  10.10.0.2 ]            [ blue 10.10.0.3 ]
        veth-red                      veth-blue
           │  (virtual cable)            │
        veth-red-br                   veth-blue-br
           └──────────┐       ┌──────────┘
                    [ br0  10.10.0.1 ]   ← virtual switch on the host, also the gateway
                            │
              host routing (ip_forward) + NAT (MASQUERADE)
                            │
                        internet (8.8.8.8)
```

## 3. Lab setup with all commands

### Get a Linux machine (free, nothing to install)

Open **https://killercoda.com/playgrounds/scenario/ubuntu**, sign in if asked, and you get a root terminal in your browser for about an hour. This lab takes most of that hour, so copy your outputs as you go. Any Linux machine where you're root works the same way; see [Lab environment](../../README.md#lab-environment).

### Step 1: two empty network rooms

```bash
ip netns add red                         # create a network namespace called red
ip netns add blue
ip netns list
ip netns exec red ip link                # run "ip link" inside red: list its interfaces
ip netns exec red ping -c1 127.0.0.1     # can red talk to itself?
```

### Step 2: switch on "talk to myself"

```bash
ip netns exec red ip link set lo up
ip netns exec blue ip link set lo up
ip netns exec red ping -c1 127.0.0.1
```

### Step 3: the switch (bridge) on the host

```bash
ip link add br0 type bridge              # create a virtual switch
ip addr add 10.10.0.1/24 dev br0         # host's address on this network (the gateway)
ip link set br0 up
```

### Step 4: a cable from red to the switch

```bash
ip link add veth-red type veth peer name veth-red-br   # one cable, two ends
ip link set veth-red netns red                         # push one end into red
ip link set veth-red-br master br0                     # plug the other end into the switch
ip link set veth-red-br up
ip netns exec red ip addr add 10.10.0.2/24 dev veth-red   # give red's end an IP
ip netns exec red ip link set veth-red up                 # switch red's end on
```

### Step 5: the same for blue

```bash
ip link add veth-blue type veth peer name veth-blue-br
ip link set veth-blue netns blue
ip link set veth-blue-br master br0
ip link set veth-blue-br up
ip netns exec blue ip addr add 10.10.0.3/24 dev veth-blue
ip netns exec blue ip link set veth-blue up
```

### Step 6: test

```bash
ip netns exec red ip addr
ip netns exec red ip route
ip netns exec red ping -c2 10.10.0.3     # red → blue
ip netns exec red ping -c2 10.10.0.1     # red → host
```

### Step 7: break it on purpose (pull out blue's cable at the switch)

```bash
ip link set veth-blue-br down
ip netns exec red ping -c2 -W1 10.10.0.3
ip netns exec blue ip link show veth-blue   # look at the flags
bridge link                                 # the switch's view of every port
ip link set veth-blue-br up                 # fix
ip netns exec red ping -c2 10.10.0.3
```

### Step 8: reach the internet

```bash
ip netns exec red ping -c2 -W1 8.8.8.8
ip netns exec red ip route
ip netns exec red ip route add default via 10.10.0.1               # default gateway
ip netns exec red ping -c2 -W1 8.8.8.8
sysctl net.ipv4.ip_forward                                         # is the host a router?
sysctl -w net.ipv4.ip_forward=1
iptables -t nat -A POSTROUTING -s 10.10.0.0/24 ! -o br0 -j MASQUERADE   # NAT
iptables -L FORWARD -n | head -3                                   # forwarding firewall policy
ip netns exec red ping -c2 -W1 8.8.8.8
```

### Step 9: clean up

```bash
ip netns del red; ip netns del blue
ip link del br0
iptables -t nat -D POSTROUTING -s 10.10.0.0/24 ! -o br0 -j MASQUERADE
```

## 4. My lab execution summary

**Step 1: the empty room**

```text
root@ubuntu:~$ ip netns list
blue
red
root@ubuntu:~$ ip netns exec red ip link
1: lo: <LOOPBACK> mtu 65536 qdisc noop state DOWN mode DEFAULT group default qlen 1000
    link/loopback 00:00:00:00:00:00 brd 00:00:00:00:00:00
root@ubuntu:~$ ip netns exec red ping -c1 127.0.0.1
ping: connect: Network is unreachable
```

**Step 2: loopback on**

```text
root@ubuntu:~$ ip netns exec red ping -c1 127.0.0.1
64 bytes from 127.0.0.1: icmp_seq=1 ttl=64 time=0.026 ms
1 packets transmitted, 1 received, 0% packet loss
```

**Steps 3–6, first attempt: red can't reach anything** (I had missed the last two commands of Step 4)

```text
root@ubuntu:~$ ip netns exec red ip addr
1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 qdisc noqueue state UNKNOWN group default qlen 1000
    inet 127.0.0.1/8 scope host lo
6: veth-red@if5: <BROADCAST,MULTICAST> mtu 1500 qdisc noop state DOWN group default qlen 1000
    link/ether da:e8:3e:d4:c8:f8 brd ff:ff:ff:ff:ff:ff link-netnsid 0
root@ubuntu:~$ ip netns exec red ping -c2 10.10.0.3
ping: connect: Network is unreachable
root@ubuntu:~$ ip netns exec red ping -c2 10.10.0.1
ping: connect: Network is unreachable
```

**After running the two missing commands**

```text
root@ubuntu:~$ ip netns exec red ip addr show veth-red
6: veth-red@if5: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc noqueue state UP group default qlen 1000
    inet 10.10.0.2/24 scope global veth-red
root@ubuntu:~$ ip netns exec red ip route
10.10.0.0/24 dev veth-red proto kernel scope link src 10.10.0.2
root@ubuntu:~$ ip netns exec red ping -c2 10.10.0.3
64 bytes from 10.10.0.3: icmp_seq=1 ttl=64 time=0.093 ms
2 packets transmitted, 2 received, 0% packet loss
root@ubuntu:~$ ip netns exec red ping -c2 10.10.0.1
64 bytes from 10.10.0.1: icmp_seq=1 ttl=64 time=0.050 ms
2 packets transmitted, 2 received, 0% packet loss
```

**Step 7: cable pulled at the switch**

```text
root@ubuntu:~$ ip link set veth-blue-br down
root@ubuntu:~$ ip netns exec red ping -c2 -W1 10.10.0.3
2 packets transmitted, 0 received, 100% packet loss, time 1035ms
root@ubuntu:~$ ip netns exec blue ip link show veth-blue
8: veth-blue@if7: <NO-CARRIER,BROADCAST,MULTICAST,UP> mtu 1500 qdisc noqueue state DOWN mode DEFAULT group default qlen 1000
root@ubuntu:~$ bridge link
5: veth-red-br@if6: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 master br0 state forwarding priority 32 cost 2
7: veth-blue-br@if8: <BROADCAST,MULTICAST> mtu 1500 master br0 state disabled priority 32 cost 2
root@ubuntu:~$ ip link set veth-blue-br up
root@ubuntu:~$ ip netns exec red ping -c2 10.10.0.3
2 packets transmitted, 2 received, 0% packet loss
```

**Step 8: the internet**

```text
root@ubuntu:~$ ip netns exec red ping -c2 -W1 8.8.8.8
ping: connect: Network is unreachable
root@ubuntu:~$ ip netns exec red ip route
10.10.0.0/24 dev veth-red proto kernel scope link src 10.10.0.2
root@ubuntu:~$ ip netns exec red ip route add default via 10.10.0.1
root@ubuntu:~$ ip netns exec red ping -c2 -W1 8.8.8.8
2 packets transmitted, 0 received, 100% packet loss, time 1020ms
root@ubuntu:~$ sysctl net.ipv4.ip_forward
net.ipv4.ip_forward = 1
root@ubuntu:~$ iptables -t nat -A POSTROUTING -s 10.10.0.0/24 ! -o br0 -j MASQUERADE
root@ubuntu:~$ iptables -L FORWARD -n | head -3
Chain FORWARD (policy ACCEPT)
target     prot opt source               destination
DOCKER-USER  0    --  0.0.0.0/0            0.0.0.0/0
root@ubuntu:~$ ip netns exec red ping -c2 -W1 8.8.8.8
64 bytes from 8.8.8.8: icmp_seq=1 ttl=113 time=4.00 ms
64 bytes from 8.8.8.8: icmp_seq=2 ttl=113 time=3.91 ms
2 packets transmitted, 2 received, 0% packet loss
```

## 5. Observations

1. A new network namespace had **only `lo`, and it was `DOWN`**. It couldn't even ping itself.
2. On my first attempt, red's `veth-red` had **no IP and was `DOWN`**, and every ping gave `Network is unreachable`.
3. After adding the IP, a route for `10.10.0.0/24` **appeared automatically**, and red reached both blue and the host.
4. `LOWER_UP` appeared once both ends of the cable were up.
5. With blue's cable pulled at the switch, the error **changed** to `100% packet loss`. Blue's end showed `NO-CARRIER`, and `bridge link` showed that port as `disabled`.
6. For the internet, the first error was again `Network is unreachable` (no route). With a default route it became `100% packet loss`. With NAT, it worked.
7. `ip_forward` was **already 1**, and the `FORWARD` chain contained `DOCKER-USER`, which shows Docker is installed on this machine and had already enabled forwarding.

## 6. Lab results

| Check | Result |
|---|---|
| New network namespace starts empty | ✅ only `lo`, `DOWN` |
| Two namespaces connected through veth + bridge | ✅ red ↔ blue, 0% loss |
| Diagnosed a missing IP / link down (my own mistake) | ✅ `ip addr` in the namespace |
| Diagnosed a dead switch port | ✅ `NO-CARRIER`, `bridge link` → `disabled` |
| Container reaches the internet | ✅ default route + forwarding + NAT, 0% loss to 8.8.8.8 |

## 7. Detailed solution explanation (RCA)

### The most useful habit from this lab: read the type of error first

| Error | What it means | Where to look |
|---|---|---|
| `connect: Network is unreachable` | The packet **never left**. The sender has **no route** for that address | Inside the sender: `ip addr`, `ip route` |
| `100% packet loss` / timeout | The packet **was sent**, but no reply came back. Something **along the path or on the way back** is wrong | Each hop: link states, the bridge, forwarding, NAT, firewalls, the other end |

### RCA 1: red couldn't reach anything (my own mistake)
**Symptom:** `Network is unreachable` to every address. **Evidence:** `veth-red` had no `inet` line and was `state DOWN`. **Cause:** I had missed the two Step 4 commands that give red its IP and switch its end on. With no IP on the `10.10.0.0/24` network, Linux had no route there, so it refused to send. **Fix:** add the IP and set the link up; the route appeared automatically. **Real-world match:** a pod with an interface but no IP, or a link that's down, is a typical CNI setup failure. `ip addr` inside the pod's network namespace is the first check.

### RCA 2: red couldn't reach blue (switch port down)
**Symptom:** `100% packet loss`. **Evidence:** blue's end showed `NO-CARRIER` (its own end was `UP`, but there was no signal from the other end), and `bridge link` showed `veth-blue-br ... state disabled`. **Cause:** blue's cable end on the switch was down. **Fix:** `ip link set veth-blue-br up`. **Real-world match:** a veth whose host-side end is down or missing (for example, after a CNI or node agent problem) cuts one pod off while others on the node keep working.

### RCA 3: red couldn't reach the internet (two separate causes)
1. **No default route** → `Network is unreachable`. Red only knew `10.10.0.0/24`. **Fix:** `ip route add default via 10.10.0.1`.
2. **No NAT** → `100% packet loss`. Red's packets went out with source `10.10.0.2`, a private address. Replies had no way back. **Fix:** MASQUERADE, which rewrites the source to the host's IP and translates replies back.
IP forwarding was the third requirement, already enabled by Docker on this machine. Without it, the host would have dropped red's packets.

### How this maps to Docker, Podman and Kubernetes
- **Docker / Podman** build exactly this for every container: a bridge (`docker0` / `podman0`), one veth pair per container, an IP, a default route via the bridge, `ip_forward=1`, and a MASQUERADE rule. The `DOCKER-USER` chain on this machine is Docker's part of the same setup.
- **Kubernetes** leaves this to a **CNI plugin**. Bridge-based CNIs (such as the bridge plugin, or Flannel on a single node) build the same thing. Others (Calico, OVN-Kubernetes on OpenShift) use routing or Open vSwitch instead of a Linux bridge, but every pod still gets its own network namespace and a veth.
- **All containers in a pod share one network namespace.** That's why they talk over `localhost` and can't use the same port.

## 8. Learnings

- **A new network namespace is completely empty**: only `lo`, and it's `DOWN`. Everything else is added by the runtime or CNI.
- **veth = cable, bridge = switch, default route = "where to send everything else", ip_forward = host acts as a router, MASQUERADE = hide private IPs behind the host's IP.**
- **Adding an IP creates the matching route automatically.** No IP on a network means no route to it.
- **`Network is unreachable` vs `100% packet loss` tells me where to look** before I run a single other command.
- **`NO-CARRIER` = my end is up but the other end isn't.** `bridge link` shows the switch's view of every port.
- **My own missed step became the best debugging exercise of the lab**, and the evidence (`ip addr`) found it in seconds.

### Test yourself (answer from memory, then check against the RCA)

1. What does a brand-new network namespace contain, and what must be added before it can talk to anything?
2. `Network is unreachable` vs `100% packet loss`: what does each tell you, and where do you look first?
3. What do `NO-CARRIER` and `state disabled` in `bridge link` mean?
4. A container can reach other containers on the same host but not the internet. Name the three things to check.
5. Why can two containers in the same Kubernetes pod reach each other on `localhost`?

### 60-second interview answer: "Two containers on the same host can't talk. How do you debug it?"

> "First I read the error. 'Network is unreachable' means the packet never left the sender, so I check inside its network namespace with `ip addr` and `ip route`: is there an IP, is the link up, is there a route? A timeout or 100% loss means it left but no reply came, so I walk the path: the veth's host end, the bridge with `bridge link` to see if the port is forwarding or disabled, then the other container's interface, where `NO-CARRIER` means its peer end is down. If it's the internet that fails rather than another container, I check three things: a default route via the bridge, `ip_forward=1` on the host, and a MASQUERADE rule. I built all of this by hand with `ip netns`, veth pairs and a bridge, then broke each piece on purpose. That's the same wiring Docker, Podman and bridge-based CNIs create for every container."
