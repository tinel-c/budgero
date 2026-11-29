# BNAB VPS connection assets

SSH connection details and keys for the Ubuntu VPS that hosts **https://bnab.top**.

| Path | Purpose |
|------|---------|
| `vps-connection.local.yml` | Host / user / paths (gitignored) |
| `keys/*.pub` | Public deploy / install keys (private keys stay local only) |

Production Compose lives in [`../budgero/`](../budgero/). Skills: **`bnab-ssh`**, **`bnab-deploy`**.

Do **not** commit `vps-connection.local.yml` or private keys.
