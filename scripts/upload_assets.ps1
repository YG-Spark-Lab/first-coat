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
    $clientError = $false
    foreach ($attempt in 1..4) {
        try {
            $r = Invoke-RestMethod -Uri $uri -Method Post -Headers $h -InFile (Join-Path $Dist $f)
            Write-Output "OK: $($r.name)"
            $ok = $true
            break
        }
        catch {
            # Round 80: client errors cannot be fixed by resending the same
            # request. A bad/expired token (401), missing permission (403), a
            # wrong ReleaseId (404) or a duplicate asset name (422) used to burn
            # 4 x 20s of blind retries per asset before failing anyway. Read the
            # status off the exception: Windows PowerShell 5.1 raises WebException
            # and pwsh 7 raises HttpResponseException, both expose
            # .Response.StatusCode; a network failure has no Response and stays
            # $null, so it keeps the retry path below. 429 (rate limited) and 5xx
            # are transient and still retry. GitHub also answers 422 when an
            # asset with the same name already exists - a real conflict, not a
            # transient error, so it fails fast too.
            $sc = $null
            if ($_.Exception.Response) { $sc = [int]$_.Exception.Response.StatusCode }
            if ($sc -ge 400 -and $sc -lt 500 -and $sc -ne 429) {
                Write-Output "FAIL: $f - HTTP $sc client error, not retrying"
                $clientError = $true
                break
            }
            Write-Output "retry ${attempt}: $f - $($_.Exception.Message)"
            Start-Sleep 20
        }
    }
    if (-not $ok) {
        # Round 79: a failed asset used to print FAIL and keep going, and the
        # script still ended with exit code 0 because the final success banner
        # was its last statement. A caller checking $LASTEXITCODE would believe
        # every asset was uploaded. Collect the failures and exit non-zero below.
        # Round 80: the fast-fail path above already printed FAIL with the HTTP
        # status; print the plain FAIL only for retry-exhausted assets.
        if (-not $clientError) { Write-Output "FAIL: $f" }
        $failedAssets += $f
    }
}
if ($failedAssets.Count -gt 0) {
    Write-Output "FAILED: $($failedAssets.Count) asset(s) not uploaded: $($failedAssets -join ', ')"
    exit 1
}
Write-Output "ALL DONE"
