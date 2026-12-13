# Lab 03 · The container's files: where they really live, and why they disappear

**In one line:** I built a container's root filesystem by hand with overlayfs, then watched where new, changed and deleted files actually go on the server, and why everything is lost when the container is deleted while the image stays untouched.

| | |
|---|---|
| **Module** | [06 Container internals](../../README.md) |
| **Builds on** | [Lab 01: walls (namespaces)](../lab-01-container-by-hand/README.md) · [Lab 02: the meter (cgroups)](../lab-02-cgroups-oom-killer/README.md). This lab adds the furniture: the files |
| **Related** | [R13 Container images and OCI](../../../reference/R13-container-images-and-oci.md) covers how image layers are *built*. This lab covers what happens to them at *run time* |
| **Environment** | Ubuntu 24.04 playground, as root |
| **Time** | About 25 minutes |
| **Main commands** | `mount -t overlay`, `ls -l`, `umount` |

---

## 1. Problem statement

A container image is read-only and shared, yet inside a container I can create, change and delete files. **Where do those changes really go on the server?** And why do they disappear when a container is deleted?

## 2. Detailed description of the problem

Think of **transparent plastic sheets stacked on top of each other**:

- The bottom sheets are the **image**. They're laminated: nobody can write on them, because many containers share them.
- On top is one **blank sheet that belongs to this container**. All its writing goes here.
- Looking down from above, you see **everything merged** into one picture.
- To "delete" something printed on a laminated sheet, you stick a small **"hide this" sticker** on your own top sheet.

Linux does this with **overlayfs**, a filesystem that stacks folders. It uses four folders:

| Folder | Plain meaning | In a real container |
|---|---|---|
| `lower` | Read-only layers | The image layers (shared by every container from that image) |
| `upper` | Writable layer | This container's own changes |
| `work` | Kernel scratch space | Never touched directly |
| `merged` | The combined view | What the container sees as `/` |

## 3. Lab setup with all commands

### Get a Linux machine (free, nothing to install)

Open **https://killercoda.com/playgrounds/scenario/ubuntu**, sign in if asked, and you get a root terminal in your browser for about an hour. Any Linux machine where you're root works the same way; see [Lab environment](../../README.md#lab-environment).

> ⚠️ Type commands one at a time.

### Step 1: the four folders and a tiny pretend "image"

```bash
mkdir -p /lab03/lower /lab03/upper /lab03/work /lab03/merged
echo "setting from the image" > /lab03/lower/app.conf
echo "readme from the image" > /lab03/lower/readme.txt
```

### Step 2: stack the sheets

```bash
mount -t overlay overlay -o lowerdir=/lab03/lower,upperdir=/lab03/upper,workdir=/lab03/work /lab03/merged
#   -t overlay     use the overlayfs filesystem
#   lowerdir=      read-only layer(s): the image
#   upperdir=      writable layer: this container's changes
#   workdir=       scratch space the kernel needs (same disk as upperdir)
#   /lab03/merged  where the combined view appears: the container's "/"
ls /lab03/merged
mount | grep lab03
```

### Step 3: create a new file "inside the container"

```bash
echo "my new data" > /lab03/merged/new.txt
ls /lab03/lower
ls /lab03/upper
```

### Step 4: change a file that came from the image

```bash
echo "changed by the container" >> /lab03/merged/app.conf
cat /lab03/lower/app.conf
cat /lab03/upper/app.conf
```

### Step 5: delete a file that came from the image

```bash
rm /lab03/merged/readme.txt
ls /lab03/merged
ls /lab03/lower
ls -l /lab03/upper
```

### Step 6: "delete the container" and start a new one from the same image

```bash
umount /lab03/merged                      # the container stops
rm -rf /lab03/upper/* /lab03/work/*       # its writable layer is thrown away (container deleted)
mount -t overlay overlay -o lowerdir=/lab03/lower,upperdir=/lab03/upper,workdir=/lab03/work /lab03/merged   # new container, same image
ls /lab03/merged
cat /lab03/merged/app.conf
```

### Step 7: clean up

```bash
umount /lab03/merged
rm -rf /lab03
```

## 4. My lab execution summary

**Steps 1–2: the stacked view**

```text
root@ubuntu:~$ mount -t overlay overlay -o lowerdir=/lab03/lower,upperdir=/lab03/upper,workdir=/lab03/work /lab03/merged
root@ubuntu:~$ ls /lab03/merged
app.conf  readme.txt
root@ubuntu:~$ mount | grep lab03
overlay on /lab03/merged type overlay (rw,relatime,lowerdir=/lab03/lower,upperdir=/lab03/upper,workdir=/lab03/work,uuid=on,nouserxattr)
```

**Step 3: a new file**

```text
root@ubuntu:~$ echo "my new data" > /lab03/merged/new.txt
root@ubuntu:~$ ls /lab03/lower
app.conf  readme.txt
root@ubuntu:~$ ls /lab03/upper
new.txt
```

**Step 4: a changed image file**

```text
root@ubuntu:~$ echo "changed by the container" >> /lab03/merged/app.conf
root@ubuntu:~$ cat /lab03/lower/app.conf
setting from the image
root@ubuntu:~$ cat /lab03/upper/app.conf
setting from the image
changed by the container
```

**Step 5: a deleted image file**

```text
root@ubuntu:~$ rm /lab03/merged/readme.txt
root@ubuntu:~$ ls /lab03/merged
app.conf  new.txt
root@ubuntu:~$ ls /lab03/lower
app.conf  readme.txt
root@ubuntu:~$ ls -l /lab03/upper
total 8
-rw------- 1 root root   48 Dec 13 13:37 app.conf
-rw------- 1 root root   12 Dec 13 13:37 new.txt
c--------- 2 root root 0, 0 Dec 13 13:51 readme.txt
```

**Step 6: container deleted, new one started from the same image**

```text
root@ubuntu:~$ umount /lab03/merged
root@ubuntu:~$ rm -rf /lab03/upper/* /lab03/work/*
root@ubuntu:~$ mount -t overlay overlay -o lowerdir=/lab03/lower,upperdir=/lab03/upper,workdir=/lab03/work /lab03/merged
root@ubuntu:~$ ls /lab03/merged
app.conf  readme.txt
root@ubuntu:~$ cat /lab03/merged/app.conf
setting from the image
```

**Step 7:** unmounted and removed `/lab03`.

## 5. Observations

1. The merged view showed both image files, and `mount` recorded it as `type overlay` with `lowerdir`, `upperdir` and `workdir`. A real container's root filesystem appears in `mount` on a node in exactly this form.
2. A **new file** (`new.txt`) appeared **only in `upper`**. `lower` was unchanged.
3. Changing an **image file** (`app.conf`) left `lower` unchanged (1 line), and created a **full copy** in `upper` with both lines (48 bytes).
4. **Deleting** an image file (`readme.txt`) hid it from `merged`, but it was still in `lower`. In `upper`, a strange entry appeared: type **`c`** (character device), with device numbers **`0, 0`** in place of a size.
5. After throwing away `upper` and mounting again, **every change was gone**: `new.txt` missing, `readme.txt` back, `app.conf` back to 1 line. The image (`lower`) was never modified.

## 6. Lab results

| Check | Result |
|---|---|
| Built a container-style root filesystem by hand | ✅ overlay mount |
| New files go to the writable layer only | ✅ `new.txt` only in `upper` |
| Changing an image file copies it up; the image stays unchanged | ✅ copy-up of `app.conf` |
| Deleting an image file leaves it in the image and hides it | ✅ whiteout `c 0,0` |
| Deleting the container loses all changes; the image is untouched | ✅ |

## 7. Detailed solution explanation (RCA)

**Where do a container's files live?**
In the **writable layer (`upper`)** on the server's disk. On a real node it's a folder under the runtime's storage, such as `/var/lib/containers/storage/overlay/<id>/diff` for Podman and CRI-O. The image layers are the `lower` folders, shared read-only by every container from that image.

**Why did changing `app.conf` copy the whole file? (copy-up)**
The image layer can't be written to. So the first time a container changes an image file, overlayfs **copies the entire file up** into `upper`, then changes the copy. From then on, the `upper` copy hides the original. The file is copied in full **even if only one byte changes**. A container that appends to a large file from its image (a 2 GB database file, say) first triggers a 2 GB copy. That's one reason databases and logs belong on **volumes**, which bypass overlayfs entirely.

**What was the `c 0, 0` file? (whiteout)**
Nothing can be removed from `lower`, so overlayfs records the deletion in `upper` as a **whiteout**: a character device with device number `0, 0`. The merged view treats it as "this name doesn't exist". The original is still in `lower`.
Inside image files (tar layers), the same idea is stored as an empty file named `.wh.<name>`; the runtime turns those into `0, 0` devices when it unpacks a layer. **This is why `rm` in a later Dockerfile step never makes an image smaller, and why a secret "deleted" in a later layer can still be pulled out of the image.** See [R13](../../../reference/R13-container-images-and-oci.md).

**Why were all changes gone after Step 6, while the image was fine?**
Every change, whether new, changed or deleted, lived **only in `upper`**. Deleting a container deletes its `upper`. The image layers were never written to, so the next container starts exactly like the image.

**How this maps to Kubernetes**

| Event | Container's writable layer |
|---|---|
| `podman stop` + `podman start` (same container) | **Kept**: same container, same `upper` |
| A pod's container crashes and restarts (e.g. `CrashLoopBackOff`) | **Lost.** The kubelet never restarts the *same* container; it creates a **new** one with a fresh `upper` |
| Data in an `emptyDir` volume | Survives container restarts; lost when the pod is deleted |
| Data on a PersistentVolume | Survives pod deletion |

So "my files disappeared after the pod restarted" means the data was written to the container's own layer instead of a volume.

## 8. Learnings

- **A container's root filesystem = read-only image layers + one writable layer, stacked by overlayfs.**
- **New files go to `upper`. Changed image files are copied up whole. Deleted image files get a whiteout.** The image never changes.
- **Deleting a container deletes `upper`, and with it every change.** Kubernetes container restarts create a new container, so the same applies.
- **Data that must survive goes on a volume**, which also avoids copy-up cost and writable-layer growth.
- **`rm` in a later image layer doesn't save space or hide secrets**: the file is still in the lower layer.
- **On a node, `mount | grep overlay` shows every running container's root filesystem.**

### Test yourself (answer from memory, then check against the RCA)

1. Why are a container's changes lost when it's deleted, while the image stays untouched?
2. A container appends one line to a 1 GB file from its image. What happens on disk, and why is that a problem?
3. What is the `c 0, 0` file, and why does a later `RUN rm secret.txt` in a Dockerfile not remove the secret from the image?
4. A pod restarts after a crash, and files the app wrote are gone. Why, and what's the fix?

### 60-second interview answer: "Where does a container write its files, and why are they lost on restart?"

> "A container's root filesystem is an overlayfs mount: the image layers are read-only `lowerdir`s shared by every container, and each container gets its own writable `upperdir`. New files go into the upper layer. The first change to an image file copies the whole file up. A deleted image file gets a whiteout, a `0,0` character device, so the image itself never changes. I reproduced all three by hand with `mount -t overlay`. When a container is deleted, its upper layer goes with it, and in Kubernetes even a crash restart creates a new container with a fresh upper layer. So anything that must survive goes on a volume: `emptyDir` survives container restarts, a PersistentVolume survives pod deletion. Volumes also avoid copy-up cost for large, frequently written files like databases."
