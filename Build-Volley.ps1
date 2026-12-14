$ErrorActionPreference='Stop'
$base=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\work'))
if (Test-Path -LiteralPath (Join-Path $base 'cargo\bin\cargo.exe')) {
    $env:CARGO_HOME=Join-Path $base 'cargo'
    $env:RUSTUP_HOME=Join-Path $base 'rustup'
    $env:Path="$env:CARGO_HOME\bin;$env:Path"
}
& .\Build-Mob.ps1
cargo build --manifest-path (Join-Path $PSScriptRoot 'volley-native\Cargo.toml') --locked --release
if ($LASTEXITCODE) { throw 'Volley reference build failed' }

