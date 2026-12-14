param([ValidateSet("cpu","cuda")][string]$Device="cpu",
    [ValidateSet("all","search","trials")][string]$Section="all",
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
    $runArgs=@('-u','calibration/v54/verify54.py','--device',$Device,'--section',$Section)
    if($Python){& $Python @runArgs}
    else {uv run --locked python @runArgs}
    if($LASTEXITCODE){throw "V5.4 verification failed"}
} finally {
    $env:CUBLAS_WORKSPACE_CONFIG=$priorC
    $env:OMP_NUM_THREADS=$priorThreads
    $env:PYTHONPATH=$priorSource
    Pop-Location
}
