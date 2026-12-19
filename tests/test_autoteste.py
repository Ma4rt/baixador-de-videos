"""Autoteste (--self-test) sem rede: o resultado marca quando o YouTube bloqueou o computador."""
import json

from baixador import core, main


def _rodar(tmp_path, monkeypatch, erro):
    def probe(url):
        raise erro
    monkeypatch.setattr(core, "probe", probe)
    saida = tmp_path / "r.json"
    codigo = main.main(["--self-test", str(saida), "https://exemplo.test/v"])
    return codigo, json.loads(saida.read_text(encoding="utf-8"))


def test_bloqueio_do_youtube_e_marcado(tmp_path, monkeypatch):
    erro = core.UserError("O site recusou", "ERROR: Sign in to confirm you're not a bot")
    codigo, r = _rodar(tmp_path, monkeypatch, erro)
    assert codigo == 1
    assert r["ok"] is False and r["bloqueado"] is True
    assert r["url"] == "https://exemplo.test/v"


def test_outro_erro_nao_e_bloqueio(tmp_path, monkeypatch):
    codigo, r = _rodar(tmp_path, monkeypatch, core.UserError("Vídeo indisponível", "Video unavailable"))
    assert codigo == 1
    assert r["bloqueado"] is False
