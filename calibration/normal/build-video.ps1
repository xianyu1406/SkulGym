# Build only the measurement component. Do not install anything into the client here.
param([string]$Game = 'D:\SteamLibrary\steamapps\common\Skul')
$ErrorActionPreference='Stop'
$managed=Join-Path $Game 'Skul_Data\Managed'
$core=Join-Path $Game 'BepInEx\core'
$unity=Join-Path $Game '2020.3.34'
$out=Join-Path $PSScriptRoot 'camera\bin'
New-Item -ItemType Directory -Path $out -Force|Out-Null
$refs = @('mscorlib','System','System.Core','UnityEngine','UnityEngine.CoreModule','UnityEngine.Physics2DModule','UnityEngine.JSONSerializeModule','UnityEngine.AudioModule','UnityEngine.InputLegacyModule','UnityEngine.AnimationModule','UnityEngine.UIModule') | ForEach-Object {
 $a=Join-Path $unity "$_.dll"
 if(!(Test-Path -LiteralPath $a)){$a=Join-Path $managed "$_.dll"}
 "/reference:$a"
}
$refs+=@('Assembly-CSharp','UserInput','InControl','Plugins.Data','Plugins.Common','Plugins.Singletons','Plugins.ObjectPool','Platforms','Platforms.Common','Platforms.Steam','Platforms.Dlc','UnityEngine.UI','Unity.TextMeshPro','Unity.Addressables','Unity.ResourceManager')|ForEach-Object{"/reference:$managed\$_.dll"}
$refs+="/reference:$core\BepInEx.dll","/reference:$core\0Harmony.dll"
$v4=Join-Path $PSScriptRoot '..\v4live\bridge'
$v55=Join-Path $PSScriptRoot '..\v55surface'
$source=Get-Content -LiteralPath (Join-Path $v4 'Bridge.cs') -Raw -Encoding UTF8
$edits=[ordered]@{
 'channel=new Channel(port);'='channel=new Channel(port); StartCoroutine(CameraStream.Observe());'
 'mask=command.mask;'='mask=command.mask; CameraStream.Mark(episodeFrame+1);'
 'controlled=true;'='controlled=true; CameraStream.StartEpisode();'
 'Reply();quitting=true;'='CameraStream.Finish(); Reply();quitting=true;'
 'void OnApplicationQuit(){'='void OnApplicationQuit(){CameraStream.Finish();'
}
foreach($key in $edits.Keys){
 if(([regex]::Matches($source,[regex]::Escape($key))).Count -ne 1){throw "No unique callback $key"}
 $source=$source.Replace($key,$edits[$key])
}
$gen=Join-Path $out 'MovieRead.cs'
Set-Content -Encoding utf8NoBOM -LiteralPath $gen -Value $source
$sources=@((Get-ChildItem -LiteralPath $v4 -Filter '*.cs' | Where-Object { $_.Name -notin @('Sensors.cs','Bridge.cs') }).FullName)
$sources+=$gen
$sensorText=Get-Content -LiteralPath (Join-Path $v55 'bin\LocalReadout.cs') -Raw -Encoding UTF8
$clockEdits=[ordered]@{
 'public int playerId,moveId;'='public int mechanismSeen; public int[] mechanismIds; public string[] mechanismLabels,mechanismRoles; public float[] mechanismBoxes; public bool mechanismReadFailed; public int playerId,moveId;'
 's.localSurface=Surface.Scan'='VisibleMechanisms.Read(s); s.localSurface=Surface.Scan'
 'public int[] enemyIds;'='public int[] enemyIds; public int[] enemyClockState; public int motionClockState;'
 's.motionTime=a.normalizedTime;'='s.motionTime=MotionClock.Read(a.normalizedTime,out s.motionClockState);'
 's.enemyMotionClips=new string[n];'='s.enemyMotionClips=new string[n];s.enemyClockState=new int[n];'
 'r[k+10]=m==null?0:m.normalizedTime;'='r[k+10]=m==null?0:MotionClock.Read(m.normalizedTime,out s.enemyClockState[i]);'
}
foreach($key in $clockEdits.Keys){
 if(([regex]::Matches($sensorText,[regex]::Escape($key))).Count -ne 1){throw "No unique clock read $key"}
 $sensorText=$sensorText.Replace($key,$clockEdits[$key])
}
$readout=Join-Path $out 'ClockReadout.cs'
Set-Content -Encoding utf8NoBOM -LiteralPath $readout -Value $sensorText
$sources+=$readout,(Join-Path $v55 'Surface.cs'),(Join-Path $PSScriptRoot 'CameraStream.cs'),(Join-Path $PSScriptRoot 'MotionClock.cs'),(Join-Path $PSScriptRoot 'VisibleMechanisms.cs')
$compiler="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $compiler /nologo /target:library /noconfig /nostdlib+ /codepage:65001 /optimize+ "/out:$out\SkulGym.dll" @refs @sources
if($LASTEXITCODE -ne 0){throw 'Recorder compilation failed'}
& $compiler /nologo /target:exe /codepage:65001 /optimize+ "/out:$out\ClockChecks.exe" "$PSScriptRoot\MotionClock.cs" "$PSScriptRoot\ClockChecks.cs"
if($LASTEXITCODE -ne 0){throw 'Clock check compilation failed'}
& "$out\ClockChecks.exe"
if($LASTEXITCODE -ne 0){throw 'Clock checks failed'}
Get-FileHash "$out\SkulGym.dll" |Format-List
