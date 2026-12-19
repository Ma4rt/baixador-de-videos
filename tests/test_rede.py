"""Downloads de verdade (precisa de internet): trechos curtos de um vídeo aberto da Blender Foundation (CC BY).

Rodar com: pytest -m rede
"""
import re
import subprocess
import threading

import pytest

from baixador import core

pytestmark = pytest.mark.rede
BBB = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"


def streams(caminho):
    """Faixas e duração do arquivo, lidas pelo próprio ffmpeg."""
    saida = subprocess.run([core.find_ffmpeg(), "-hide_banner", "-i", caminho], capture_output=True, text=True, errors="replace").stderr
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", saida)
    segundos = int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]) if dur else 0
    return {"video": "Video:" in saida, "audio": "Audio:" in saida, "segundos": segundos, "texto": saida}


def test_informacoes_do_video():
    info = core.probe(BBB)
    assert "Big Buck Bunny" in info["titulo"]
    assert info["autor"] == "Blender" and info["duracao"] == 635 and info["site"] == "Youtube"
    assert 1080 in info["alturas"] and info["miniatura"].startswith("https://")
    assert core.qualidades_disponiveis(info["alturas"])[:2] == ["max", "1080"]


@pytest.mark.parametrize("tipo,qualidade,ext", [("video", "360", ".mp4"), ("video", "1080", ".mp4"), ("audio", "max", ".mp3")])
def test_baixa_trecho(tmp_path, tipo, qualidade, ext):
    eventos = []
    job = core.Job(id="t", url=BBB, tipo=tipo, qualidade=qualidade, pasta=str(tmp_path),
                   extra={"download_ranges": core.trecho(0, 8), "force_keyframes_at_cuts": True})
    caminho = core.download(job, eventos.append)
    assert caminho.endswith(ext) and "Big Buck Bunny" in caminho
    s = streams(caminho)
    assert s["audio"] and s["video"] == (tipo == "video"), s["texto"][-400:]
    assert 7 <= s["segundos"] <= 9.5, s["segundos"]
    if tipo == "video":
        altura = int(re.search(r", \d+x(\d+)", s["texto"])[1])
        assert altura <= int(qualidade)
    # Nada de pasta temporária esquecida
    assert [p.name for p in tmp_path.iterdir()] == [caminho.split("\\")[-1]]


def test_nao_sobrescreve(tmp_path):
    extra = {"download_ranges": core.trecho(0, 3), "force_keyframes_at_cuts": True}
    a = core.download(core.Job("1", BBB, "audio", "max", str(tmp_path), extra=extra), lambda e: None)
    b = core.download(core.Job("2", BBB, "audio", "max", str(tmp_path), extra=extra), lambda e: None)
    assert a != b and b.endswith(" (2).mp3")


def test_cancelar_no_meio(tmp_path):
    job = core.Job("c", BBB, "video", "360", str(tmp_path))  # vídeo inteiro: dá tempo de cancelar
    progresso = []

    def ao_evento(ev):
        progresso.append(ev)
        if ev["estado"] == "baixando" and (ev.get("porcentagem") or 0) > 0:
            job.cancelar.set()

    with pytest.raises(core.DownloadCancelled):
        core.download(job, ao_evento)
    assert any(isinstance(e.get("porcentagem"), float) for e in progresso)
    assert list(tmp_path.iterdir()) == []  # temporários apagados


def test_link_invalido_e_video_inexistente():
    with pytest.raises(core.UserError, match="não é suportado"):
        core.probe("https://example.com/")
    with pytest.raises(core.UserError, match="indisponível|não encontramos"):
        core.probe("https://www.youtube.com/watch?v=xxxxxxxxxx0")


def test_duas_threads_ao_mesmo_tempo(tmp_path):
    """O caminho do ffmpeg é por thread (ContextVar): precisa funcionar fora da thread principal."""
    erros = []

    def rodar():
        try:
            core.download(core.Job("th", BBB, "audio", "max", str(tmp_path),
                                   extra={"download_ranges": core.trecho(0, 3), "force_keyframes_at_cuts": True}), lambda e: None)
        except Exception as e:  # pragma: no cover
            erros.append(e)

    t = threading.Thread(target=rodar)
    t.start()
    t.join(120)
    assert not erros and len(list(tmp_path.iterdir())) == 1
