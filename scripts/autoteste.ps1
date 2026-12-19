# Roda o autoteste: baixa 10 s de vídeo e de áudio de um vídeo do YouTube (testa ffmpeg, Deno e o pacote).
# Se o YouTube bloquear o computador como "robô" (comum em servidores do GitHub Actions), repete com um
# vídeo do Wikimedia Commons, que ainda testa ffmpeg e o pacote.
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\autoteste.ps1 [-Fonte]
#       -Fonte roda pelo código (python run.py) em vez de dist\Baixador\Baixador.exe
param([switch]$Fonte)
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz
$py = if (Test-Path ".venv\Scripts\python.exe") { (Resolve-Path ".venv\Scripts\python.exe").Path } else { "python" }
$reserva = "https://commons.wikimedia.org/wiki/File:Big_Buck_Bunny_4K.webm"

function Invoke-Autoteste([string]$url) {
  $saida = Join-Path $env:TEMP ("baixador-autoteste-{0}.json" -f [guid]::NewGuid())
  $argumentos = @("--self-test", "`"$saida`"")
  if ($url) { $argumentos += "`"$url`"" }
  if ($Fonte) {
    $p = Start-Process -FilePath $py -ArgumentList (@("run.py") + $argumentos) -WorkingDirectory $raiz -PassThru -NoNewWindow
  } else {
    $p = Start-Process -FilePath (Join-Path $raiz "dist\Baixador\Baixador.exe") -ArgumentList $argumentos -WorkingDirectory $raiz -PassThru
  }
  # Um download travado não pode segurar o build para sempre
  if (-not $p.WaitForExit(600000)) { Stop-Process -Id $p.Id -Force; throw "O autoteste passou de 10 minutos" }
  if (-not (Test-Path $saida)) { throw "O autoteste não gerou resultado (código $($p.ExitCode))" }
  Get-Content $saida -Raw -Encoding utf8 | ConvertFrom-Json
}

$r = Invoke-Autoteste ""
if (-not $r.ok -and $r.bloqueado) {
  Write-Host "::warning::O YouTube bloqueou este computador ($($r.erro)). Testando com um vídeo do Wikimedia Commons."
  $r = Invoke-Autoteste $reserva
}
if (-not $r.ok) { throw "Autoteste falhou: $($r.erro) $($r.detalhe)" }
Write-Host "Autoteste ok ($($r.url)): vídeo $($r.video.bytes) bytes, áudio $($r.audio.bytes) bytes"
