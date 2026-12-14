param([ValidateSet("cpu","cuda")][string]$Device="cpu",
    [ValidateSet("all","simulation","trials")][string]$Section="all",
    [string]$Python="")
$ErrorActionPreference="Stop"
Push-Location -LiteralPath $PSScriptRoot
$priorSource=$env:PYTHONPATH
$priorC=$env:CUBLAS_WORKSPACE_CONFIG
$priorThreads=$env:OMP_NUM_THREADS
try {
    $env:CUBLAS_WORKSPACE_CONFIG=":16:8"
    $env:OMP_NUM_THREADS="2"
    $env:PYTHONPATH=(Join-Path $PSScriptRoot 'src')
    if ($Device -eq 'cuda') {& .\Build-Passage.ps1}
    $runArgs=@('-u','calibration/v55/verify55.py','--device',$Device,'--section',$Section)
    if($Python){& $Python @runArgs}
    else {uv run --locked python @runArgs}
    if($LASTEXITCODE){throw "V5.5 verification failed"}
} finally {
    $env:CUBLAS_WORKSPACE_CONFIG=$priorC
    $env:OMP_NUM_THREADS=$priorThreads
    $env:PYTHONPATH=$priorSource
    Pop-Location
}
