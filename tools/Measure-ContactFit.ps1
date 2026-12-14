[CmdletBinding()]
param([Parameter(Mandatory=$true)][ValidatePattern('^cast[0-9]+$')][string]$Dataset,
[Parameter(Mandatory=$true)][ValidatePattern('^castfit[0-9a-z]+$')][string]$Fit)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath (Join-Path $PSScriptRoot '..')
try {
    . ./tools/Use-DataDisk.ps1
    $env:OMP_NUM_THREADS='2'
    $env:OPENBLAS_NUM_THREADS='1'
    $env:CUBLAS_WORKSPACE_CONFIG=':16:8'
    $stamp=Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $tag="reports-normal/logs/$Fit-$stamp"
    if(Get-Process -Name Skul -ErrorAction SilentlyContinue){throw 'Active client; fitting is exclusive'}
    if(!(Test-Path -LiteralPath "reports-normal/cast/$Dataset/summary.json")){throw 'Await extraction'}
    if(Test-Path -LiteralPath "reports-normal/cast/$Fit"){throw 'Name in use; never replace a training run'}
    $free=(Get-CimInstance Win32_OperatingSystem).FreeVirtualMemory
    $video=(@(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits))[0]
    if($free -lt 4400000 -or [int]$video -lt 4300){throw 'Insufficient local headroom for this ablation'}
    $python=(Resolve-Path '.venv/Scripts/python.exe').Path
    $proc=Start-Process -FilePath $python -ArgumentList @('-B','-u','calibration/normal/fit_contact.py',$Dataset,$Fit) -PassThru -WindowStyle Hidden -WorkingDirectory $PWD.Path -RedirectStandardOutput "$tag-out.txt" -RedirectStandardError "$tag-err.txt"
    $samples=[System.Collections.Generic.List[object]]::new()
    while(!$proc.HasExited){
        $proc.Refresh()
        $owner=$proc
        $child=Get-CimInstance Win32_Process -Filter "ParentProcessId = $($proc.Id) AND Name='python.exe'" | Select-Object -First 1
        if($child){
            $candidate=Get-Process -Id $child.ProcessId -ErrorAction SilentlyContinue
            if($candidate){$owner=$candidate}
        }
        if($proc.HasExited){break}
        $gpu=(nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.free --format=csv,noheader,nounits | Select-Object -First 1).Split(',')
        $samples.Add([pscustomobject]@{time=(Get-Date -Format o);pid=$owner.Id;cpu_seconds=[math]::Round($owner.TotalProcessorTime.TotalSeconds,3);private_mb=[math]::Round($owner.PrivateMemorySize64/1MB);working_mb=[math]::Round($owner.WorkingSet64/1MB);gpu_percent=[int]$gpu[0];device_used_mb=[int]$gpu[1];device_free_mb=[int]$gpu[2]})
        [void]$proc.WaitForExit(1300)
    }
    $proc.WaitForExit()
    $samples|Export-Csv -NoTypeInformation -LiteralPath "$tag-resource.csv"
    Get-Content -LiteralPath "$tag-out.txt" -Tail 3
    if($proc.ExitCode){ Get-Content -LiteralPath "$tag-err.txt" -Tail 22;throw 'Training did not complete; retain checkpoints and trace' }
    if(!(Test-Path -LiteralPath "reports-normal/cast/$Fit/results.json")){throw 'Incomplete fit'}
    .venv/Scripts/python.exe -Bu calibration/normal/compare_forecast.py $Dataset $Fit $Dataset 2>&1|Tee-Object -LiteralPath "$tag-compare.txt"
    if($LASTEXITCODE){throw 'Comparison failed'}
}finally{Pop-Location}

