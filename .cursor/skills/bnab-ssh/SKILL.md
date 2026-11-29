---
name: bnab-ssh
description: >-
  Connect to the BNAB Ubuntu VPS over SSH using the project key, run remote
  commands, and install the public key. Use when accessing the BNAB server,
  debugging deploy, copying files, or when the user mentions bnab-vps / VPS SSH.
---

# BNAB SSH

## Connection source of truth

1. Read `deploy/bnab-vps/vps-connection.local.yml` (preserved after Budgero reset).
2. Prefer SSH Host alias **`bnab-vps`** (see `~/.ssh/config`).
3. Key: `~/.ssh/bnab_ubuntu_install_ed25519` or `~/.ssh/bnab_vps_ed25519` (private stays on the workstation; never commit).

**Note:** Workspace code is now [Budgero](https://github.com/tombadilo-bombadilo/budgero); these skills still target the old BNAB VPS when needed.

## Connect

```bash
ssh bnab-vps
```

One-shot remote command:

```bash
ssh bnab-vps -- '<remote command>'
```

Windows PowerShell equivalent:

```powershell
ssh bnab-vps -- hostname; uname -a
```

## First-time pubkey install

If the server only has password/console access, from the repo root:

```powershell
pwsh deploy/scripts/install-ssh-key.ps1
```

Or manually:

```bash
ssh-copy-id -i ~/.ssh/bnab_vps_ed25519.pub -o IdentitiesOnly=yes USER@HOST
```

Then verify: `ssh bnab-vps -- 'echo ok && whoami'`.

## Rules

- Never print or commit the private key.
- Do not disable host key checking permanently (`StrictHostKeyChecking accept-new` only for first connect if needed).
- Prefer non-root user from connection file; use `sudo` only when required.
- App directory default: `/opt/bnab`.

## Related

- Deploy workflow: skill `bnab-deploy`
- Programmatic API: skill `bnab-api` · memory `budgero-api.md`
- Topics: `docs/MEMORY.md` / agent store `memory/bnab-project.md`
