# Installation

Set up and prove **one target first**, then add the others.

1. [Parts](#1-parts)
2. [Pico firmware](#2-pico-firmware)
3. [Wiring](#3-wiring)
4. [Test the Pico](#4-test-the-pico)
5. [Install Debian on the KVM box](#5-install-debian-on-the-kvm-box)
6. [Install MultiKVM](#6-install-multikvm)
7. [Configure the targets](#7-configure-the-targets)
8. [Updating and removing](#8-updating-and-removing)
9. [Troubleshooting](#9-troubleshooting)

## 1. Parts

**KVM box:** an x86 mini PC or board (for example Intel N150) with wired Ethernet, and per
target one USB 3 port and one USB 2 port. A powered hub can add ports.

**Per target:**

| Qty | Part |
|---|---|
| 1 | MS2130 USB HDMI capture device |
| 1 | CP2102 USB to UART module with a 5 V pin |
| 1 | Raspberry Pi Pico (RP2040; not tested on the Pico 2) |
| 4 | PC817 optocoupler |
| 1 | 1N5817 Schottky diode |
| 2 | 330 Ω resistor |
| 2 | 1 kΩ resistor |
| 1 | HDMI cable |
| 1 | Control cable, 4 or more cores, about 2-3 m at most (Cat5e works) |
| 1 | USB cable or adapter from the Pico to the target (an internal header is fine) |

## 2. Pico firmware

Build `multikvm_pico.uf2` as described in [firmware/README.md](../firmware/README.md).

To flash it: unplug the Pico, hold **BOOTSEL** while plugging it into a computer, and copy the
`.uf2` file to the `RPI-RP2` drive. The Pico restarts by itself.

This replaces whatever was on the Pico, including pico-hid. PiKVM software does not work with
this firmware.

## 3. Wiring

Unplug the target from mains power before working inside it.

### Control cable

| CP2102 (at the KVM box) | Pico (at the target) |
|---|---|
| TXD | GP21 (pin 27) |
| RXD | GP20 (pin 26) |
| GND | GND |
| 5V | VSYS (pin 39), through the 1N5817 with its stripe towards the Pico |

The 5 V wire keeps the Pico running when the target is off, so it can press the power button.
The diode stops the two power sources feeding each other.

If you use RJ45 connectors, label them clearly: plugging one into a network port could damage
equipment.

### Power and reset buttons

One PC817 for each:

| PC817 pin | Connects to |
|---|---|
| 1 (anode, by the dot) | GP14 (pin 19, power) or GP15 (pin 20, reset), through 330 Ω |
| 2 (cathode) | Pico GND |
| 3 (emitter) | the lower-voltage pin of that switch header |
| 4 (collector) | the higher-voltage pin of that switch header |

To find the higher pin, measure across the two while the target has standby power. A positive
reading means the red probe is on the higher pin. Leave the case button connected too.

### Power and HDD lights

One PC817 for each:

| PC817 pin | Connects to |
|---|---|
| 1 (anode, by the dot) | motherboard LED+, through 1 kΩ |
| 2 (cathode) | motherboard LED- |
| 3 (emitter) | Pico GND |
| 4 (collector) | GP16 (pin 21, power) or GP17 (pin 22, HDD) |

Leave the case LED connected to the same header pins, and check that it still lights properly.

### Video and USB

- Target HDMI output to the MS2130, MS2130 to a USB 3 port on the box.
- Pico USB to the target.
- CP2102 to a USB port on the box.

Set the target's display to 1920x1080 at 60 Hz. If you want to see the BIOS, make sure the
target shows it on this output.

## 4. Test the Pico

Do this before installing the box, from any computer with Python and `pyserial`, with the
CP2102 plugged into it and the Pico's USB in the target.

```sh
pip install pyserial
python tools/kvmtest.py COM5            # Windows: the CP2102's port in Device Manager
```

On Debian, use `sudo apt install python3-serial` and `sudo python3 tools/kvmtest.py /dev/ttyUSB0`.

| Command | Expected |
|---|---|
| `status` | A firmware version, and USB connected |
| `type hello` | Text appears in an editor on the target |
| `move 0.5 0.5` | Pointer jumps to the middle of the screen |
| `click right` | A context menu |
| `power`, `reset` | The target responds (test these last) |

## 5. Install Debian on the KVM box

Use the Debian 13 amd64 netinst image, booted in UEFI mode.

- **Partitioning:** "Guided - use entire disk", then "All files in one partition". This erases
  the disk. Skip encryption, which would need a passphrase at every boot.
- **Software selection:** only **SSH server** and **standard system utilities**, no desktop.
- **BIOS:** set "restore on AC power loss" to on, so the box comes back after a power cut.
- **Network:** give the box a fixed address, for example with a DHCP reservation on your router.

## 6. Install MultiKVM

Copy the project folder to the box. From the folder above it, on your own computer:

```sh
scp -r MultiKVM <user>@<box-ip>:
```

Then on the box:

```sh
su -                                  # or prefix the next command with sudo
sh /home/<user>/MultiKVM/os/install.sh
```

The script installs uStreamer and the Python libraries from Debian, creates a `multikvm`
service user, makes a self-signed certificate and asks for an install password (8 characters
or more), which you use once to create the first administrator. It is safe to run again.

### H.264 (optional)

The installer adds `ffmpeg` and Intel's video driver for the **H.264** toolbar option. It needs an
Intel processor with Quick Sync. Some processors can only encode with
`intel-media-va-driver-non-free`: add `non-free` to the Debian sources (`Components:` in
`/etc/apt/sources.list.d/debian.sources`, or the `deb` lines in `/etc/apt/sources.list`), then run
the installer again. If H.264 does not start, `journalctl -u multikvm` shows ffmpeg's reason.

## 7. Configure the targets

Open `https://<box-ip>`, accept the certificate warning and log in. Include `https://`: nothing
listens on plain port 80. The first time, enter the install password and create your administrator
account. Then choose **Settings**. Add other users under **Users** and set up email under **Email**.

1. Plug in **only one target's** capture device and CP2102.
2. Press **Rescan devices**, then **Add computer**. The new entry picks the unused devices.
3. Set its name, then **Save changes**. Changes apply at once, with no restart.
4. Check that it says **Pico replying** and that **Show picture** shows the target. The first
   picture can be blank while the capture starts; press it again.
5. Repeat for each target.

Devices are remembered by **physical USB port**, so keep each target's cables in the same ports
afterwards.

The page saves to `/var/lib/multikvm/targets.json`. Once that file exists it replaces any
`[[target]]` blocks in `config.toml`. To set targets by hand instead, run `multikvm-devices` for
the device paths, add blocks like this to `config.toml`, and run `systemctl restart multikvm`:

```toml
[[target]]
id = "pc1"                 # short and unique: lower case letters, digits, dashes
name = "Desktop"           # shown on the web page
video = "/dev/v4l/by-path/...-video-index0"
serial = "/dev/serial/by-path/..."
resolution = "1920x1080"
fps = 60
```

### Other settings

These are in `/etc/multikvm/config.toml`, above any `[[target]]` block. Restart after a change.

| Setting | Default | Meaning |
|---|---|---|
| `host` | `127.0.0.1` | Address to listen on. The example config uses `0.0.0.0` (the whole network). |
| `port` | `443` | Web port. Installs made before 443 became the default keep 8443 until you change it here. |
| `cert`, `key` | none | HTTPS certificate and key. Required for any `host` other than `127.0.0.1`. |
| `state_dir` | `/var/lib/multikvm` | Where macros and the Settings page's targets are saved |

### Security

Anyone who logs in has keyboard, screen and power control of every target. Use strong
passwords and do **not** forward the port from the internet. For remote access, use a VPN such
as WireGuard or Tailscale.

## 8. Updating and removing

### Update from the web page

**Update now** on the Settings page fetches the newest version from a Git repository and installs it.

> Whoever can push to that repository can run anything on the box as root. Use your own
> repository and protect the account with two-factor login.

1. Create an empty repository (for example on GitHub), then publish the project from your
   computer, in the project folder:

   ```sh
   git init -b main
   git add .
   git commit -m "MultiKVM"
   git remote add origin https://github.com/<you>/MultiKVM.git
   git push -u origin main
   ```

2. On the box, run the new `install.sh` once by hand (copy the files over as before). This
   installs the updater.
3. Put the address in `/etc/multikvm/update.conf`:

   ```sh
   REPO=https://github.com/<you>/MultiKVM.git
   BRANCH=main
   ```

For a **private** repository, make a key as root, add the public part to the repository as a
read-only deploy key, and use the SSH address:

```sh
ssh-keygen -t ed25519 -N "" -f /root/.ssh/id_ed25519
cat /root/.ssh/id_ed25519.pub
ssh -T git@github.com          # once: check the fingerprint against GitHub's, then accept
```

```sh
REPO=git@github.com:<you>/MultiKVM.git
```

From then on: commit, push, and choose **Update now** on the Settings page. If the new version does not
start, the box reinstalls the previous one. This needs an earlier update or an install from a
Git clone to go back to. Details are in `journalctl -u multikvm-update`.

The button updates the KVM box only, not the Pico firmware or Debian itself.

### Update by hand

Copy the new files to the box and run `install.sh` again. Your config, password,
certificate, targets and macros are kept. The service restarts, so log in again.

**Change your password:** use **Forgot your password?**, or **Send password link** on the Admin page.

**Locked out with no working email:** remove all accounts, then create the first administrator again
with the install password. To change the install password too, run the second command.

```sh
rm /var/lib/multikvm/users.json
python3 /opt/multikvm/kvmd.py --set-password   # only if you have forgotten it
systemctl restart multikvm
```

**New certificate** (it lasts 825 days): delete `/etc/multikvm/key.pem`, run `install.sh`
again, and restart the service.

**Back up:** `/etc/multikvm/` and `/var/lib/multikvm/`.

**Remove:**

```sh
systemctl disable --now multikvm multikvm-update.path multikvm-power.path
rm /etc/systemd/system/multikvm* /usr/local/bin/multikvm-devices /usr/local/sbin/multikvm-update /usr/local/sbin/multikvm-power
rm -rf /opt/multikvm /etc/multikvm /var/lib/multikvm /var/lib/multikvm-update
userdel multikvm
```

## 9. Troubleshooting

Start with the service log:

```sh
journalctl -u multikvm -e
```

| Problem | Check |
|---|---|
| `useradd: not found` | You used `su` without the dash. Use an up-to-date `install.sh`, or run `su -`. |
| Box gets the wrong IP address | `ip -br addr` shows which network port and MAC are in use. Delete the old DHCP lease on the router and reboot. |
| Page does not load | `systemctl status multikvm`. Use `https://`, and add the port if `config.toml` has one other than 443. |
| "No reply from the Pico" | TXD and RXD crossed as in the table, ground connected, 5 V reaching the Pico, `serial` path correct. |
| "USB not connected" | The Pico's USB cable to the target. A target that is off can show this too. |
| No video | HDMI connected and target awake, `video` path ends in `-video-index0`, capture device on USB 3. `v4l2-ctl -d <video path> --list-formats-ext` should list MJPG at your resolution and frame rate. |
| Target will not power on | Switch PC817 orientation. Try the case button. Check the Pico has 5 V with the target off. |
| Power light always off | Light PC817 orientation and LED+/LED- polarity. |
| Wrong target's video or control | Cables moved to different USB ports. Choose the devices again on the Settings page. |
