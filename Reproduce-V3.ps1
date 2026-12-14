param([ValidateSet('cpu','cuda')][string]$Device='cpu')
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    uv run --locked python calibration/v3/verify.py --device $Device
    if ($LASTEXITCODE -ne 0) { throw 'V3 offline verification failed' }
} finally {
    Pop-Location
}
