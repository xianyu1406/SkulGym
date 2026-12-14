param([ValidateSet("cpu","cuda")][string]$Device = "cpu")
$ErrorActionPreference = "Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    uv run --locked python calibration/v35/reproduce.py --device $Device
    if ($LASTEXITCODE -ne 0) { throw "First-hit offline verification failed" }
} finally {
    Pop-Location
}
