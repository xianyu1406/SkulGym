param([ValidateSet("cpu","cuda")][string]$Device = "cpu")
$ErrorActionPreference = "Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($Device -eq "cuda") { & .\Build-Mob.ps1 }
    uv run --locked python calibration/v52/verify52.py --device $Device
    if ($LASTEXITCODE -ne 0) { throw "V5.2 verification failed" }
} finally { Pop-Location }
