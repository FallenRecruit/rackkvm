# KVM box files

`install.sh` sets up MultiKVM on Debian 13. The full steps are in the
[installation guide](../docs/INSTALL.md#5-install-debian-on-the-kvm-box).

| File | Installed to |
|---|---|
| `config.example.toml` | `/etc/multikvm/config.toml` (only if missing) |
| `multikvm.service` | `/etc/systemd/system/` |
| `multikvm-devices` | `/usr/local/bin/` |
| `multikvm-update` | `/usr/local/sbin/` |
| `multikvm-update.path`, `multikvm-update.service` | `/etc/systemd/system/` |
| `multikvm-power` | `/usr/local/sbin/` |
| `multikvm-power.path`, `multikvm-power.service` | `/etc/systemd/system/` |
| `update.conf.example` | `/etc/multikvm/update.conf` (only if missing) |
