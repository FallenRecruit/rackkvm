"""Finds capture devices and serial adapters by the USB port they are plugged into."""
import glob
import os
import re

# The "0:2.1:1.0" in a by-path name is bus:port:configuration.interface.
USB_PORT = re.compile(r"-usb(?:v\d)?-\d+:([\d.]+):\d+\.\d+")


def _product(sys_dir, subsystem, node):
    """The name the USB device reports, found above its class entry in sysfs."""
    folder = os.path.realpath(os.path.join(sys_dir, "class", subsystem, node, "device"))
    for _ in range(4):
        try:
            with open(os.path.join(folder, "product"), encoding="utf-8", errors="replace") as f:
                return f.read().strip()
        except OSError:
            folder = os.path.dirname(folder)
    return ""


def _label(path, sys_dir, subsystem, kind):
    """Something like "USB3 Video, USB port 2.1", or the file name if not recognised."""
    port = USB_PORT.search(os.path.basename(path))
    name = ""
    if os.path.exists(path):
        name = _product(sys_dir, subsystem, os.path.basename(os.path.realpath(path)))
    if not port:
        return name or os.path.basename(path) or path
    return f"{name or kind}, USB port {port.group(1)}"


def _scan(pattern, configured, sys_dir, subsystem, kind):
    """One entry per physical device, then configured ones that are not plugged in."""
    best = {}
    for path in sorted(glob.glob(pattern)):
        real = os.path.realpath(path)
        # Newer systems give the same device a "usb-" and a "usbv2-"/"usbv3-" name.
        # Keep the configured one, otherwise the plain "usb-" one.
        rank = (path not in configured, bool(re.search(r"usbv\d-", path)))
        if real not in best or rank < best[real][0]:
            best[real] = (rank, path)
    found = sorted(path for _, path in best.values())
    entries = [{"path": p, "present": True} for p in found]
    for path in configured:
        if path not in found:
            entries.append({"path": path, "present": os.path.exists(path)})
    for entry in entries:
        entry["label"] = _label(entry["path"], sys_dir, subsystem, kind)
    # Two USB controllers can both have a "port 2", so tell those apart in full.
    labels = [entry["label"] for entry in entries]
    for entry, label in zip(entries, labels):
        if labels.count(label) > 1:
            entry["label"] = f"{label} ({os.path.basename(entry['path'])})"
    return entries


def video(dev_dir, sys_dir, configured):
    # index0 is the video stream; index1 of the same device carries no picture.
    return _scan(os.path.join(dev_dir, "v4l", "by-path", "*-video-index0"), configured,
                 sys_dir, "video4linux", "Video capture")


def serial(dev_dir, sys_dir, configured):
    return _scan(os.path.join(dev_dir, "serial", "by-path", "*"), configured,
                 sys_dir, "tty", "Serial adapter")
