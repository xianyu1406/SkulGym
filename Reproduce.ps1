param([ValidateSet('cpu','cuda')][string]$Device='cpu')
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
try {
    uv run --locked python tools/v2.py --mode reproduce --out reports-v2/recomputed --device $Device
    if ($LASTEXITCODE -ne 0) { throw 'Offline reconstruction failed' }
} finally {
    Pop-Location
}
