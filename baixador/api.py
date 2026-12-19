"""Funções que a janela chama (window.pywebview.api.*) e eventos que ela recebe (window.baixador.onEvento).

Os downloads rodam numa fila, um de cada vez, numa thread separada: a janela nunca trava.
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import subprocess
import threading
import urllib.request
import uuid
from typing import Callable

from . import REPO, __version__, core, settings


def ler_area_de_transferencia() -> str:
    """Texto copiado no Windows (para o botão Colar), sem depender do navegador da janela."""
    CF_UNICODETEXT = 13
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        try:
            return ctypes.wstring_at(ptr) if ptr else ""
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def ultima_versao(timeout: float = 5) -> dict | None:
    """Última versão publicada no GitHub, se for mais nova que esta. None se não houver ou sem internet."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": f"Baixador/{__version__}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            dados = json.load(r)
    except Exception:
        return None
    tag = dados.get("tag_name") or ""
    if tag and core.versao_maior(tag, __version__):
        return {"versao": tag.lstrip("vV"), "link": dados.get("html_url") or f"https://github.com/{REPO}/releases/latest"}
    return None


class Api:
    def __init__(self, enviar: Callable[[dict], None] | None = None, pedir_pasta: Callable[[str], str | None] | None = None):
        self._enviar = enviar or (lambda evento: None)
        self._pedir_pasta = pedir_pasta
        self._fila: queue.Queue[core.Job] = queue.Queue()
        self._jobs: dict[str, core.Job] = {}
        threading.Thread(target=self._trabalhar, daemon=True, name="downloads").start()

    # --------------------------------------------------------------- chamadas da janela

    def iniciar(self) -> dict:
        """Dados para montar a tela: versão e preferências."""
        return {"versao": __version__, "config": settings.carregar()}

    def colar(self) -> str:
        try:
            return ler_area_de_transferencia().strip()
        except Exception:
            return ""

    def informacoes(self, url: str) -> dict:
        try:
            info = core.probe(url)
        except core.UserError as e:
            return {"erro": str(e)}
        except Exception as e:  # erro inesperado do yt-dlp: mensagem genérica, nunca o traceback
            return {"erro": core.friendly_error(str(e))}
        info["qualidades"] = core.qualidades_disponiveis(info["alturas"])
        return info

    def baixar(self, url: str, tipo: str, qualidade: str, titulo: str = "") -> dict:
        config = settings.salvar({"tipo": tipo, "qualidade": qualidade})
        if tipo not in core.TIPOS or qualidade not in core.QUALIDADES:
            return {"erro": "Escolha o formato e a qualidade."}
        job = core.Job(id=uuid.uuid4().hex[:10], url=url, tipo=tipo, qualidade=qualidade, pasta=config["pasta"], titulo=titulo)
        self._jobs[job.id] = job
        self._fila.put(job)
        self._enviar({"id": job.id, "estado": "na_fila", "titulo": titulo, "tipo": tipo})
        return {"id": job.id}

    def cancelar(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job:
            return False
        job.cancelar.set()
        return True

    def escolher_pasta(self) -> dict:
        atual = settings.carregar()["pasta"]
        if not self._pedir_pasta:
            return {"pasta": atual}
        nova = self._pedir_pasta(atual)
        if nova:
            atual = settings.salvar({"pasta": nova})["pasta"]
        return {"pasta": atual}

    def abrir_arquivo(self, caminho: str) -> bool:
        if not os.path.exists(caminho):
            return False
        os.startfile(caminho)  # noqa: S606 (abre com o programa padrão do Windows)
        return True

    def mostrar_na_pasta(self, caminho: str) -> bool:
        if os.path.exists(caminho):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(caminho)])
            return True
        pasta = os.path.dirname(caminho) or settings.carregar()["pasta"]
        if os.path.isdir(pasta):
            os.startfile(pasta)  # noqa: S606
            return True
        return False

    def abrir_pasta_destino(self) -> bool:
        pasta = settings.carregar()["pasta"]
        os.makedirs(pasta, exist_ok=True)
        os.startfile(pasta)  # noqa: S606
        return True

    def verificar_atualizacao(self) -> dict | None:
        return ultima_versao()

    def abrir_link(self, url: str) -> bool:
        # Só abre páginas do próprio projeto no GitHub
        if not url.startswith(f"https://github.com/{REPO}"):
            return False
        os.startfile(url)  # noqa: S606
        return True

    # --------------------------------------------------------------- fila

    def _trabalhar(self):
        while True:
            job = self._fila.get()
            if job.cancelar.is_set():
                self._enviar({"id": job.id, "estado": "cancelado"})
                continue
            self._enviar({"id": job.id, "estado": "baixando", "porcentagem": None})
            try:
                caminho = core.download(job, lambda ev, j=job: self._enviar({"id": j.id, **ev}))
            except core.DownloadCancelled:
                self._enviar({"id": job.id, "estado": "cancelado"})
            except core.UserError as e:
                self._enviar({"id": job.id, "estado": "erro", "mensagem": str(e)})
            except Exception as e:
                self._enviar({"id": job.id, "estado": "erro", "mensagem": core.friendly_error(str(e))})
            else:
                self._enviar({"id": job.id, "estado": "concluido", "caminho": caminho, "nome": os.path.basename(caminho)})
