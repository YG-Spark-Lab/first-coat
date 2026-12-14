# Upload release ZIP assets to an existing GitHub Release.
# Credentials: set $env:GITHUB_TOKEN before running. NEVER hardcode tokens in scripts.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\upload_assets.ps1 [-ReleaseId <id>] [-Dist <dir>] [-Assets @(...)]
#   -ReleaseId defaults to $env:GITHUB_RELEASE_ID.
#   -Dist defaults to <repo>\dist.
#   -Assets defaults to every *.zip in -Dist.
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
    $Assets = Get-ChildItem (Join-Path $Dist '*.zip') | ForEach-Object Name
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
    if (-not $ok) { Write-Output "FAIL: $f" }
}
Write-Output "ALL DONE"
