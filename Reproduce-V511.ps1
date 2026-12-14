param([ValidateSet("cpu","cuda")][string]$Device = "cpu",[switch]$FullSearch)
$ErrorActionPreference = "Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($Device -eq "cuda") { & .\Build-Twin.ps1 }
    $extra = @()
    if ($FullSearch) { $extra += "--search" }
    uv run --locked python calibration/v511/reproduce511.py --device $Device @extra
    if ($LASTEXITCODE -ne 0) { throw "V5.1.1 verification failed" }
} finally { Pop-Location }
