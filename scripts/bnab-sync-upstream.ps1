#Requires -Version 5.1
<#
.SYNOPSIS
  Fetch upstream Budgero master and rebase the BNAB overlay branch onto it.
#>
[CmdletBinding()]
param(
  [string]$OverlayBranch = 'chore/bnab-overlay',
  [switch]$Push,
  [switch]$StatusOnly
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Assert-CleanWorktree {
  $porcelain = git status --porcelain
  if ($porcelain) {
    throw "Working tree not clean. Commit or stash before sync.`n$porcelain"
  }
}

Write-Host "==> Fetching upstream and fork"
git fetch upstream
git fetch fork

Assert-CleanWorktree

$behindAhead = git rev-list --left-right --count "${OverlayBranch}...upstream/master" 2>$null
if (-not $behindAhead) {
  # Overlay may not exist locally yet
  Write-Host "Overlay branch '$OverlayBranch' not found locally yet."
  $behindAhead = 'n/a'
}
else {
  $parts = $behindAhead -split '\s+'
  Write-Host "  $OverlayBranch vs upstream/master: ahead=$($parts[0]) behind=$($parts[1]) (left=overlay, right=upstream)"
}

Write-Host "==> Fast-forward local master to upstream/master"
git checkout master
git merge --ff-only upstream/master

if ($StatusOnly) {
  Write-Host "Status-only: leaving master checked out."
  return
}

$exists = git show-ref --verify --quiet "refs/heads/$OverlayBranch"
if ($LASTEXITCODE -ne 0) {
  Write-Host "==> Creating $OverlayBranch from master"
  git checkout -b $OverlayBranch
}
else {
  Write-Host "==> Rebasing $OverlayBranch onto upstream/master"
  git checkout $OverlayBranch
  git rebase upstream/master
  if ($LASTEXITCODE -ne 0) {
    throw "Rebase failed. Resolve conflicts, then: git rebase --continue"
  }
}

if ($Push) {
  Write-Host "==> Pushing $OverlayBranch to fork and bnab (--force-with-lease)"
  git push fork "${OverlayBranch}:${OverlayBranch}" --force-with-lease
  git push bnab "${OverlayBranch}:${OverlayBranch}" --force-with-lease
}

Write-Host ""
Write-Host "Sync complete. On branch: $(git branch --show-current)"
Write-Host "  Dev checkout tip should be $OverlayBranch"
