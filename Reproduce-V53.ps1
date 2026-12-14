param([ValidateSet("cpu","cuda")][string]$Device="cpu")
$ErrorActionPreference="Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($Device -eq "cuda") { & .\Build-Volley.ps1 }
    uv run --locked python calibration/v53/proof53.py --device $Device
    if ($LASTEXITCODE) {throw "V5.3 verification failed"}
} finally {Pop-Location}
