"""Finds capture devices and serial adapters by the USB port they are plugged into."""
import glob
import os
import re


def _scan(pattern, configured):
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
    entries = [{"path": p, "label": os.path.basename(p), "present": True} for p in found]
    for path in configured:
        if path not in found:
            entries.append({"path": path, "label": os.path.basename(path) or path,
                            "present": os.path.exists(path)})
    return entries


def video(dev_dir, configured):
    # index0 is the video stream; index1 of the same device carries no picture.
    return _scan(os.path.join(dev_dir, "v4l", "by-path", "*-video-index0"), configured)


def serial(dev_dir, configured):
    return _scan(os.path.join(dev_dir, "serial", "by-path", "*"), configured)
