# Usage

Open `https://<box-ip>` and log in with your email address and password. A login lasts 12 hours,
or until you sign out or the service restarts.

**Forgot your password?** on the login page emails you a link that works once, for an hour. It needs
email to be set up (see below).

## Choosing a target

The buttons at the top are your computers. The dot shows the power light:

| Dot | Meaning |
|---|---|
| Green | On |
| Amber | Blinking, usually asleep |
| Grey | Off, or the Pico is not replying |

Click one to see its screen and control it. Two small boxes on the lower toolbar line then show that
computer's lights: power, disk activity and the USB connection in one, and Num, Caps and Scroll Lock
in the other. Green is on, and amber is a blinking power light or a suspended USB connection. Hover a
light to read its state. **Status lights** under **Preferences** sets whether the lights in each box
are stacked or side by side.

Video only runs while someone is watching. See **Sharing a computer** for what happens when two
people open the same one.

## Keyboard

Click the video first. A blue border means your keys go to the target.

Your browser and operating system keep some shortcuts for themselves (Ctrl+W, Alt+Tab, the
Windows key and so on):

- Use the **Ctrl+Alt+Del**, **Win** and **Alt+Tab** buttons, or a macro.
- Or click **Fullscreen**. In Chrome and Edge this sends nearly all keys to the target. Hold
  Esc to leave.

Ctrl+V is sent to the target and pastes the **target's** clipboard. To send text from your own
computer, use **Paste**.

## Mouse

**Normal mode:** the target's pointer follows yours over the video.

**Relative mouse:** for BIOS screens, games or anything where the pointer misbehaves. Press its
button, then click the video to capture your mouse. Press Esc to release it.

## Power

| Button | Does |
|---|---|
| Power | A short press, like the case button |
| Reset | A short press of reset |
| Force off | Holds power for 5 seconds. Unsaved work on the target is lost. |

Each asks you to confirm and names the target.

## Paste

Click **Paste**, put your text in the box and choose **Type it**. The text is typed as
keystrokes, so click where it should go on the target first.

- Every new line presses Enter, which runs commands in a terminal.
- The target must use a US keyboard layout. Characters not on one are skipped.
- Turn off Caps Lock on the target.
- **Stop typing** appears while a long paste runs. Switching browser tab or target also stops it.

## Screenshot

**Screenshot** downloads the current picture as a JPEG named after the target and time (UTC).

To save straight into a folder, go to **Settings**, **Preferences**, **Screenshots**, **Choose
folder**. This works in Chrome and Edge on a computer, and in Brave once
`brave://flags/#file-system-access-api` is on. It is remembered by that browser only. The browser may
ask to allow access again after a restart. If the folder cannot be written to, the picture is
downloaded instead. The box shows the steps for the browser you are using.

## Macros

A macro is a saved list of steps. Click **Macros**, enter a name and steps, then **Save**.
Macros are shared by every target and every browser. **Edit** loads one into the form; saving
under the same name replaces it.

| Step | Meaning |
|---|---|
| `type some text` | Types the text. It does not press Enter. |
| `key ctrl+alt+t` | Presses keys together |
| `wait 500` | Pauses, in milliseconds (at most 60000) |

Keys for `key`:

- Held keys: `ctrl`, `shift`, `alt`, `win`, `altgr`
- Letters, digits, punctuation, and `f1` to `f12`
- `enter`, `esc`, `tab`, `space`, `backspace`, `delete`, `insert`, `home`, `end`, `pageup`,
  `pagedown`, `up`, `down`, `left`, `right`, `capslock`, `printscreen`

Example, opening a command prompt on Windows:

```
key win+r
wait 500
type cmd
key enter
```

Macros are stored unencrypted on the box. Do not put passwords in them.

## Accounts

There are two kinds of user. **Users** can view and control only the computers ticked for them,
including their power buttons, and use the shared macros. **Administrators** can use every computer
and see every category under **Settings**.

**First time:** the login page asks for the install password, then creates the first administrator.
The install password is not used after that.

The sidebar on those pages lists the categories: **My account**, **Preferences**, **Video**, **Status**, **Devices**,
**Users**, **Email**, **Certificate**, **Branding**, **Audit log**, **Updates and power**, and **Backup and reset**. **Light / dark** switches the
colours; each browser remembers its choice.

**Users and email:**

- **Users:** add someone by first name, last name and email. They get a link, valid for three days,
  to choose their password. If email is not set up, or sending fails, the link is shown so you can
  pass it on. **Send password link** sends a new one. **Remove** signs them out at once.
  A new user has no computers: tick the ones they may use under their name. Changes apply at once,
  and unticking one disconnects them from it.
- **Email:** your mail server, port, security, login, the sender address, and the web address people
  use to reach the KVM (emailed links start with it). Press **Save**, then **Send test email**,
  which goes to your own address. If the test fails because the certificate is for a different
  hostname, tick **Allow a certificate issued for another hostname**. The certificate must still be
  trusted and in date, so a self-signed one is rejected either way.

- **Backup and reset:** each needs your password.
  - **Download backup** saves computers, macros, users and email settings. The file includes the
    mail password, so keep it private.
  - **Restore** replaces all of those with a backup file and signs everyone out. Log in with an
    account from the backup.
  - **Factory reset** erases all of those. The next visit shows the setup page, which asks for the
    install password again. The certificate, `config.toml` and update settings are kept.

The setup page is only available while the box has no accounts.

The mail password is stored on the box in a file only the service can read, not encrypted.

## Install it as an app

MultiKVM can have its own window, icon and Start menu or home screen entry.

- **Chrome:** the install icon at the right of the address bar, or menu, **Cast, save and share**,
  **Install page as app**.
- **Edge:** menu, **Apps**, **Install this site as an app**.
- **Brave:** the same as Chrome, though the menu wording may differ.
- **Android:** menu, **Add to Home screen**. **iPhone and iPad:** Share, **Add to Home Screen**.

The browser only offers a full install when it trusts the box's certificate. With the self-signed
one it may only make a shortcut. It still needs the box to be reachable: nothing works offline.

## My account

**Settings** on the main page opens **My account**, where every user changes their password (their
current one is needed). Light / dark and Sign out are in the sidebar. Changing the password signs that user out everywhere
else and cancels any unused reset link.

## Preferences

**Settings**, **Preferences** holds your own choices, saved with your account:

- **Pointer colour:** the ring others see when you point something out.
- **Settings menu on phones:** a row you scroll sideways, or a drop-down list.
- **Top right button** (under **Main page**, with the next few choices): the **Settings** button, or a user icon whose menu has Settings, Light / dark
  and Sign out. On a phone the icon stays on the top line.
- **Top bars:** fixed, or floating over the picture as one panel, so the picture gets the whole
  window. Drag it by the dotted handle, and drag its bottom right corner to make it wider or narrower (the
  buttons rearrange to suit). Double-click the dotted handle to put it back. Each browser
  remembers where it was left. **Fullscreen** still shows the picture only.
  Or float only the Remote System Tool Bar: the KVM Bar stays fixed at the top and the tool bar
  becomes its own panel. On phones and touch screens the tool bar stays in the **Menu** instead.
- **Fade floating bars:** hides the floating panel while the pointer is away from it, and brings it
  back when you move near. On a touch screen, the first tap where it was only brings it back.
- **Status lights:** stacked or side by side.

## Video format

The picture is **MJPEG** by default: the capture chip's own frames, with the least delay, but often
over 100 Mbit/s for a moving 1080p60 screen. Press **H.264** on the toolbar to have the box's Intel
Quick Sync encode it instead, which uses a small fraction of that, at the cost of a little delay.
Each browser remembers its own choice, so you can use MJPEG at your desk and H.264 over Wi-Fi or a
VPN. Each H.264 viewer runs its own encoder.

**Settings**, **Video** sets your H.264 quality: **Low**, **Medium**, **High** (the default) or
**Best**, or **Custom network target**. It is saved with your account and used the next time the
picture starts.

**Frame rate** limits the H.264 picture to 30, 20, 15 or 10 a second, which saves network. It
cannot go above the capture rate set for the computer.

**Still screen** sends fewer pictures while nothing changes: one every 5, 10 or 30 seconds instead
of about one a second. It applies to MJPEG and H.264. A change is sent straight away. Small
differences, such as the noise a capture device adds to a still screen, are ignored, so a change too
faint to see in an eighth-size copy waits for the next refresh. Each time such a video stops, the box
logs how much it held back and how much noise it saw:

    journalctl -u multikvm | grep "still screen"

The custom target is from 1 to 100 Mbit/s for each viewer. It is what the encoder aims for while the
screen is moving; a still screen uses much less. Some processors, including the N150's low-power
encoder, need Intel's HuC firmware for this mode (Debian's `firmware-intel-graphics`). If H.264 only fails with
a custom target, pick one of the four levels instead.

H.264 needs Chrome, Edge or another browser with WebCodecs. If it cannot start, the page goes back
to MJPEG and says so.

## Certificate

**Settings**, **Certificate** (administrators) shows the names, issuer and expiry date of the
certificate in use, and takes a new one: a PEM certificate file (with any intermediate
certificates after your own) and its PEM private key without a passphrase. It takes effect at once.
The key is kept on the box in a file only the service can read, and is not part of backups.
**Go back to the installer's** removes the uploaded one.

If the new certificate stops you getting in, run `sudo rm /var/lib/multikvm/tls.pem` and
`sudo systemctl restart multikvm` on the box.

## Branding

**Settings**, **Branding** (administrators) replaces the name "MultiKVM", the logo and the accent
colour, on every page including login, in emails, and on the installed web app. A logo is redrawn
as a square PNG and also becomes the browser tab icon. Leave the name empty, remove the logo or
untick the colour to go back to the standard look. Branding is part of backups, and factory reset
clears it. An app already installed on a phone or computer may keep its old name and icon until it
is installed again.

## Audit log

**Settings**, **Audit log** (administrators) lists changes made on the settings pages: when, who,
from which address, the category and what, and can be filtered by category. It covers users and their computers, computer and email settings,
passwords and personal preferences, the certificate, backups, restores, factory reset, updates and
power. It shows the newest 500; older entries are trimmed once the file passes 1 MB, keeping 2000. Passwords
and keys are never recorded. The pages cannot edit or clear it, a factory reset or restore leaves
it in place, and it is not part of backups. Logins and use of the computers are not recorded.

## Sharing a computer

Several people can watch the same computer, but **only one has control** of its keyboard, mouse and
power buttons. The first to open it gets control. Everyone else sees who has it and can press
**Request control**. The person with control gets **Allow** or **Decline**, and has 30 seconds to
answer. If they leave, control passes to whoever has been waiting longest. Administrators also have
**Take control**.

Without control, **clicking the picture flashes a ring with your name** on everyone's screen, to show
where to click. Pick the ring's colour under **Settings**, in **Preferences**.

**Ping**, in the top corner of the picture, is the network round trip between your browser and the
KVM box. It does not include the delay of capturing and showing the video.

## Settings

For administrators, **Settings** (under **Menu** on a phone) also covers the following.

**Status:** who is viewing which computer, how busy the connected network ports are (**Show graph** draws the last two minutes,
and each browser remembers whether it is on), and an estimate of
the USB traffic from each computer's capture device and serial adapter.

**Devices:** add, rename or remove computers and choose each one's capture device and serial
adapter. Press **Save changes** to apply. Changing a computer's devices disconnects anyone viewing it;
others are not affected. Removing all computers is allowed.

**Update:** shows the installed version number and the result of the last update. **Update now**
installs the newest version from your repository. It disconnects everyone, and you log in again
afterwards. Setting it up is covered in the
[installation guide](INSTALL.md#update-from-the-web-page).

**Changelog:** the last 100 changes in the installed version, with their version numbers and dates.
It lists what is already on the box, not what an update would bring.

**KVM box:** reboots or shuts down the KVM box, not the computers it controls; you type `reboot`
or `shutdown` to confirm. After a shutdown
you need the box's power button to start it again.

## Phone and tablet

**Menu** shows power, paste, macros and the other controls.

| Gesture on the video | Action |
|---|---|
| Tap | Left click |
| Press and hold | Right click |
| Drag | Move the pointer |
| Tap, then tap again and drag | Drag with the left button |
| Two-finger tap | Right click |
| Two-finger swipe up or down | Scroll |
| Pinch | Zoom. While zoomed, two fingers move the view instead of scrolling. |

With **Relative mouse** on, the screen works like a laptop trackpad.

**Keyboard** opens the phone's keyboard with a row of extra keys. Ctrl, Alt, Shift and Win
stay lit until the next key, so tap **Ctrl** and then `c` for Ctrl+C. Autocorrect and
predictive text can change what gets typed; check what appears on the target.

Turn the phone sideways for a bigger picture.
