# Gera dist\Baixador\ (pasta do app) e dist\Baixador-<versão>-windows-x64.zip, e roda o autoteste do executável.
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\build.ps1 [-SemAutoteste]
param([switch]$SemAutoteste)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz
$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }

$versao = & $py -c "import baixador; print(baixador.__version__)"
Write-Host "Baixador $versao"
& $py -m PyInstaller baixador.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }

if (-not $SemAutoteste) {
  & (Join-Path $PSScriptRoot "autoteste.ps1")
  & (Join-Path $PSScriptRoot "teste-abertura.ps1")
}

$zip = "dist\Baixador-$versao-windows-x64.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "dist\Baixador" -DestinationPath $zip -CompressionLevel Optimal
$mb = [math]::Round((Get-Item $zip).Length / 1MB, 1)
Write-Host "Pronto: $zip ($mb MB)"
