# Upload release ZIP assets to an existing GitHub Release.
# Credentials: set $env:GITHUB_TOKEN before running. NEVER hardcode tokens in scripts.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\upload_assets.ps1 [-ReleaseId <id>] [-Dist <dir>] [-Assets @(...)]
#   -ReleaseId defaults to $env:GITHUB_RELEASE_ID.
#   -Dist defaults to <repo>\dist.
#   -Assets defaults to every *.zip in -Dist plus SHA256SUMS.txt when present.
param(
    [string]$ReleaseId = $env:GITHUB_RELEASE_ID,
    [string]$Dist,
    [string[]]$Assets = @()
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent
if (-not $env:GITHUB_TOKEN) {
    throw 'Set $env:GITHUB_TOKEN first (never store tokens in scripts)'
}
if (-not $ReleaseId) {
    throw 'ReleaseId not specified: pass -ReleaseId or set $env:GITHUB_RELEASE_ID'
}
if (-not $Dist) { $Dist = Join-Path $repoRoot 'dist' }
if (-not $Assets -or $Assets.Count -eq 0) {
    # Documented release asset set = portable/source ZIPs + SHA256SUMS.txt
    # (release notes template and docs/github-research.md both promise it).
    # A *.zip-only glob silently drops the checksum file, leaving the notes'
    # checksum download link broken, so add it explicitly when present.
    $Assets = @(Get-ChildItem (Join-Path $Dist '*.zip') | ForEach-Object Name)
    if (Test-Path (Join-Path $Dist 'SHA256SUMS.txt')) { $Assets += 'SHA256SUMS.txt' }
}
$remote = git remote get-url origin
if ($remote -notmatch 'github\.com[:/]([^/]+)/([^/.]+)') {
    throw "Cannot parse GitHub remote from: $remote"
}
$repo = "$($matches[1])/$($matches[2])"
$h = @{
    "Authorization"  = "token $env:GITHUB_TOKEN"
    "Accept"         = "application/vnd.github+json"
    "User-Agent"     = "firstcoat-release"
    "Content-Type"   = "application/octet-stream"
}
$failedAssets = @()
foreach ($f in $Assets) {
    $name = [Uri]::EscapeDataString($f)
    $uri = "https://uploads.github.com/repos/$repo/releases/$ReleaseId/assets?name=$name"
    $ok = $false
    foreach ($attempt in 1..4) {
        try {
            $r = Invoke-RestMethod -Uri $uri -Method Post -Headers $h -InFile (Join-Path $Dist $f)
            Write-Output "OK: $($r.name)"
            $ok = $true
            break
        }
        catch {
            Write-Output "retry ${attempt}: $f - $($_.Exception.Message)"
            Start-Sleep 20
        }
    }
    if (-not $ok) {
        # Round 79: a failed asset used to print FAIL and keep going, and the
        # script still ended with exit code 0 because the final success banner
        # was its last statement. A caller checking $LASTEXITCODE would believe
        # every asset was uploaded. Collect the failures and exit non-zero below.
        Write-Output "FAIL: $f"
        $failedAssets += $f
    }
}
if ($failedAssets.Count -gt 0) {
    Write-Output "FAILED: $($failedAssets.Count) asset(s) not uploaded: $($failedAssets -join ', ')"
    exit 1
}
Write-Output "ALL DONE"
