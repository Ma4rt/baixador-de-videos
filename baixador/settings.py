"""Preferências salvas em %APPDATA%\\Baixador\\config.json (pasta de destino e últimas escolhas)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import core

PADRAO = {"pasta": str(Path.home() / "Downloads"), "tipo": "video", "qualidade": "1080"}


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "Baixador"


def carregar(arquivo: Path | None = None) -> dict:
    arquivo = arquivo or config_dir() / "config.json"
    dados = dict(PADRAO)
    try:
        salvos = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dados
    if isinstance(salvos, dict):
        if isinstance(salvos.get("pasta"), str) and salvos["pasta"]:
            dados["pasta"] = salvos["pasta"]
        if salvos.get("tipo") in core.TIPOS:
            dados["tipo"] = salvos["tipo"]
        if salvos.get("qualidade") in core.QUALIDADES:
            dados["qualidade"] = salvos["qualidade"]
    return dados


def salvar(dados: dict, arquivo: Path | None = None) -> dict:
    arquivo = arquivo or config_dir() / "config.json"
    atual = carregar(arquivo)
    for chave in PADRAO:
        if chave in dados:
            atual[chave] = dados[chave]
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(json.dumps(atual, ensure_ascii=False, indent=2), encoding="utf-8")
    return carregar(arquivo)
