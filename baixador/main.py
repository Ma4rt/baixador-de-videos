"""Abre a janela do Baixador (pywebview, com o Edge WebView2 que já vem no Windows).

Modo de teste do app empacotado, sem janela:  Baixador.exe --self-test resultado.json
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import APP_NAME, __version__, core
from .api import Api

# Vídeo aberto (Creative Commons, Blender Foundation) usado no autoteste: só os 10 primeiros segundos
VIDEO_TESTE = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"


def autoteste(saida: str, url: str = VIDEO_TESTE) -> int:
    resultado: dict = {"versao": __version__, "url": url, "ffmpeg": core.find_ffmpeg(), "deno": core.find_deno()}
    try:
        resultado["info"] = core.probe(url)
        pasta = tempfile.mkdtemp(prefix="baixador-teste-")
        eventos: list[str] = []
        for tipo in ("video", "audio"):
            job = core.Job(id=tipo, url=url, tipo=tipo, qualidade="480", pasta=pasta,
                           extra={"download_ranges": core.trecho(0, 10), "force_keyframes_at_cuts": True})
            caminho = core.download(job, lambda ev: eventos.append(ev["estado"]))
            resultado[tipo] = {"arquivo": caminho, "bytes": Path(caminho).stat().st_size}
        resultado["eventos"] = sorted(set(eventos))
        resultado["ok"] = True
    except Exception as e:  # o arquivo de resultado mostra o que falhou
        resultado["ok"] = False
        resultado["erro"] = f"{type(e).__name__}: {e}"
        resultado["detalhe"] = getattr(e, "detalhe", "")
        texto = f"{e} {resultado['detalhe']}".lower()
        # O YouTube às vezes bloqueia IPs de servidores (como os do GitHub Actions); isso não é defeito do app.
        resultado["bloqueado"] = any(s in texto for s in ("not a bot", "http error 429", "rate-limit"))
    Path(saida).write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if resultado["ok"] else 1


def autoteste_dotnet(saida: str) -> int:
    """Carrega o .NET (pythonnet) e as DLLs do WebView2 como a janela faz, mas sem abrir janela.

    Pega o erro "Failed to resolve Python.Runtime.Loader.Initialize", que acontece quando o .NET recusa
    as DLLs marcadas como baixadas da internet.
    """
    resultado: dict = {"versao": __version__}
    try:
        from webview.platforms import winforms  # noqa: F401  (importar já carrega pythonnet e o WebView2)
        resultado["ok"] = True
    except Exception as e:
        resultado["ok"] = False
        resultado["erro"] = f"{type(e).__name__}: {e}"
    Path(saida).write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if resultado["ok"] else 1


class Ponte:
    """Envia eventos para a janela, no máximo ~6 por segundo por download (mudanças de estado vão na hora)."""

    def __init__(self):
        self.janela = None
        self._ultimo: dict[str, tuple[float, str]] = {}
        self._trava = threading.Lock()

    def enviar(self, evento: dict):
        if self.janela is None:
            return
        agora = time.monotonic()
        with self._trava:
            antes = self._ultimo.get(evento["id"])
            mesmo_estado = antes and antes[1] == evento["estado"]
            if mesmo_estado and evento["estado"] == "baixando" and agora - antes[0] < 0.16:
                return
            self._ultimo[evento["id"]] = (agora, evento["estado"])
        try:
            self.janela.evaluate_js(f"window.baixador && window.baixador.onEvento({json.dumps(evento, ensure_ascii=False)})")
        except Exception:
            pass  # janela fechando

    def pedir_pasta(self, atual: str) -> str | None:
        import webview

        escolha = self.janela.create_file_dialog(webview.FileDialog.FOLDER, directory=atual)
        return escolha[0] if escolha else None


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) >= 2 and argv[0] == "--self-test":
        return autoteste(argv[1], *argv[2:3])
    if len(argv) >= 2 and argv[0] == "--self-test-dotnet":
        return autoteste_dotnet(argv[1])

    import webview

    ponte = Ponte()
    api = Api(enviar=ponte.enviar, pedir_pasta=ponte.pedir_pasta)
    html = core.bundle_dir() / "baixador" / "ui" / "index.html"
    ponte.janela = webview.create_window(
        f"{APP_NAME} {__version__}",
        url=html.as_uri(),
        js_api=api,
        width=820,
        height=760,
        min_size=(560, 560),
        background_color="#f7f8fa",
        text_select=True,
    )
    webview.start(private_mode=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
