import json
import threading
import time

import pytest

from baixador import api as api_mod
from baixador import core, settings


def test_opcoes_video_mp4_com_limite_de_altura():
    o = core.ydl_options("video", "720", "C:/tmp")
    assert o["format"] == "bv*[height<=720]+ba/b[height<=720]/b"
    assert o["merge_output_format"] == "mp4"
    assert o["format_sort"][:2] == ["res", "vcodec:h264"]
    assert o["noplaylist"] is True
    assert o["outtmpl"]["default"].startswith("C:/tmp")
    assert o["ffmpeg_location"] and o["js_runtimes"]["deno"]["path"].endswith("deno.exe")
    assert core.ydl_options("video", "max", "x")["format"] == "bv*+ba/b"


def test_opcoes_audio_mp3():
    o = core.ydl_options("audio", "max", "x")
    assert o["format"] == "ba/b"
    assert o["postprocessors"][0] == {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
    assert "merge_output_format" not in o


def test_opcoes_invalidas():
    with pytest.raises(ValueError):
        core.ydl_options("gif", "720", "x")
    with pytest.raises(ValueError):
        core.ydl_options("video", "4k", "x")


@pytest.mark.parametrize("msg,esperado", [
    ("ERROR: Unsupported URL: https://exemplo.com", "não é suportado"),
    ("ERROR: [youtube] abc: Private video. Sign in if you've been granted access", "privado"),
    ("ERROR: [youtube] abc: Video unavailable", "indisponível"),
    ("ERROR: Sign in to confirm you're not a bot", "limitando downloads"),
    ("ERROR: [instagram] x: Requested content is not available, rate-limit reached or login required", "limitando"),
    ("ERROR: This live event will begin in 2 hours", "ao vivo"),
    ("ERROR: [Errno 28] No space left on device", "espaço"),
    ("ERROR: [Errno 13] Permission denied: 'C:/x'", "permissão"),
    ("ERROR: Requested format is not available", "qualidade"),
    ("algo totalmente novo", "Não foi possível baixar"),
])
def test_mensagens_de_erro(msg, esperado):
    assert esperado in core.friendly_error(msg)


def test_limpar_url():
    assert core._limpar_url("  youtube.com/watch?v=x ") == "https://youtube.com/watch?v=x"
    assert core._limpar_url("https://x.com/a") == "https://x.com/a"
    with pytest.raises(core.UserError, match="Cole o link"):
        core._limpar_url("   ")
    with pytest.raises(core.UserError, match="não parece um link"):
        core._limpar_url("meu video legal")


def test_qualidades_disponiveis():
    assert core.qualidades_disponiveis([]) == ["max"]
    assert core.qualidades_disponiveis([144, 360, 720]) == ["max", "480", "360"]
    assert core.qualidades_disponiveis([360, 2160]) == ["max", "1080", "720", "480", "360"]


def test_resumo_ignora_formatos_so_de_audio():
    info = {"title": "T", "uploader": "U", "duration": 61, "extractor_key": "Youtube", "thumbnail": "http://t",
            "formats": [{"height": 720, "vcodec": "avc1"}, {"height": None, "vcodec": "none"}, {"height": 1080, "vcodec": "none"}]}
    r = core.resumo(info, "https://u")
    assert r["alturas"] == [720] and r["titulo"] == "T" and r["url"] == "https://u"


def test_nome_livre(tmp_path):
    assert core.nome_livre(tmp_path, "a.mp4").name == "a.mp4"
    (tmp_path / "a.mp4").write_text("x")
    (tmp_path / "a (2).mp4").write_text("x")
    assert core.nome_livre(tmp_path, "a.mp4").name == "a (3).mp4"


def test_versao_maior():
    assert core.versao_maior("v1.0.1", "1.0.0")
    assert core.versao_maior("2.0", "1.9.9")
    assert not core.versao_maior("v1.0.0", "1.0.0")
    assert not core.versao_maior("1.0.0-beta", "1.0.0")


def test_preferencias(tmp_path):
    arq = tmp_path / "Baixador" / "config.json"
    assert settings.carregar(arq) == settings.PADRAO
    settings.salvar({"pasta": "D:/Videos", "qualidade": "720", "lixo": 1}, arq)
    assert settings.carregar(arq) == {"pasta": "D:/Videos", "tipo": "video", "qualidade": "720"}
    arq.write_text(json.dumps({"pasta": "", "tipo": "gif", "qualidade": "8k"}), encoding="utf-8")
    assert settings.carregar(arq) == settings.PADRAO
    arq.write_text("{quebrado", encoding="utf-8")
    assert settings.carregar(arq) == settings.PADRAO


# ------------------------------------------------------------------ fila de downloads (sem internet)


@pytest.fixture
def fila(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "config_dir", lambda: tmp_path / "cfg")
    settings.salvar({"pasta": str(tmp_path / "saida")})
    eventos = []
    a = api_mod.Api(enviar=eventos.append)
    return a, eventos


def esperar(eventos, id_, estado, timeout=5):
    fim = time.time() + timeout
    while time.time() < fim:
        if any(e["id"] == id_ and e["estado"] == estado for e in eventos):
            return True
        time.sleep(0.02)
    return False


def test_fila_baixa_um_de_cada_vez(fila, monkeypatch, tmp_path):
    a, eventos = fila
    rodando = []

    def falso(job, on_event):
        rodando.append(job.id)
        assert len(rodando) - len([e for e in eventos if e["estado"] == "concluido"]) == 1  # nunca dois ao mesmo tempo
        on_event({"estado": "baixando", "porcentagem": 50.0})
        time.sleep(0.05)
        return str(tmp_path / f"{job.id}.mp4")

    monkeypatch.setattr(core, "download", falso)
    ids = [a.baixar("https://x.com/v", "video", "720", f"v{i}")["id"] for i in range(3)]
    assert all(esperar(eventos, i, "concluido") for i in ids)
    estados = [e["estado"] for e in eventos if e["id"] == ids[0]]
    assert estados == ["na_fila", "baixando", "baixando", "concluido"]
    assert settings.carregar()["qualidade"] == "720"


def test_fila_cancelar_e_erro(fila, monkeypatch):
    a, eventos = fila
    libera = threading.Event()

    def falso(job, on_event):
        libera.wait(2)
        if job.cancelar.is_set():
            raise core.DownloadCancelled()
        raise core.UserError("Vídeo indisponível.")

    monkeypatch.setattr(core, "download", falso)
    primeiro = a.baixar("https://x.com/1", "video", "720")["id"]
    segundo = a.baixar("https://x.com/2", "audio", "max")["id"]
    a.cancelar(segundo)  # ainda na fila: nem começa
    a.cancelar(primeiro)  # já baixando
    libera.set()
    assert esperar(eventos, primeiro, "cancelado") and esperar(eventos, segundo, "cancelado")
    terceiro = a.baixar("https://x.com/3", "video", "480")["id"]
    assert esperar(eventos, terceiro, "erro")
    assert [e for e in eventos if e["id"] == terceiro][-1]["mensagem"] == "Vídeo indisponível."
    assert a.baixar("https://x.com/4", "gif", "720") == {"erro": "Escolha o formato e a qualidade."}
    assert a.cancelar("nao-existe") is False


def test_informacoes_devolve_erro_amigavel(fila, monkeypatch):
    a, _ = fila
    monkeypatch.setattr(core, "probe", lambda url: (_ for _ in ()).throw(RuntimeError("Traceback xyz Unsupported URL")))
    assert a.informacoes("https://x") == {"erro": "Este link não é suportado. Confira se é o link de um vídeo."}


def test_abrir_link_so_do_projeto(fila, monkeypatch):
    a, _ = fila
    abertos = []
    monkeypatch.setattr(api_mod.os, "startfile", abertos.append, raising=False)
    assert a.abrir_link("https://evil.example.com") is False
    assert a.abrir_link(f"https://github.com/{api_mod.REPO}/releases/latest") is True
    assert abertos == [f"https://github.com/{api_mod.REPO}/releases/latest"]
