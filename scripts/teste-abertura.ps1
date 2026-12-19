# Abre a janela do executável como se o zip tivesse sido baixado da internet: copia dist\Baixador para uma pasta
# temporária, marca todos os arquivos com "veio da internet" (Mark of the Web, como o Windows faz ao extrair o zip)
# e confere se a janela "Baixador <versão>" aparece, em vez de um erro.
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\teste-abertura.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$py = if (Test-Path "$raiz\.venv\Scripts\python.exe") { "$raiz\.venv\Scripts\python.exe" } else { "python" }
$versao = & $py -c "import sys; sys.path.insert(0, r'$raiz'); import baixador; print(baixador.__version__)"
$copia = Join-Path $env:TEMP ("baixador-abertura-{0}" -f [guid]::NewGuid())
Copy-Item "$raiz\dist\Baixador" $copia -Recurse
Get-ChildItem $copia -Recurse -File | ForEach-Object {
  Set-Content -LiteralPath $_.FullName -Stream Zone.Identifier -Value "[ZoneTransfer]`r`nZoneId=3"
}
$p = Start-Process "$copia\Baixador.exe" -PassThru
try {
  $titulo = ""
  for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    $titulo = (Get-Process -Id $p.Id -ErrorAction SilentlyContinue).MainWindowTitle
    if ($titulo) { break }
  }
  if ($titulo -ne "Baixador $versao") { throw "A janela não abriu (título: '$titulo')" }
  Write-Host "Abertura ok: janela '$titulo' com os arquivos marcados como baixados da internet"
} finally {
  Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
  Start-Sleep 1
  Remove-Item $copia -Recurse -Force -ErrorAction SilentlyContinue
}
