param([ValidateSet("cpu","cuda")][string]$Device = "cpu")
$ErrorActionPreference = "Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($Device -eq "cuda" -and !(Test-Path -LiteralPath "duel-native/target/release/skul_duel.dll")) {
        & .\Build-Duel.ps1
    }
    uv run --locked python calibration/v4/reproduce.py --device $Device
    if ($LASTEXITCODE -ne 0) { throw "Duel verification failed" }
} finally {
    Pop-Location
}
