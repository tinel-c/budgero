# Public keys only

These `.pub` files are safe to commit. Private keys stay in `~/.ssh/` on the workstation.

| File | Purpose |
|------|---------|
| `bnab_ubuntu_install_ed25519.pub` | Paste into VPS provider when installing Ubuntu |
| `bnab_vps_ed25519.pub` | Optional second key for ongoing deploy access |

Show + copy install key:

```powershell
pwsh deploy/scripts/show-ubuntu-install-pubkey.ps1
```
