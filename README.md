# Baixador

App de desktop para Windows que baixa vídeos e áudios de YouTube, Instagram, TikTok, X, Facebook, Vimeo e
[mais de mil sites](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md). Grátis, sem anúncios e sem cadastro.

- Cole o link, veja a prévia (título, miniatura, duração) e escolha **Vídeo (MP4)** ou **Só o áudio (MP3)**
- Qualidade até a maior que o vídeo tiver (4K incluso). Em até 1080p o MP4 sai em H.264, que abre em qualquer player
- Vários downloads em fila, com progresso, velocidade, tempo restante e botão de cancelar
- Abre o arquivo ou a pasta quando termina; nunca sobrescreve um arquivo que já existe
- Tema claro ou escuro, seguindo o Windows. Avisa quando sai uma versão nova

> Baixe só o que você pode: seus próprios vídeos, conteúdos de licença livre ou com autorização de quem publicou.
> Respeite os termos de uso de cada site.

## Instalar

1. Baixe o `Baixador-<versão>-windows-x64.zip` na página de [Releases](../../releases/latest).
2. Extraia a pasta (botão direito > **Extrair tudo**) e abra o **Baixador.exe**.
3. Na primeira vez, o Windows pode mostrar "O Windows protegeu o computador", porque o app ainda não tem assinatura
   digital: clique em **Mais informações** > **Executar assim mesmo**.

Precisa do Windows 10 ou 11 de 64 bits. O Edge WebView2 já vem no Windows 11 e nas versões atuais do Windows 10.

### Quando um site para de funcionar

Os sites mudam com frequência e quebram os downloads. A correção chega numa versão nova do Baixador, que avisa no
topo da janela quando ela sai. Baixe o zip novo e substitua a pasta.

## Desenvolvimento

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt -e .
.venv\Scripts\python -m baixador.main          # abre o app
.venv\Scripts\python -m pytest                  # testes sem internet
.venv\Scripts\python -m pytest -m rede          # downloads de verdade (trechos curtos de um vídeo aberto)
.venv\Scripts\python tests\janela_real.py .     # abre a janela real e testa o fluxo completo
powershell -ExecutionPolicy Bypass -File scripts\build.ps1   # gera dist\Baixador-<versão>-windows-x64.zip
```

`tests/ui_e2e.py` testa a tela no Chrome com uma API falsa (precisa de Playwright).

Estrutura: `baixador/core.py` (yt-dlp, ffmpeg, Deno), `baixador/api.py` (funções que a janela chama e fila de
downloads), `baixador/main.py` (janela e autoteste `Baixador.exe --self-test saida.json`), `baixador/ui/` (tela).

### Publicar uma versão

1. Atualize a versão em `baixador/__init__.py`, `pyproject.toml` e `assets/versao.txt` (e, se for o caso, o
   yt-dlp em `requirements.txt`).
2. Crie a tag: `git tag v1.0.1 && git push origin v1.0.1`.
3. O GitHub Actions monta o zip, roda o autoteste e cria um **rascunho** de release com o zip anexado.
   Confira e clique em **Publish release**.

Toda segunda-feira a **Verificação semanal** instala o yt-dlp mais novo e roda os testes e o autoteste. Ela abre
uma issue se algo quebrou, ou se saiu yt-dlp novo que passou nos testes (hora de lançar versão nova).

O autoteste baixa 10 s de um vídeo aberto do YouTube. Se o YouTube bloquear o servidor do GitHub como "robô", ele
repete com um vídeo do Wikimedia Commons e só deixa um aviso.

## Licença

MIT. Os programas que vêm junto (yt-dlp, FFmpeg, Deno...) têm licenças próprias: veja [THIRD_PARTY.md](THIRD_PARTY.md).
