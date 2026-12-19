# Programas e bibliotecas que vêm com o Baixador

O código do Baixador é MIT (veja `LICENSE`). O app empacotado leva junto os itens abaixo, cada um com a sua licença.

| Componente | Para quê | Licença | Código-fonte |
|---|---|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Busca e baixa os vídeos | Unlicense | github.com/yt-dlp/yt-dlp |
| [yt-dlp-ejs](https://github.com/yt-dlp/ejs) | Scripts para o YouTube | Unlicense, MIT e ISC | github.com/yt-dlp/ejs |
| [FFmpeg](https://ffmpeg.org) 9.0.2, build "essentials" de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) (via [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)) | Junta áudio e vídeo, converte para MP3 | **GPL v3** (inclui x264/x265) | ffmpeg.org/download.html · github.com/GyanD/codexffmpeg |
| [Deno](https://deno.com) 2.9 | Motor de JavaScript usado pelo yt-dlp no YouTube | MIT | github.com/denoland/deno |
| [pywebview](https://github.com/r0x0r/pywebview) | Janela do app (Edge WebView2) | BSD-3-Clause | github.com/r0x0r/pywebview |
| [pythonnet](https://github.com/pythonnet/pythonnet) | Ponte com o .NET do Windows (pywebview) | MIT | github.com/pythonnet/pythonnet |
| [Python](https://www.python.org) 3.12 | Linguagem | PSF License | python.org |

O FFmpeg é um programa separado (`bin/ffmpeg.exe`), chamado pelo yt-dlp; ele não é ligado ao código do Baixador.
Pela GPL, o código-fonte exato dessa versão do FFmpeg está nos links acima. Se precisar de uma cópia, abra uma
issue neste repositório.
