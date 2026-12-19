"""Núcleo do Baixador: informações do vídeo, download com progresso e cancelamento (yt-dlp + ffmpeg + Deno).

Sem dependência de interface: a API da janela (api.py) e os testes usam as mesmas funções.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import yt_dlp
from yt_dlp.utils import DownloadCancelled

# ---------------------------------------------------------------------------
# Programas que vêm junto (ffmpeg para juntar áudio e vídeo, Deno para o YouTube)
# ---------------------------------------------------------------------------


def bundle_dir() -> Path:
    """Pasta com os arquivos do app: a do PyInstaller quando empacotado, a do projeto no desenvolvimento."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def find_ffmpeg() -> str | None:
    bundled = bundle_dir() / "bin" / "ffmpeg.exe"
    if bundled.exists():
        return str(bundled)
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def find_deno() -> str | None:
    bundled = bundle_dir() / "bin" / "deno.exe"
    if bundled.exists():
        return str(bundled)
    beside_python = Path(sys.prefix) / "Scripts" / "deno.exe"
    if beside_python.exists():
        return str(beside_python)
    return shutil.which("deno")


# ---------------------------------------------------------------------------
# Opções de download
# ---------------------------------------------------------------------------

class Registro:
    """Logger do yt-dlp: guarda as mensagens em vez de escrever no console (o app empacotado não tem console)."""

    def __init__(self):
        self.mensagens: list[str] = []

    def _guardar(self, msg: str):
        self.mensagens.append(msg)
        del self.mensagens[:-200]

    debug = info = warning = error = _guardar


QUALIDADES = {"max": None, "1080": 1080, "720": 720, "480": 480, "360": 360}
TIPOS = ("video", "audio")


def ydl_options(tipo: str, qualidade: str, pasta_tmp: str) -> dict:
    """Opções do yt-dlp para um download. Vídeo em MP4 (H.264 quando existe, para abrir em qualquer player)."""
    if tipo not in TIPOS:
        raise ValueError(f"tipo inválido: {tipo}")
    if qualidade not in QUALIDADES:
        raise ValueError(f"qualidade inválida: {qualidade}")
    opts: dict = {
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": Registro(),
        "windowsfilenames": True,
        "outtmpl": {"default": os.path.join(pasta_tmp, "%(title).120B.%(ext)s")},
        "concurrent_fragment_downloads": 4,
        "retries": 5,
        "fragment_retries": 5,
    }
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
        # A linha de comando do yt-dlp também guarda o caminho aqui; sem isso, a checagem de "ffmpeg instalado"
        # de alguns recursos (como baixar só um trecho) não o encontra. É por thread (ContextVar).
        from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor

        FFmpegPostProcessor._ffmpeg_location.set(ffmpeg)
    deno = find_deno()
    if deno:
        opts["js_runtimes"] = {"deno": {"path": deno}}
    if tipo == "audio":
        opts["format"] = "ba/b"
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]
    else:
        altura = QUALIDADES[qualidade]
        opts["format"] = f"bv*[height<={altura}]+ba/b[height<={altura}]/b" if altura else "bv*+ba/b"
        # Prefere H.264 + AAC em MP4; acima de 1080p o YouTube só tem VP9/AV1, que os players atuais abrem
        opts["format_sort"] = ["res", "vcodec:h264", "ext:mp4:m4a"]
        opts["merge_output_format"] = "mp4"
    return opts


# ---------------------------------------------------------------------------
# Mensagens de erro em português
# ---------------------------------------------------------------------------


class UserError(Exception):
    """Erro para mostrar à pessoa, já em português. detalhe guarda a mensagem técnica original (para testes e log)."""

    def __init__(self, mensagem: str, detalhe: str = ""):
        super().__init__(mensagem)
        self.detalhe = detalhe


def friendly_error(message: str) -> str:
    lower = (message or "").lower()
    if "unsupported url" in lower:
        return "Este link não é suportado. Confira se é o link de um vídeo."
    if "is not a valid url" in lower or "no such file" in lower:
        return "Isso não parece um link. Copie o endereço do vídeo no navegador e cole aqui."
    if "private video" in lower:
        return "Este vídeo é privado."
    if "video unavailable" in lower or "this video is unavailable" in lower or "has been removed" in lower:
        return "Vídeo indisponível: ele pode ter sido apagado ou bloqueado no seu país."
    if "not a bot" in lower or "http error 429" in lower or "rate-limit" in lower:
        return "O site está limitando downloads da sua conexão agora. Espere alguns minutos e tente de novo."
    if "age" in lower and ("confirm" in lower or "restricted" in lower):
        return "Este vídeo tem restrição de idade e exige login, então não dá para baixar."
    if "sign in" in lower or "logged-in" in lower or "login" in lower or "cookies" in lower:
        return "Este site exige login para liberar o vídeo, então não dá para baixar."
    if "live" in lower and ("event" in lower or "stream" in lower or "premiere" in lower):
        return "Transmissões ao vivo e estreias só podem ser baixadas depois que terminarem."
    if "drm" in lower:
        return "Este vídeo é protegido contra cópia (DRM) e não pode ser baixado."
    if "getaddrinfo" in lower or "network is unreachable" in lower or "connection" in lower or "timed out" in lower:
        return "Sem conexão com o site. Confira a internet e tente de novo."
    if "404" in lower or "not found" in lower:
        return "Não encontramos um vídeo nesse link. Confira se o endereço está certo."
    if "no space left" in lower or "errno 28" in lower:
        return "Não há espaço livre suficiente no disco."
    if "permission denied" in lower or "errno 13" in lower:
        return "Sem permissão para salvar na pasta escolhida. Escolha outra pasta."
    if "requested format is not available" in lower:
        return "Essa qualidade não está disponível para este vídeo. Escolha outra."
    return "Não foi possível baixar este vídeo. Confira o link ou tente outra qualidade."


def _limpar_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        raise UserError("Cole o link do vídeo.")
    if not url.lower().startswith(("http://", "https://")):
        if "." in url and " " not in url:
            url = "https://" + url
        else:
            raise UserError("Isso não parece um link. Copie o endereço do vídeo no navegador e cole aqui.")
    return url


# ---------------------------------------------------------------------------
# Informações do vídeo (antes de baixar)
# ---------------------------------------------------------------------------


def probe(url: str) -> dict:
    """Título, miniatura, duração e qualidades disponíveis, sem baixar."""
    url = _limpar_url(url)
    opts = ydl_options("video", "max", tempfile.gettempdir())
    opts.update({"skip_download": True, "extract_flat": "in_playlist"})
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as e:
        raise UserError(friendly_error(str(e)), str(e)) from None
    if not info:
        raise UserError("Não encontramos um vídeo nesse link.")
    if info.get("_type") == "playlist":
        raise UserError("Esse link é de uma playlist ou canal. Abra um vídeo e copie o link dele.")
    return resumo(info, url)


def resumo(info: dict, url: str) -> dict:
    alturas = sorted({f.get("height") for f in info.get("formats") or [] if f.get("height") and f.get("vcodec") != "none"})
    return {
        "url": info.get("webpage_url") or url,
        "titulo": info.get("title") or "Vídeo sem título",
        "autor": info.get("uploader") or info.get("channel") or "",
        "duracao": info.get("duration"),
        "site": info.get("extractor_key") or info.get("extractor") or "",
        "miniatura": info.get("thumbnail") or "",
        "alturas": alturas,
        "ao_vivo": bool(info.get("is_live")),
    }


def qualidades_disponiveis(alturas: list[int]) -> list[str]:
    """Opções do menu de qualidade que fazem sentido para o vídeo ("max" sempre aparece)."""
    if not alturas:
        return ["max"]
    maior = max(alturas)
    return ["max"] + [q for q, h in QUALIDADES.items() if h and h < maior]


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------


def nome_livre(pasta: Path, nome: str) -> Path:
    """Não sobrescreve: "video.mp4" vira "video (2).mp4" se já existir."""
    destino = pasta / nome
    base, ext = os.path.splitext(nome)
    n = 2
    while destino.exists():
        destino = pasta / f"{base} ({n}){ext}"
        n += 1
    return destino


Evento = Callable[[dict], None]


@dataclass
class Job:
    id: str
    url: str
    tipo: str
    qualidade: str
    pasta: str
    titulo: str = ""
    cancelar: threading.Event = field(default_factory=threading.Event)
    extra: dict = field(default_factory=dict)  # opções a mais do yt-dlp (os testes baixam só um trecho)


def download(job: Job, on_event: Evento) -> str:
    """Baixa numa pasta temporária dentro do destino e só move o arquivo pronto. Devolve o caminho final.

    on_event recebe dicionários {"estado": "baixando"|"processando", ...}. Cancelamento: job.cancelar.set().
    """
    url = _limpar_url(job.url)
    destino = Path(job.pasta)
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise UserError(friendly_error(str(e)), str(e)) from None
    tmp = Path(tempfile.mkdtemp(prefix=".baixador-", dir=destino))

    def progresso(d: dict):
        if job.cancelar.is_set():
            raise DownloadCancelled()
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            baixado = d.get("downloaded_bytes") or 0
            frag = d.get("fragment_index"), d.get("fragment_count")
            pct = baixado / total * 100 if total else (frag[0] / frag[1] * 100 if all(frag) else None)
            on_event({
                "estado": "baixando",
                "porcentagem": None if pct is None else min(100.0, round(pct, 1)),
                "baixado": baixado,
                "total": total,
                "velocidade": d.get("speed"),
                "eta": d.get("eta"),
            })

    def pos(d: dict):
        if job.cancelar.is_set():
            raise DownloadCancelled()
        if d.get("status") == "started":
            on_event({"estado": "processando", "etapa": d.get("postprocessor")})

    opts = ydl_options(job.tipo, job.qualidade, str(tmp))
    opts.update(job.extra)
    opts["progress_hooks"] = [progresso]
    opts["postprocessor_hooks"] = [pos]
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
        if job.cancelar.is_set():
            raise DownloadCancelled()
        prontos = [p for p in tmp.iterdir() if p.is_file() and not p.name.endswith((".part", ".ytdl", ".temp"))]
        if not prontos:
            raise UserError("O download terminou, mas nenhum arquivo foi gerado. Tente outra qualidade.")
        arquivo = max(prontos, key=lambda p: p.stat().st_size)  # se sobrar faixa separada, fica a maior
        final = nome_livre(destino, arquivo.name)
        shutil.move(str(arquivo), final)
        return str(final)
    except DownloadCancelled:
        raise
    except yt_dlp.utils.DownloadError as e:
        if job.cancelar.is_set():
            raise DownloadCancelled() from None
        raise UserError(friendly_error(str(e)), str(e)) from None
    except OSError as e:
        raise UserError(friendly_error(str(e)), str(e)) from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def trecho(inicio: float, fim: float):
    """Baixa só um pedaço do vídeo (usado nos testes, para não baixar o vídeo inteiro)."""
    from yt_dlp.utils import download_range_func

    return download_range_func(None, [(inicio, fim)])


def versao_maior(a: str, b: str) -> bool:
    """"v1.2.0" > "1.1.9"? Ignora o "v" e qualquer sufixo não numérico."""

    def partes(v: str):
        nums = []
        for p in v.strip().lstrip("vV").split("."):
            digitos = "".join(ch for ch in p if ch.isdigit())
            nums.append(int(digitos or 0))
        return nums + [0] * (3 - len(nums))

    return partes(a) > partes(b)
