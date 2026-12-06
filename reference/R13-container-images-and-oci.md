# R13 Container images and OCI, from scratch

> Concept note in my own words. What a container image *really* is (just files and JSON joined by hashes), what "OCI compliant" means, how a registry serves an image, how Kubernetes pulls and runs it, and how it breaks. Every command in the hands-on lab was run and its output is shown.
>
> **Depth:** L1 → L4 · **Serves:** KCNA, CKAD, CKA, CKS, EX280 (images, registries, image pull problems)
>
> **Related, not repeated here:** what runs the container after the image is unpacked → [Container runtimes: the complete map](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/reference/container-runtimes-overview.md) and [CRI-O](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/reference/cri-o-container-runtime.md). The pod-side failure map → [pod failure states decoder](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/reference/pod-failure-states-decoder.md).

---

## 1. Plain-language picture

Think of a container image as a **flat-pack furniture kit**:

| Furniture kit | Container image |
|---|---|
| Boxes of parts, packed in order | **Layers**: compressed tar files of filesystem changes |
| The instruction sheet: "use this screw, then that panel, then stand it up" | **Config**: environment, default command, user, working directory, the list of layers |
| The packing list stuck on the outside, with a barcode for every box | **Manifest**: points to the config and each layer *by its hash* |
| "This kit comes in a left-hand and a right-hand version" | **Index**: one entry per CPU/OS (amd64, arm64, …) |
| The warehouse | **Registry** (Quay, Docker Hub, the OpenShift internal registry, Harbor…) |
| The shelf label "Desk, latest model" | **Tag**: a name that can be moved to a different kit at any time |
| The barcode itself | **Digest**: `sha256:…`; it can never point to anything else |

The key idea: **every piece is named by the SHA-256 hash of its own bytes**. If one byte changes, its name changes, so the thing pointing to it must change, and so on all the way up. That's why a digest is a tamper-proof name for the whole image.

---

## 2. What "OCI" and "OCI compliant" mean

The **Open Container Initiative** (OCI) is a Linux Foundation project, started in 2015 by Docker, CoreOS and others, so that images and runtimes stop being tied to one vendor. It publishes three specifications:

| Spec | Defines | Who implements it |
|---|---|---|
| **Image spec** | The image format: index, manifest, config, layers, media types, the on-disk "image layout" | Builders (Buildah, BuildKit, Kaniko, ko, Jib), tools (Skopeo, crane, oras) |
| **Distribution spec** | The HTTP API a registry serves (`/v2/…`): pull, push, list tags, delete, referrers | Registries: Quay, Harbor, Docker Hub, GHCR, ECR, ACR, Artifact Registry, `registry` (distribution), Zot, OpenShift's internal registry |
| **Runtime spec** | A filesystem bundle (`config.json` + `rootfs/`) and how a low-level runtime creates the container from it | runc, crun, youki, Kata, gVisor |

**"OCI compliant"** means a tool reads and writes these formats or speaks this API. The practical result: an image built by Podman on RHEL, pushed to Quay, can be pulled by containerd on EKS and run by runc, or pulled by CRI-O on OpenShift and run by crun, with no conversion.

**Versions worth knowing:** image spec and distribution spec **v1.1** (2024) added `artifactType`, the `subject` field and the **referrers API**. These let you attach signatures, SBOMs and attestations to an image *without changing the image's digest*.

**Docker format vs OCI format:** Docker's "image manifest v2 schema 2" came first and OCI is based on it. They're nearly identical; mainly the media type strings differ:

| Thing | Docker media type | OCI media type |
|---|---|---|
| Manifest | `application/vnd.docker.distribution.manifest.v2+json` | `application/vnd.oci.image.manifest.v1+json` |
| Multi-arch list | `application/vnd.docker.distribution.manifest.list.v2+json` | `application/vnd.oci.image.index.v1+json` |
| Layer | `application/vnd.docker.image.rootfs.diff.tar.gzip` | `application/vnd.oci.image.layer.v1.tar+gzip` (also `+zstd`, plain `tar`) |

Every modern registry and runtime accepts both. The old Docker **schema 1** format is deprecated, and current runtimes refuse to pull it.

---

## 3. What's really inside an image

```text
                 tag "v1"  (movable label)
                    │
                    ▼
┌───────────────────────────────────┐
│ INDEX  (optional, multi-arch)     │  "I come in these platforms"
│  linux/amd64 → sha256:aaa…        │
│  linux/arm64 → sha256:bbb…        │
└───────────────┬───────────────────┘
                ▼
┌───────────────────────────────────┐
│ MANIFEST  sha256:aaa…             │  "this image = this config + these layers, in order"
│  config  → sha256:ccc… (size)     │
│  layers  → sha256:l1…, sha256:l2… │
└──────┬─────────────────┬──────────┘
       ▼                 ▼
┌──────────────┐  ┌─────────────────────────┐
│ CONFIG       │  │ LAYERS (tar.gz blobs)   │
│ Cmd, Env,    │  │ l1: base OS files       │
│ User, Workdir│  │ l2: app files           │
│ arch, os     │  │ l3: .wh.secret.txt      │
│ diff_ids[]   │  │    (a deletion marker)  │
│ history[]    │  └─────────────────────────┘
└──────────────┘
```

| Piece | What it is | Identified by |
|---|---|---|
| **Layer** | A tar archive (usually gzip or zstd) of files added, changed or deleted compared with the layer below | Digest of the **compressed** bytes |
| **diff_id** | Digest of the **uncompressed** tar, listed in the config | Lets the runtime check what it unpacked, whatever the compression |
| **Config** | JSON: platform, `Cmd`/`Entrypoint`, `Env`, `User`, `WorkingDir`, `ExposedPorts`, `Labels`, `rootfs.diff_ids`, `history` | Its digest **is the image ID** you see in `podman images` (proved in the lab) |
| **Manifest** | JSON pointing to one config and an ordered list of layers, each with media type, digest and size | Its digest is the **image digest** (`image@sha256:…`) |
| **Index** | JSON listing manifests per platform (os/architecture/variant) | Digest of the index, which is what a multi-arch tag points to |

### Layers and whiteouts: how deleting a file works

Layers only *add*. To delete a file in a later layer, the builder adds an empty marker file named **`.wh.<filename>`** (a "whiteout"). A marker named `.wh..wh..opq` in a directory means "hide everything below in this directory" (an opaque whiteout). When the runtime stacks the layers with **overlayfs**, the whiteout hides the file.

**Security consequence:** the "deleted" file is **still inside the earlier layer**. Anyone who can pull the image can read it. The lab proves this. Never `COPY` a secret and `rm` it later; use build secrets (`--secret`), multi-stage builds, or `--squash`.

### Content addressing ties it all together

```text
change 1 byte in a layer
 → layer digest changes
 → manifest (which lists it) changes → manifest digest changes
 → index (which lists the manifest) changes → index digest changes
```

So `image@sha256:<digest>` always means exactly the same bytes. A tag doesn't.

---

## 4. How a registry serves an image (Distribution API)

A registry is "just" an HTTP server with two kinds of content: **manifests** (looked up by tag or digest) and **blobs** (configs and layers, looked up by digest only).

| Call | Purpose |
|---|---|
| `GET /v2/` | "Do you speak the API?" `200` = yes; `401` + `WWW-Authenticate` = log in first |
| `GET /v2/<repo>/tags/list` | List tags |
| `HEAD/GET /v2/<repo>/manifests/<tag-or-digest>` | Get a manifest or index. The client sends `Accept:` with the media types it understands; the response carries `Docker-Content-Digest` |
| `GET /v2/<repo>/blobs/<digest>` | Download a config or layer (often redirects to object storage/CDN) |
| `POST` then `PUT /v2/<repo>/blobs/uploads/…` | Push a blob |
| `PUT /v2/<repo>/manifests/<tag>` | Push a manifest last; this is the moment the tag appears |
| `GET /v2/<repo>/referrers/<digest>` | (v1.1) List signatures, SBOMs and other artifacts attached to an image |
| `GET /v2/_catalog` | List repositories (optional; many public registries disable it) |

**Authentication** is usually the token flow: the client calls, gets `401` with a realm URL, gets a bearer token from that realm (using your `podman login` / pull-secret credentials) scoped to `repository:<repo>:pull`, and retries with the token.

**Push is smart:** before uploading a layer, the client does `HEAD /blobs/<digest>`. If the registry already has it (from any image), it skips the upload. That's why the second push of a similar image is fast, and why shared base images save storage.

---

## 5. Image names, fully decoded

```text
quay.io/myorg/payments-api:v2.3.1@sha256:9f2c…
└──┬──┘ └────────┬───────┘ └─┬──┘ └────┬────┘
registry    repository       tag     digest (wins if both are given)
```

- **No registry** (`nginx`) is a *short name*. Docker always expands it to `docker.io/library/nginx`. Podman/CRI-O resolve it through `/etc/containers/registries.conf` (`unqualified-search-registries`, short-name aliases), and in enforcing mode they refuse ambiguous names. **On Kubernetes, always use fully qualified names.**
- **No tag** means `:latest`. `latest` is just a tag with no special meaning in the registry; it isn't "the newest" unless someone keeps moving it.
- **Pin by digest** for production and anything security-sensitive. Tags are mutable (the lab shows `latest` being re-pointed).

---

## 6. How Kubernetes pulls and runs an image

```text
kubectl apply → API server → scheduler picks a node
  → kubelet: "do I need to pull?" (imagePullPolicy)
  → kubelet → CRI ImageService.PullImage → containerd / CRI-O
      1. resolve name (registries.conf / mirrors)
      2. GET /v2/ → 401 → token (imagePullSecrets / node credentials)
      3. GET manifest by tag  → if index, pick linux/<node arch>
      4. GET config blob, verify digest
      5. GET layer blobs (in parallel), verify each digest
      6. unpack into the snapshotter / storage (overlayfs), check diff_ids
  → CRI RuntimeService: create the container
      bundle = config.json (from image config + pod spec) + rootfs (overlay mount)
  → low-level runtime (runc / crun) → namespaces, cgroups → process starts
```

How pod spec fields override image config:

| Pod spec | Overrides image config |
|---|---|
| `command` | `Entrypoint` |
| `args` | `Cmd` |
| `env` | merged with `Env` |
| `securityContext.runAsUser` | `User` |
| `workingDir` | `WorkingDir` |

### imagePullPolicy

| Policy | Behaviour | Default when |
|---|---|---|
| `Always` | Always asks the registry for the manifest; downloads only layers it doesn't have | The tag is `:latest` or there's no tag |
| `IfNotPresent` | Uses the local copy if one exists | Any other tag, or a digest |
| `Never` | Never pulls; fails if the image isn't already on the node | Never the default |

`Always` is cheap when nothing has changed, because only the small manifest is fetched. It does mean every pod start depends on the registry being reachable.

### Credentials

`imagePullSecrets` on the pod or ServiceAccount (type `kubernetes.io/dockerconfigjson`), node-level credentials, or kubelet **credential provider plugins** (ECR, ACR, Artifact Registry). On OpenShift, the cluster-wide **pull secret** lives in `openshift-config/pull-secret`.

### Node housekeeping

The kubelet garbage-collects unused images when disk use passes `imageGCHighThresholdPercent` (default 85%), down to `imageGCLowThresholdPercent` (default 80%). Disk pressure from images is a classic cause of evictions.

---

## 7. Commands worth knowing from memory

| Goal | Command |
|---|---|
| Inspect a remote image **without pulling** | `skopeo inspect docker://quay.io/org/app:v1` |
| See the raw manifest or index | `skopeo inspect --raw docker://…` · `crane manifest …` |
| See the config (Cmd, Env, User) | `skopeo inspect --config docker://…` · `podman inspect <img>` |
| List tags | `skopeo list-tags docker://quay.io/org/app` |
| Copy between registries (no daemon, keeps digests) | `skopeo copy docker://src/app:v1 docker://dst/app:v1` |
| Copy every architecture | `skopeo copy --all …` |
| Mirror a list of images | `skopeo sync …` · on OpenShift: `oc mirror` |
| Save to / load from a directory | `skopeo copy … oci:./dir:v1` · `oci-archive:app.tar` · `docker-archive:app.tar` |
| Layer history | `podman history <img>` · `docker history <img>` |
| Images on a Kubernetes node | `crictl images` · `crictl inspecti <img>` · `crictl pull <img>` · `crictl rmi --prune` |
| Get the digest running in a pod | `kubectl get pod <p> -o jsonpath='{.status.containerStatuses[*].imageID}'` |
| Build multi-arch | `podman build --platform linux/amd64,linux/arm64 --manifest app:v1 .` then `podman manifest push --all app:v1 docker://…` |
| Talk to the registry API directly | `curl -s https://<reg>/v2/<repo>/tags/list` · `curl -sI -H 'Accept: application/vnd.oci.image.index.v1+json' https://<reg>/v2/<repo>/manifests/<tag>` |

---

## 8. Troubleshooting: symptom → evidence → cause → fix

Start with `kubectl describe pod <p>` (Events) and, on the node, `crictl pull <same image>` to get the raw error. Practised in [Lab 13 scenario 02: ImagePullBackOff](../01-kubernetes-foundation/labs/lab-13-production-troubleshooting/scenario-02-imagepullbackoff/README.md).

| Symptom (Events / pod status) | Cause | Fix |
|---|---|---|
| `ErrImagePull` → `ImagePullBackOff`, `manifest unknown` / `not found` | Wrong repo or tag, or the tag was deleted | `skopeo list-tags`; correct the name; pin by digest |
| `unauthorized` / `authentication required` / `denied` | No or wrong pull secret, secret in the wrong namespace, token expired, or the SA isn't linked | Check `imagePullSecrets` on the pod/SA; `skopeo inspect --creds …` to test the credentials |
| `toomanyrequests` | Registry rate limit (common with Docker Hub anonymous pulls) | Authenticate, mirror into your own registry, use a pull-through cache |
| `x509: certificate signed by unknown authority` | Private registry with an internal CA | Trust the CA on the nodes (OpenShift: `additionalTrustedCA` in the cluster image config) |
| `short-name … did not resolve` (Podman/CRI-O) | Unqualified name in enforcing short-name mode | Use the full `registry/repo:tag` |
| `no match for platform in manifest` | The image has no build for the node's architecture | Build multi-arch, or schedule on matching nodes (`kubernetes.io/arch`) |
| Container starts then fails with `exec format error` | A single-arch image for the wrong CPU (e.g. amd64 image on an arm64 node) | Same as above; check with `skopeo inspect --raw` |
| `digest did not match` / `unexpected EOF` / slow, stuck pull | Corrupted transfer, proxy rewriting traffic, or a huge layer | Retry, check proxy/MTU, slim the image, use a node-local mirror |
| Pods run old code after a "redeploy" | Mutable tag + `IfNotPresent`: nodes keep the old image under the same tag | Use a new tag per build, or pin digests; `Always` only as a stop-gap |
| Pod evicted, node `DiskPressure` | Image storage full | Check `crictl images`, image GC thresholds, size of images; prune |
| Works with Docker, fails as non-root on OpenShift | Image expects root or fixed UID files | Make files group-0 writable, don't rely on UID 0 ([RCA-004](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/rca/RCA-004-image-tag-and-root-only-httpd.md)) |

---

## 9. Hands-on lab: build an OCI image by hand, then break it

### Problem statement
Build a valid container image **with no Dockerfile and no build tool**, just `tar`, `gzip`, `sha256sum` and a text editor, to prove what an image really is. Then use real tools to show content addressing, tag mutability and the whiteout "deleted secret" leak.

### Detailed description of the problem
Most people only ever see `podman build` and `podman push`. To debug image problems at L3/L4 you need to know what those commands produce: blobs named by their hashes, a config, a manifest, an index. If we can hand-write those files and Podman runs the result, we understand the format.

### Lab setup with all commands
Environment: Ubuntu 24.04 · Podman 4.9.3 · Skopeo 1.13.3 · `docker-registry` (CNCF Distribution) as a local registry on `localhost:5000` · `jq`, `busybox-static`.

```bash
sudo apt-get install -y podman skopeo jq busybox-static docker-registry

# --- 1. Root filesystem for the single layer ---
mkdir -p ~/oci/rootfs/bin && cd ~/oci
cp "$(which busybox)" rootfs/bin/busybox
ln -s busybox rootfs/bin/sh
echo "hello from a hand-made OCI image" > rootfs/hello.txt

# --- 2. Layer: a reproducible tar, its diff_id, then gzip it ---
tar -C rootfs --sort=name --mtime='2026-01-01' --owner=0 --group=0 --numeric-owner -cf layer.tar .
DIFFID=$(sha256sum layer.tar | cut -d' ' -f1)          # uncompressed hash → goes in config
gzip -n -9 -c layer.tar > layer.tar.gz
LDIG=$(sha256sum layer.tar.gz | cut -d' ' -f1)          # compressed hash → goes in manifest
LSIZE=$(stat -c%s layer.tar.gz)
mkdir -p myimage/blobs/sha256 && cp layer.tar.gz myimage/blobs/sha256/$LDIG

# --- 3. Config ---
cat > config.json <<EOF
{"architecture":"amd64","os":"linux",
 "config":{"Cmd":["/bin/sh","-c","cat /hello.txt"],"Env":["PATH=/bin"]},
 "rootfs":{"type":"layers","diff_ids":["sha256:$DIFFID"]},
 "history":[{"created_by":"hand-made busybox layer"}]}
EOF
CDIG=$(sha256sum config.json | cut -d' ' -f1); CSIZE=$(stat -c%s config.json)
cp config.json myimage/blobs/sha256/$CDIG

# --- 4. Manifest ---
cat > manifest.json <<EOF
{"schemaVersion":2,"mediaType":"application/vnd.oci.image.manifest.v1+json",
 "config":{"mediaType":"application/vnd.oci.image.config.v1+json","digest":"sha256:$CDIG","size":$CSIZE},
 "layers":[{"mediaType":"application/vnd.oci.image.layer.v1.tar+gzip","digest":"sha256:$LDIG","size":$LSIZE}]}
EOF
MDIG=$(sha256sum manifest.json | cut -d' ' -f1); MSIZE=$(stat -c%s manifest.json)
cp manifest.json myimage/blobs/sha256/$MDIG

# --- 5. Index + layout marker = a complete OCI image layout ---
cat > myimage/index.json <<EOF
{"schemaVersion":2,"mediaType":"application/vnd.oci.image.index.v1+json",
 "manifests":[{"mediaType":"application/vnd.oci.image.manifest.v1+json","digest":"sha256:$MDIG","size":$MSIZE,
   "annotations":{"org.opencontainers.image.ref.name":"v1"}}]}
EOF
echo '{"imageLayoutVersion":"1.0.0"}' > myimage/oci-layout
```

### My lab execution summary

**Test 1: real tools accept the hand-made image**
```console
$ find myimage -type f | sort
myimage/blobs/sha256/<config digest>
myimage/blobs/sha256/a62be9f4…   ← the layer
myimage/blobs/sha256/<manifest digest>
myimage/index.json
myimage/oci-layout

$ skopeo inspect --raw oci:myimage:v1 | jq .mediaType
"application/vnd.oci.image.manifest.v1+json"

$ podman pull oci:$HOME/oci/myimage:v1 && podman tag <id> localhost/myimage:v1
$ podman run --rm localhost/myimage:v1
hello from a hand-made OCI image
```

**Test 2: image ID = config digest**
```console
$ podman inspect localhost/myimage:v1 --format '{{.Id}}'
f7d9943a08fd19e7955d2e9f34eeb3e80ba106604d81f4326ac87e7ddeb9eec9
$ skopeo inspect --raw --config oci:myimage:v1 | sha256sum
f7d9943a08fd19e7955d2e9f34eeb3e80ba106604d81f4326ac87e7ddeb9eec9  -
```

**Test 3: tamper with one byte of the layer**
```console
$ cp -r myimage bad && echo x >> bad/blobs/sha256/a62be9f4…
$ skopeo copy oci:bad:v1 dir:/tmp/badout
FATAL … Digest did not match, expected sha256:a62be9f4…, got sha256:85ddcf54…
```

**Test 4: the "deleted" secret**
```console
$ cat Containerfile
FROM localhost/myimage:v1
RUN echo secret > /secret.txt
RUN rm /secret.txt

$ podman build -t localhost/wo:v1 .
$ podman history localhost/wo:v1
ID            CREATED BY                            SIZE
ebfe3c5e79e5  /bin/sh -c rm /secret.txt             1.54kB
8d7d0ad7756f  /bin/sh -c echo secret > /secret.txt  6.14kB
f7d9943a08fd  hand-made busybox layer               2.13MB

$ podman run --rm localhost/wo:v1 busybox ls /        # secret.txt is not visible…
bin dev etc hello.txt proc run sys

$ podman push localhost/wo:v1 oci:/tmp/wo/out:v1     # …but look inside the layers
== layer d4eef197…   secret.txt
== layer e25c47b8…   .wh.secret.txt
$ tar -xzOf blobs/sha256/d4eef197… secret.txt
secret
```

**Test 5: talk to a registry with plain HTTP**
```console
$ docker-registry serve reg.yml &          # open registry on localhost:5000
$ skopeo copy --dest-tls-verify=false oci:myimage:v1 docker://localhost:5000/demo/myimage:v1
$ skopeo copy … docker://localhost:5000/demo/myimage:v1 docker://localhost:5000/demo/myimage:latest

$ curl -s localhost:5000/v2/ -o /dev/null -w '%{http_code}\n'
200
$ curl -s localhost:5000/v2/demo/myimage/tags/list
{"name":"demo/myimage","tags":["latest","v1"]}

$ A='Accept: application/vnd.oci.image.manifest.v1+json'
$ curl -sI -H "$A" localhost:5000/v2/demo/myimage/manifests/v1 | grep -i digest
Docker-Content-Digest: sha256:ae03ede6…
$ curl -s  -H "$A" localhost:5000/v2/demo/myimage/manifests/v1 | sha256sum
ae03ede6…  -                                  ← digest = hash of the manifest bytes

$ L=$(curl -s -H "$A" localhost:5000/v2/demo/myimage/manifests/v1 | jq -r '.layers[0].digest')
$ curl -sL localhost:5000/v2/demo/myimage/blobs/$L | sha256sum
a62be9f4…  -                                  ← blob digest = hash of the blob bytes

$ skopeo copy containers-storage:localhost/wo:v1 docker://localhost:5000/demo/myimage:latest
$ curl -sI -H "$A" localhost:5000/v2/demo/myimage/manifests/latest | grep -i digest
Docker-Content-Digest: sha256:32d4b3df…       ← same tag, now a completely different image
```

### Observations
1. A working image is **five small things**: one layer tarball, a config, a manifest, an index and a one-line `oci-layout` file.
2. Every blob's filename **is** its SHA-256. Change a byte and tools refuse it.
3. My first attempt had no `history` in the config. `podman run` worked, but `podman build FROM` it failed with *"history lists 2 non-empty layers, but we have 3 layers on disk"*. Builders expect one non-empty `history` entry per layer.
4. With no `created` date in the config, `podman history` showed the layer as "292 years ago" (Go's zero time).
5. The manifest digest stayed the same (`ae03ede6…`) when copied from the local directory to the registry: copying with Skopeo doesn't change the image.
6. The same image content pushed twice from local storage got two different manifest digests, because the layers were recompressed. **The digest identifies the bytes, not "the app".**
7. The secret removed with `rm` was still readable from layer 2.

### Lab results
| Test | Result |
|---|---|
| Hand-made image runs in Podman | ✅ |
| Image ID = config digest | ✅ proven |
| Tampered layer rejected | ✅ `Digest did not match` |
| Whiteout hides but doesn't remove | ✅ secret recovered from layer 2 |
| Registry API by `curl`; tag moved | ✅ `latest` re-pointed, `v1` digest unchanged |

### Detailed solution explanation (RCA-style)
- **Why tampering fails:** clients verify every blob they download against the digest the manifest lists, and the manifest against the digest asked for. That's the integrity guarantee; it's why pulling by digest is safe even through untrusted mirrors.
- **Why the secret leaked:** layers are append-only diffs. `rm` in a later layer only adds a `.wh.` marker; overlayfs hides the file at run time, but the earlier layer blob is unchanged and is still shipped with the image.
- **Why tags are dangerous in production:** a tag is just a pointer in the registry. Anyone with push rights can move it, so two nodes pulling the "same" tag at different times can run different code. Digests can't be moved.

### Learnings
- An image = **index → manifest → config + layers**, all content-addressed by SHA-256.
- **Image ID** (config digest) ≠ **image digest** (manifest digest) ≠ **layer digest** (compressed) ≠ **diff_id** (uncompressed). Know which one a tool is showing.
- Pin production images by **digest**; treat tags as human-friendly hints.
- Never put secrets in a layer, even briefly; use build secrets or multi-stage builds.
- `skopeo` + `curl` against `/v2/` can answer most "why won't this image pull" questions without touching the cluster.

---

## 10. L4 angle: questions a senior panel asks

1. **"What actually happens on `kubectl run nginx --image=nginx`, down to bytes on disk?"**
   Name resolution (short name → `docker.io/library/nginx:latest`; on CRI-O, `registries.conf`). Policy `Always` because the tag is `latest`. Token auth, then the manifest; it's an index, so the node picks `linux/<arch>`. Then config, then layers in parallel, each verified. Unpack into overlayfs snapshots, `diff_ids` checked. CRI builds an OCI runtime bundle from the image config + pod spec, and runc/crun starts it.

2. **"Tag or digest in production? How do you keep it practical?"**
   Digest. CI builds, pushes, records the digest, and GitOps commits `image@sha256:…` (Argo CD Image Updater / Kustomize `images:` can automate it). Tags stay for humans. Admission policy (Kyverno/OPA/ValidatingAdmissionPolicy) can reject images that aren't pinned or don't come from approved registries.

3. **"Design image delivery for 2,000 nodes / a disconnected or air-gapped cluster."**
   A regional mirror or pull-through cache close to the nodes; mirror config (`registries.conf` mirrors; on OpenShift, `ImageDigestMirrorSet`/`ImageTagMirrorSet`, filled by `oc mirror`). Pre-pull large images (DaemonSet or node image baking). Small base images (UBI micro, distroless). Lazy pulling (eStargz, SOCI, zstd:chunked) for huge AI images. Watch registry rate limits and egress cost.

4. **"How do you prove an image is what you think it is?"**
   Digest pinning for integrity. Signatures (Sigstore/cosign, or GPG "simple signing" in the Red Hat ecosystem) for who built it, verified at admission or by the container policy (`/etc/containers/policy.json`). SBOMs and provenance attestations (SLSA) attached through the OCI 1.1 referrers API. Vulnerability scanning in the registry (Quay/Clair, Harbor/Trivy) and at runtime (e.g. ACS on OpenShift).

5. **"An AI inference image is 15 GB and pods take 10 minutes to start. What do you do?"**
   Measure first (pull vs unpack vs model load). Split model weights out of the image (PVC, object storage, or **OCI image volumes**/artifacts mounted separately). Put stable, large layers first so they cache. Lazy pulling, pre-pulling onto GPU nodes, node-local mirrors. Avoid `Always` + a moving tag so nodes don't re-check on every start.

6. **"Why does the same Dockerfile give a different digest every build?"**
   Timestamps, file order, owners, compression settings and base image updates all change bytes. Reproducible builds fix these (`SOURCE_DATE_EPOCH`, sorted tar, fixed owners, pinned base by digest), as the lab's `tar --sort --mtime --owner` line shows.

7. **"Mixed amd64 and arm64 nodes: what can go wrong?"**
   Single-arch images land on the wrong nodes → `exec format error` or `no match for platform`. Build an index with both architectures (`podman build --platform … --manifest`, `buildx`), check with `skopeo inspect --raw`, and use `kubernetes.io/arch` affinity for images that can't be multi-arch.

---

## 11. Where this connects in OpenShift (linked, not repeated)

OpenShift adds its **internal registry**, **ImageStreams** (tracking tags and digests, triggering redeploys), the global pull secret, `image.config.openshift.io/cluster` (allowed/blocked registries, insecure registries, extra CAs), mirror sets and `oc mirror` for disconnected installs. These belong in [openshift-lab-records](https://github.com/NookireddiDileep/openshift-lab-records#reference) and will be written there as the labs reach them.

## Labs and evidence

| Evidence | Where |
|---|---|
| Hand-made OCI image, digest tamper, whiteout leak, registry API | This note, section 9 |
| ImagePullBackOff scenario on K3s | [Lab 13 scenario 02](../01-kubernetes-foundation/labs/lab-13-production-troubleshooting/scenario-02-imagepullbackoff/README.md) |
| Image tag and root-only image on OpenShift | [RCA-004](https://github.com/NookireddiDileep/openshift-lab-records/blob/main/rca/RCA-004-image-tag-and-root-only-httpd.md) |
| Planned | Multi-arch build and push to Quay; signing with cosign + admission check; mirroring to a private registry for a disconnected cluster |
