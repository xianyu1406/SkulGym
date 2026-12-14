$ErrorActionPreference="Stop"
Push-Location -LiteralPath $PSScriptRoot
try {
    & .\Build-Course.ps1
    cargo build --release --locked --manifest-path .\passage-native\Cargo.toml
    if ($LASTEXITCODE) {throw 'Passage reference build failed'}
} finally {Pop-Location}
