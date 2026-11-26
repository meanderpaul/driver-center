# Driver Center

A friendly driver and firmware manager for Ubuntu, designed to feel familiar
to people coming from Windows. Think Device Manager plus Windows Update for
drivers, without opening a terminal.

| Tab | What it does |
|---|---|
| **Devices** | Every component in your PC, grouped like Device Manager, with the driver each one uses and a warning when something has no driver. |
| **Drivers** | The drivers your computer is using right now, grouped by type: Graphics, Network and Wi-Fi, Bluetooth, Sound, Cameras, Storage, Input, Printers, and a collapsed System and USB section. Each one says where it comes from (built into Ubuntu or an extra driver) and which devices use it. Devices with no driver are flagged at the top. |
| **Find Other Drivers** | A button on the Drivers tab, for when something isn't working. It lists the other drivers Ubuntu offers (NVIDIA, Broadcom Wi-Fi, OEM packages) with a clear **Recommended** choice and one-click install or switch back. |
| **Firmware** | BIOS/UEFI, SSD, dock and peripheral firmware updates through fwupd and the Linux Vendor Firmware Service. |
| **History** | Every driver and firmware change, with **Undo** for the latest driver change. |

Extras:

- **Secure Boot help.** Ubuntu's pre-signed NVIDIA modules are used when they
  exist, so most people never see a key prompt. When a driver has to be built
  locally, Driver Center asks for a one-time password and then shows a
  step-by-step guide for the blue "Perform MOK management" screen.
- **Real progress bars** from apt's machine-readable status output.
- **Restart banner** whenever a change needs a reboot.
- **Show Terminal Commands** (main menu) reveals the command behind every
  action, so beginners can learn and experienced users can verify.

## Install

Requires Ubuntu 24.04 LTS or newer (libadwaita 1.4+).

Download `driver-center_1.1.0_all.deb` from Releases, then:

```sh
sudo apt install ./driver-center_1.1.0_all.deb
```

Open **Driver Center** from the app grid. To uninstall:
`sudo apt remove driver-center`.

## Build from source

```sh
./build-deb.sh            # creates dist/driver-center_<version>_all.deb
python3 -m unittest discover -s tests -v
./run-dev.sh              # run from the source tree
```

### Snap

```sh
snapcraft pack            # creates driver-center_<version>_all.snap (or _amd64)
sudo snap install --classic --dangerous ./driver-center_*.snap
```

The snap uses **classic** confinement, because installing drivers needs the
computer's own apt, ubuntu-drivers, mokutil and fwupd. The Snap Store must
approve classic confinement before the first release. It runs with the
desktop's own Python and GTK 4 / libadwaita.

### Publish to GitHub

```sh
./push-to-github.sh "What changed"
```

Pushing a `v*` tag makes GitHub Actions build the `.deb`, test that it
installs, and attach it to the release.

## How it works

- **UI:** Python + GTK4 + libadwaita (`src/driver_center`).
- **Devices:** `lspci -vmmnnk` and `/sys/bus/usb/devices`.
- **Installed drivers:** the driver bound to each device in sysfs, `modinfo`
  for its description and whether it ships with the kernel, and `dpkg-query`
  for extra driver packages. This is fast, so the tab opens quickly.
- **Find Other Drivers:** `ubuntu-drivers devices`, run only when you ask. Changes go through
  `pkexec` to a small helper (`/usr/libexec/driver-center/driver-center-helper`)
  with its own polkit action. The helper **only** installs or removes packages
  that `ubuntu-drivers` offers for this machine, so the password prompt can't
  be used to install anything else.
- **Firmware:** `fwupdmgr --json`. fwupd asks for authorization itself.
- **History:** the helper logs driver changes to
  `/var/lib/driver-center/history.jsonl`; firmware history comes from fwupd.

## Changes

- **1.1.0:** The Drivers tab now focuses on installed drivers, grouped by type.
  Other available drivers moved behind **Find Other Drivers**.
- **1.0.0:** First release.

## License

GPL-3.0-or-later. Copyright 2026 Meanderpaul.
