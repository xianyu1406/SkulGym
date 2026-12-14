# Dot-source in a project shell. Only this process and its children are affected.
$homeN = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../../work/chapter1')).Path
if([IO.Path]::GetPathRoot($homeN) -eq 'C:\'){ throw 'Use a project on a data drive' }
$env:TEMP="$homeN\tmp"
$env:TMP=$env:TEMP
$env:TMPDIR=$env:TEMP
$env:TORCH_HOME="$homeN\torch"
$env:CUDA_CACHE_PATH="$homeN\cuda"
$env:OMP_NUM_THREADS="2"
$env:OPENBLAS_NUM_THREADS="1"
$env:CUBLAS_WORKSPACE_CONFIG=":16:8"
$env:PYTHONUTF8="1"
$env:PYTHONDONTWRITEBYTECODE="1"
$env:PYTHONNOUSERSITE="1"
$env:UV_SYSTEM_CERTS='true'
$env:WARP_CACHE_PATH="$homeN\warp"
$env:PIP_CACHE_DIR="$homeN\pip"
$env:XDG_CACHE_HOME="$homeN\xdghome"
$env:TORCHINDUCTOR_CACHE_DIR="$homeN\inductor"
$env:TRITON_CACHE_DIR="$homeN\triton"
$env:NUMBA_CACHE_DIR="$homeN\numba"
$env:NPM_CONFIG_CACHE="$homeN\npm"
$env:HF_HOME="$homeN\hf"
$env:PYTHONPYCACHEPREFIX="$homeN\pycache"
$env:UV_CACHE_DIR = Join-Path (Split-Path $homeN -Parent) 'uv-cache'
