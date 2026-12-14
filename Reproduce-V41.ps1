param([ValidateSet("cpu","cuda")][string]$Device = "cpu",[switch]$FullSearch)
$ErrorActionPreference = "Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($Device -eq "cuda") {
        & .\Build-Duel.ps1
        & .\Build-Duel41.ps1
    }
    $extra = @()
    if ($FullSearch) { $extra += "--search" }
    uv run --locked python calibration/v41/reproduce41.py --device $Device @extra
    if ($LASTEXITCODE -ne 0) { throw "V4.1 verification failed" }
} finally { Pop-Location }
