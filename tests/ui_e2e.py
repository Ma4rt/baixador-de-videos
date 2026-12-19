"""Testa a tela (ui/index.html) no Chrome com uma API falsa no lugar do Python.

Rodar com um Python que tenha Playwright:  python tests/ui_e2e.py [pasta-para-capturas]
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

UI = (Path(__file__).resolve().parent.parent / "baixador" / "ui" / "index.html").as_uri()
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
res = []


def check(nome, ok, info=""):
    res.append(bool(ok))
    print(("ok  " if ok else "FAIL ") + nome + ("" if ok else f" ({str(info)[:300]})"))


FAKE = r"""
(() => {
  const chamadas = [];
  let n = 0;
  const pronto = (v) => new Promise((r) => setTimeout(() => r(v), 30));
  const INFO = { url: "https://www.youtube.com/watch?v=aqz", titulo: "Big Buck Bunny 60fps 4K", autor: "Blender",
    duracao: 635, site: "Youtube", miniatura: "", alturas: [360, 720, 1080, 2160], qualidades: ["max", "1080", "720", "480", "360"] };
  window.__chamadas = chamadas;
  window.__copiado = "https://www.youtube.com/watch?v=aqz";
  window.pywebview = { api: {
    iniciar: () => (chamadas.push(["iniciar"]), pronto({ versao: "1.0.0", config: { pasta: "C:\\Users\\Ana\\Downloads", tipo: "video", qualidade: "720" } })),
    verificar_atualizacao: () => pronto(window.__nova || null),
    colar: () => pronto(window.__copiado),
    informacoes: (url) => (chamadas.push(["informacoes", url]),
      pronto(url.includes("erro") ? { erro: "Vídeo indisponível: ele pode ter sido apagado." } : INFO)),
    baixar: (url, tipo, qualidade, titulo) => (chamadas.push(["baixar", url, tipo, qualidade, titulo]), pronto({ id: "j" + (++n) })),
    cancelar: (id) => (chamadas.push(["cancelar", id]), pronto(true)),
    escolher_pasta: () => pronto({ pasta: "D:\\Videos" }),
    abrir_arquivo: (c) => (chamadas.push(["abrir", c]), pronto(true)),
    mostrar_na_pasta: (c) => (chamadas.push(["mostrar", c]), pronto(true)),
    abrir_pasta_destino: () => pronto(true),
    abrir_link: (l) => (chamadas.push(["link", l]), pronto(true)),
  } };
})();
"""


def evento(page, ev):
    page.evaluate("ev => window.baixador.onEvento(ev)", ev)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for tema in ("light", "dark"):
        ctx = b.new_context(viewport={"width": 820, "height": 760}, color_scheme=tema)
        ctx.add_init_script(FAKE)
        if tema == "dark":
            ctx.add_init_script("window.__nova = { versao: '1.1.0', link: 'https://github.com/Ma4rt/baixador-de-videos/releases/latest' }")
        page = ctx.new_page()
        erros_js = []
        page.on("pageerror", lambda e: erros_js.append(str(e)))
        page.goto(UI)
        page.wait_for_selector("#versao:has-text('1.0.0')")
        if tema == "dark":
            page.wait_for_selector("#atualizacao:not([hidden])", timeout=5000)
            check("Escuro: aviso de nova versão", page.is_visible("#atualizacao") and "1.1.0" in page.inner_text("#atualizacao"))
            page.click("#atualizacao-link")
            check("Escuro: botão da atualização abre o link do projeto", page.evaluate("__chamadas.some(c => c[0] === 'link')"))
            page.click("#colar")
            page.wait_for_selector("#previa:not([hidden])")
            page.screenshot(path=str(SHOTS / "ui_escuro.png"))
            check("Escuro: sem erros de JavaScript", not erros_js, erros_js)
            ctx.close()
            continue

        check("Início: pasta e foco no link", "C:\\Users\\Ana\\Downloads" in page.inner_text("#pasta")
              and page.evaluate("document.activeElement.id") == "url" and not page.is_visible("#atualizacao"))
        page.click("#buscar")
        check("Buscar vazio pede o link", "Cole o link" in page.inner_text("#erro"))

        page.fill("#url", "https://site/erro"); page.click("#buscar")
        page.wait_for_selector("#erro:not([hidden])")
        check("Erro da busca aparece", "indisponível" in page.inner_text("#erro") and not page.is_visible("#previa"))

        page.click("#colar")
        page.wait_for_selector("#previa:not([hidden])")
        check("Colar preenche e busca", page.input_value("#url") == "https://www.youtube.com/watch?v=aqz" and not page.is_visible("#erro"))
        check("Prévia: título e dados", "Big Buck Bunny" in page.inner_text("#previa-titulo")
              and page.inner_text("#previa-meta") == "Blender · 10:35 · Youtube")
        opcoes = page.eval_on_selector_all("#qualidade option", "os => os.map(o => o.textContent)")
        check("Qualidades com a maior real", opcoes[0] == "Melhor disponível (2160p)" and len(opcoes) == 5, opcoes)
        check("Qualidade salva (720p) vem escolhida", page.input_value("#qualidade") == "720")
        page.click("label.escolha:has(input[value=audio])")
        check("Áudio esconde a qualidade", not page.is_visible("#campo-qualidade"))
        page.click("label.escolha:has(input[value=video])")
        page.select_option("#qualidade", "1080")
        page.click("#baixar")
        page.wait_for_selector(".item")
        chamada = page.evaluate("__chamadas.find(c => c[0] === 'baixar')")
        check("Baixar envia link, tipo e qualidade", chamada == ["baixar", "https://www.youtube.com/watch?v=aqz", "video", "1080", "Big Buck Bunny 60fps 4K"], chamada)
        check("Depois de baixar, o campo fica pronto para outro link", page.input_value("#url") == "" and not page.is_visible("#previa"))
        item = ".item[data-id='j1']"
        check("Item na fila", page.inner_text(f"{item} .item-estado") == "Na fila" and page.is_visible(f"{item} >> text=Cancelar"))

        evento(page, {"id": "j1", "estado": "baixando", "porcentagem": 42.5, "baixado": 44040192, "total": 104857600, "velocidade": 2411724, "eta": 25})
        txt = page.inner_text(f"{item} .item-estado")
        check("Progresso com tamanho, velocidade e tempo", txt == "Baixando 42% · 42 MB de 100 MB · 2,3 MB/s · faltam 25 s", txt)
        largura = page.eval_on_selector(f"{item} .barra span", "e => e.style.width")
        check("Barra de progresso", largura == "42.5%", largura)
        page.click(f"{item} >> text=Cancelar")
        check("Cancelar chama a API", page.evaluate("__chamadas.some(c => c[0] === 'cancelar' && c[1] === 'j1')"))
        evento(page, {"id": "j1", "estado": "processando", "etapa": "Merger"})
        check("Juntando vídeo e áudio", page.inner_text(f"{item} .item-estado") == "Juntando vídeo e áudio...")
        evento(page, {"id": "j1", "estado": "concluido", "caminho": "C:\\Users\\Ana\\Downloads\\Big Buck Bunny.mp4", "nome": "Big Buck Bunny.mp4"})
        check("Concluído com Abrir e Mostrar na pasta", page.inner_text(f"{item} .item-estado") == "Pronto: Big Buck Bunny.mp4"
              and page.is_visible(f"{item} >> text=Abrir") and page.is_visible(f"{item} >> text=Mostrar na pasta")
              and not page.is_visible(f"{item} .barra"))
        page.click(f"{item} >> text=Mostrar na pasta")
        check("Mostrar na pasta usa o caminho", page.evaluate("__chamadas.some(c => c[0] === 'mostrar' && c[1].endsWith('Bunny.mp4'))"))

        # Evento antes de o item existir na tela (corrida entre Python e a tela)
        page.evaluate("window.baixador.onEvento({ id: 'j2', estado: 'baixando', porcentagem: 10 })")
        page.click("#colar"); page.wait_for_selector("#previa:not([hidden])")
        page.click("label.escolha:has(input[value=audio])"); page.click("#baixar")
        page.wait_for_selector(".item[data-id='j2']")
        check("Evento que chegou antes é aplicado", page.inner_text(".item[data-id='j2'] .item-estado").startswith("Baixando 10%"))
        check("Áudio vai com qualidade max", page.evaluate("__chamadas.filter(c => c[0] === 'baixar')[1][2] === 'audio' && __chamadas.filter(c => c[0] === 'baixar')[1][3] === 'max'"))
        evento(page, {"id": "j2", "estado": "erro", "mensagem": "Sem conexão com o site. Confira a internet e tente de novo."})
        check("Erro no item com Tentar de novo", "Sem conexão" in page.inner_text(".item[data-id='j2']") and page.is_visible(".item[data-id='j2'] >> text=Tentar de novo"))
        page.click(".item[data-id='j2'] >> text=Tentar de novo")
        page.wait_for_selector(".item[data-id='j3']")
        check("Tentar de novo cria outro download", page.locator(".item[data-id='j2']").count() == 0 and page.inner_text(".item[data-id='j3'] .item-estado") == "Na fila")
        check("Mais recente no topo", page.eval_on_selector(".lista", "l => l.firstElementChild.dataset.id") == "j3")
        page.click("#trocar-pasta")
        page.wait_for_selector("#pasta:text-is('D:\\\\Videos')")
        check("Trocar pasta", True)
        evento(page, {"id": "j3", "estado": "baixando", "porcentagem": None})
        check("Progresso sem porcentagem fica indeterminado", page.inner_text(".item[data-id='j3'] .item-estado") == "Baixando..."
              and page.eval_on_selector(".item[data-id='j3'] .barra", "b => b.classList.contains('indeterminada')"))
        page.screenshot(path=str(SHOTS / "ui_claro.png"))
        page.set_viewport_size({"width": 560, "height": 700})
        page.screenshot(path=str(SHOTS / "ui_estreito.png"))
        check("Sem erros de JavaScript", not erros_js, erros_js)
        ctx.close()
    b.close()

print(f"{sum(res)}/{len(res)} passaram")
sys.exit(0 if all(res) else 1)
