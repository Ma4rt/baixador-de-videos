# Testa o executável como se o zip tivesse sido baixado da internet: copia dist\Baixador para uma pasta
# temporária, marca todos os arquivos com "veio da internet" (Mark of the Web, como o Windows faz ao extrair o zip)
# e carrega o .NET e as DLLs do WebView2 como a janela faz (Baixador.exe --self-test-dotnet), sem abrir janela.
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\teste-abertura.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$copia = Join-Path $env:TEMP ("baixador-abertura-{0}" -f [guid]::NewGuid())
Copy-Item "$raiz\dist\Baixador" $copia -Recurse
try {
  Get-ChildItem $copia -Recurse -File | ForEach-Object {
    Set-Content -LiteralPath $_.FullName -Stream Zone.Identifier -Value "[ZoneTransfer]`r`nZoneId=3"
  }
  $saida = Join-Path $copia "resultado.json"
  # Sem o shell (Start-Process): com o exe marcado, o shell pararia num aviso de segurança esperando um clique.
  $info = New-Object System.Diagnostics.ProcessStartInfo "$copia\Baixador.exe", "--self-test-dotnet `"$saida`""
  $info.UseShellExecute = $false
  $p = [System.Diagnostics.Process]::Start($info)
  if (-not $p.WaitForExit(120000)) { Stop-Process -Id $p.Id -Force; throw "O teste do .NET passou de 2 minutos" }
  if (-not (Test-Path $saida)) { throw "O teste do .NET não gerou resultado" }
  $r = Get-Content $saida -Raw -Encoding utf8 | ConvertFrom-Json
  if (-not $r.ok) { throw "O .NET não carregou com os arquivos marcados como baixados da internet: $($r.erro)" }
  Write-Host "Abertura ok: .NET e WebView2 carregam com os arquivos marcados como baixados da internet"
} finally {
  Remove-Item $copia -Recurse -Force -ErrorAction SilentlyContinue
}
