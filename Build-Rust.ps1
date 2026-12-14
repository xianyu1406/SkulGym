$ErrorActionPreference = 'Stop'
$base = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\work'))
$localCargo = Join-Path $base 'cargo\bin\cargo.exe'
if (Test-Path -LiteralPath $localCargo) {
    $env:RUSTUP_HOME = Join-Path $base 'rustup'
    $env:CARGO_HOME = Join-Path $base 'cargo'
    $env:Path = "$(Join-Path $env:CARGO_HOME 'bin');$env:Path"
}
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    throw 'Install a Windows Rust toolchain with rustup first.'
}
cargo build --locked --release --manifest-path (Join-Path $PSScriptRoot 'native\Cargo.toml')
if ($LASTEXITCODE -ne 0) { throw 'Rust build failed.' }
