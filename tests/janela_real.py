"""Abre a janela de verdade (pywebview + WebView2) e conduz o fluxo por dentro: buscar, baixar um trecho, concluir.

Rodar:  .venv\\Scripts\\python.exe tests\\janela_real.py <pasta-saida>
Captura só a janela do app (PrintWindow), nunca a tela inteira.
"""
import ctypes
import json
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import webview  # noqa: E402

from baixador import __version__, core, main, settings  # noqa: E402
from baixador.api import Api  # noqa: E402

SAIDA = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
BBB = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"
resultado = {"checks": []}


def check(nome, ok, info=""):
    resultado["checks"].append({"nome": nome, "ok": bool(ok), "info": str(info)[:300]})


class ApiTeste(Api):
    """Igual à do app, mas baixa só 6 segundos."""

    def baixar(self, url, tipo, qualidade, titulo=""):
        r = super().baixar(url, tipo, qualidade, titulo)
        if "id" in r:
            self._jobs[r["id"]].extra = {"download_ranges": core.trecho(0, 6), "force_keyframes_at_cuts": True}
        return r


def capturar(titulo: str, arquivo: Path):
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    hwnd = user32.FindWindowW(None, titulo)
    if not hwnd:
        return False
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mem, bmp)
    user32.PrintWindow(hwnd, mem, 2)  # PW_RENDERFULLCONTENT: inclui o conteúdo do WebView2

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    bih = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bih), 0)
    gdi32.DeleteObject(bmp); gdi32.DeleteDC(mem); user32.ReleaseDC(hwnd, hdc)
    # BMP simples (sem depender do Pillow)
    cabecalho = b"BM" + (54 + len(buf.raw)).to_bytes(4, "little") + b"\0\0\0\0" + (54).to_bytes(4, "little")
    info = (40).to_bytes(4, "little") + w.to_bytes(4, "little", signed=True) + (-h).to_bytes(4, "little", signed=True)
    info += (1).to_bytes(2, "little") + (32).to_bytes(2, "little") + b"\0" * 24
    arquivo.write_bytes(cabecalho + info + buf.raw)
    return True


def roteiro(janela):
    titulo = f"Baixador {__version__}"
    js = janela.evaluate_js
    try:
        fim = time.time() + 20
        while time.time() < fim and not js("document.getElementById('versao').textContent"):
            time.sleep(0.3)
        check("Janela carrega e a ponte com o Python responde (versão e pasta)",
              js("document.getElementById('versao').textContent") == f"versão {__version__}"
              and js("document.getElementById('pasta').textContent") == settings.carregar()["pasta"])
        time.sleep(0.5)
        capturar(titulo, SAIDA / "janela_inicio.bmp")

        js(f"document.getElementById('url').value = {json.dumps(BBB)}; document.getElementById('buscar').click()")
        fim = time.time() + 60
        while time.time() < fim and js("document.getElementById('previa').hidden"):
            time.sleep(0.5)
        check("Buscar mostra a prévia do vídeo real", "Big Buck Bunny" in (js("document.getElementById('previa-titulo').textContent") or ""))
        opcoes = js("[...document.querySelectorAll('#qualidade option')].map(o => o.textContent)")
        check("Qualidades reais (até 2160p)", opcoes and opcoes[0] == "Melhor disponível (2160p)", opcoes)
        time.sleep(1.5)  # miniatura carregar
        capturar(titulo, SAIDA / "janela_previa.bmp")

        js("document.getElementById('qualidade').value = '720'; document.getElementById('baixar').click()")
        fim = time.time() + 120
        estados = set()
        while time.time() < fim:
            estado = js("(document.querySelector('.item') || {dataset: {}}).dataset.estado")
            if estado:
                estados.add(estado)
            if estado in ("concluido", "erro", "cancelado"):
                break
            time.sleep(0.25)
        texto = js("document.querySelector('.item .item-estado').textContent")
        check("Download pela janela termina", estado == "concluido", texto)
        check("A janela recebeu os eventos do Python", {"processando", "concluido"} <= estados or {"baixando", "concluido"} <= estados, estados)
        check("Botões Abrir e Mostrar na pasta", js("[...document.querySelectorAll('.item-acoes button')].map(b => b.textContent).join('|')") == "Abrir|Mostrar na pasta")
        capturar(titulo, SAIDA / "janela_pronto.bmp")
        arquivos = [p.name for p in Path(settings.carregar()["pasta"]).iterdir()]
        check("Arquivo MP4 salvo na pasta escolhida", any(a.endswith(".mp4") for a in arquivos), arquivos)
    except Exception as e:  # pragma: no cover
        check("roteiro sem exceção", False, repr(e))
    finally:
        (SAIDA / "janela_real.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
        janela.destroy()


if __name__ == "__main__":
    pasta = tempfile.mkdtemp(prefix="baixador-janela-")
    cfg = Path(tempfile.mkdtemp(prefix="baixador-cfg-"))
    settings.config_dir = lambda: cfg  # não mexe nas preferências reais
    settings.salvar({"pasta": pasta})
    ponte = main.Ponte()
    api = ApiTeste(enviar=ponte.enviar, pedir_pasta=None)
    html = core.bundle_dir() / "baixador" / "ui" / "index.html"
    ponte.janela = webview.create_window(f"Baixador {__version__}", url=html.as_uri(), js_api=api, width=820, height=760)
    webview.start(roteiro, ponte.janela, private_mode=True)
    ok = all(c["ok"] for c in resultado["checks"])
    for c in resultado["checks"]:
        print(("ok  " if c["ok"] else "FAIL ") + c["nome"] + ("" if c["ok"] else f" ({c['info']})"))
    print(f"{sum(c['ok'] for c in resultado['checks'])}/{len(resultado['checks'])} passaram")
    sys.exit(0 if ok else 1)
