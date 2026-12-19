"use strict";
// Tela do Baixador. Fala com o Python por window.pywebview.api (promessas) e recebe o progresso
// em window.baixador.onEvento(evento), chamado pelo Python.

const $ = (id) => document.getElementById(id);
const api = () => window.pywebview.api;

const ROTULO_QUALIDADE = { max: "Melhor disponível", 1080: "Full HD (1080p)", 720: "HD (720p)", 480: "480p", 360: "360p (arquivo menor)" };
const ICONE = {
  video: '<svg viewBox="0 0 24 24"><rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3"/></svg>',
  audio: '<svg viewBox="0 0 24 24"><path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/></svg>',
  ok: '<svg viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
  erro: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5m0 3.2v.1"/></svg>',
};

let info = null; // vídeo mostrado na prévia
const itens = new Map(); // id -> { el, tipo, url, qualidade, titulo, caminho }
const pendentes = new Map(); // eventos que chegaram antes de o item existir na tela

// ------------------------------------------------------------------ formatação

function duracao(seg) {
  if (!seg && seg !== 0) return "";
  seg = Math.round(seg);
  const h = Math.floor(seg / 3600), m = Math.floor((seg % 3600) / 60), s = seg % 60;
  const dois = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${dois(m)}:${dois(s)}` : `${m}:${dois(s)}`;
}

function tamanho(bytes) {
  if (!bytes) return "";
  const un = ["B", "KB", "MB", "GB"];
  let i = 0;
  while (bytes >= 1024 && i < un.length - 1) { bytes /= 1024; i++; }
  return `${bytes.toLocaleString("pt-BR", { maximumFractionDigits: i >= 2 ? 1 : 0 })} ${un[i]}`;
}

function falta(eta) {
  if (!eta && eta !== 0) return "";
  if (eta < 60) return `faltam ${Math.max(1, Math.round(eta))} s`;
  const m = Math.floor(eta / 60), s = Math.round(eta % 60);
  return m >= 60 ? `faltam ${Math.floor(m / 60)} h ${m % 60} min` : `faltam ${m} min${s ? ` ${s} s` : ""}`;
}

function rotuloQualidade(q, alturas) {
  if (q === "max" && alturas && alturas.length) return `${ROTULO_QUALIDADE.max} (${Math.max(...alturas)}p)`;
  return ROTULO_QUALIDADE[q] || q;
}

// ------------------------------------------------------------------ busca do vídeo

function mostrarErro(msg) {
  $("erro").textContent = msg || "";
  $("erro").hidden = !msg;
}

async function buscar() {
  const url = $("url").value.trim();
  mostrarErro("");
  $("previa").hidden = true;
  info = null;
  if (!url) { mostrarErro("Cole o link do vídeo."); $("url").focus(); return; }
  $("carregando").hidden = false;
  $("buscar").disabled = true;
  try {
    const r = await api().informacoes(url);
    if ($("url").value.trim() !== url) return; // a pessoa já trocou o link
    if (r.erro) { mostrarErro(r.erro); return; }
    info = r;
    mostrarPrevia(r);
  } catch (e) {
    mostrarErro("Não foi possível buscar esse link. Tente de novo.");
  } finally {
    $("carregando").hidden = true;
    $("buscar").disabled = false;
  }
}

function mostrarPrevia(r) {
  $("miniatura").src = r.miniatura || "";
  $("miniatura").hidden = !r.miniatura;
  $("previa-titulo").textContent = r.titulo;
  $("previa-meta").textContent = [r.autor, duracao(r.duracao), r.site].filter(Boolean).join(" · ");
  const sel = $("qualidade");
  sel.innerHTML = "";
  for (const q of r.qualidades) {
    const op = document.createElement("option");
    op.value = q;
    op.textContent = rotuloQualidade(q, r.alturas);
    sel.append(op);
  }
  const preferida = window.__config && window.__config.qualidade;
  sel.value = r.qualidades.includes(preferida) ? preferida : r.qualidades.includes("1080") ? "1080" : "max";
  $("previa").hidden = false;
  atualizarTipo();
  $("baixar").focus();
}

function tipoEscolhido() {
  return document.querySelector('input[name="tipo"]:checked').value;
}

function atualizarTipo() {
  $("campo-qualidade").hidden = tipoEscolhido() === "audio" || !info || !info.alturas.length;
}

// ------------------------------------------------------------------ downloads

async function baixar() {
  if (!info) return;
  const tipo = tipoEscolhido();
  const qualidade = tipo === "audio" ? "max" : $("qualidade").value;
  $("baixar").disabled = true;
  try {
    const r = await api().baixar(info.url, tipo, qualidade, info.titulo);
    if (r.erro) { mostrarErro(r.erro); return; }
    criarItem(r.id, { tipo, url: info.url, qualidade, titulo: info.titulo });
    window.__config = { ...(window.__config || {}), tipo, qualidade };
    // pronto para o próximo link
    $("url").value = "";
    $("previa").hidden = true;
    info = null;
    $("url").focus();
  } finally {
    $("baixar").disabled = false;
  }
}

function criarItem(id, dados) {
  if (itens.has(id)) return itens.get(id);
  const el = $("modelo-item").content.firstElementChild.cloneNode(true);
  el.dataset.id = id;
  el.querySelector(".item-titulo").textContent = dados.titulo || dados.url;
  el.querySelector(".item-titulo").title = dados.titulo || dados.url;
  const item = { el, ...dados };
  itens.set(id, item);
  $("lista").prepend(el);
  $("secao-lista").hidden = false;
  aplicar(item, { estado: "na_fila" });
  if (pendentes.has(id)) {
    aplicar(item, pendentes.get(id));
    pendentes.delete(id);
  }
  return item;
}

function botao(texto, aoClicar, classe = "botao secundario pequeno") {
  const b = document.createElement("button");
  b.type = "button";
  b.className = classe;
  b.textContent = texto;
  b.addEventListener("click", aoClicar);
  return b;
}

function aplicar(item, ev) {
  const { el } = item;
  const estadoEl = el.querySelector(".item-estado");
  const barra = el.querySelector(".barra");
  const preenchido = barra.querySelector("span");
  const acoes = el.querySelector(".item-acoes");
  const icone = el.querySelector(".item-icone");
  const mudou = el.dataset.estado !== ev.estado;
  el.dataset.estado = ev.estado;
  if (mudou) acoes.innerHTML = "";
  icone.innerHTML = ev.estado === "concluido" ? ICONE.ok : ev.estado === "erro" ? ICONE.erro : ICONE[item.tipo] || ICONE.video;

  const cancelar = () => botao("Cancelar", () => api().cancelar(el.dataset.id));
  switch (ev.estado) {
    case "na_fila":
      estadoEl.textContent = "Na fila";
      barra.classList.add("indeterminada");
      if (mudou) acoes.append(cancelar());
      break;
    case "baixando": {
      if (typeof ev.porcentagem === "number") {
        barra.classList.remove("indeterminada");
        preenchido.style.width = `${ev.porcentagem}%`;
        barra.setAttribute("aria-valuenow", String(Math.round(ev.porcentagem)));
        const partes = [`Baixando ${Math.floor(ev.porcentagem)}%`];
        if (ev.total) partes.push(`${tamanho(ev.baixado)} de ${tamanho(ev.total)}`);
        if (ev.velocidade) partes.push(`${tamanho(ev.velocidade)}/s`);
        if (ev.eta) partes.push(falta(ev.eta));
        estadoEl.textContent = partes.join(" · ");
      } else {
        barra.classList.add("indeterminada");
        estadoEl.textContent = "Baixando...";
      }
      if (mudou) acoes.append(cancelar());
      break;
    }
    case "processando":
      barra.classList.add("indeterminada");
      estadoEl.textContent = item.tipo === "audio" ? "Convertendo para MP3..." : "Juntando vídeo e áudio...";
      if (mudou) acoes.append(cancelar());
      break;
    case "concluido":
      item.caminho = ev.caminho;
      estadoEl.textContent = `Pronto: ${ev.nome}`;
      estadoEl.title = ev.caminho;
      if (mudou) {
        acoes.append(botao("Abrir", () => api().abrir_arquivo(item.caminho), "botao pequeno"));
        acoes.append(botao("Mostrar na pasta", () => api().mostrar_na_pasta(item.caminho)));
      }
      break;
    case "erro":
    case "cancelado":
      estadoEl.textContent = ev.estado === "erro" ? ev.mensagem : "Cancelado";
      if (mudou) acoes.append(botao("Tentar de novo", () => tentarDeNovo(item)));
      break;
  }
}

async function tentarDeNovo(item) {
  const r = await api().baixar(item.url, item.tipo, item.qualidade, item.titulo);
  if (r.erro) { mostrarErro(r.erro); return; }
  item.el.remove();
  itens.delete(item.el.dataset.id);
  criarItem(r.id, { tipo: item.tipo, url: item.url, qualidade: item.qualidade, titulo: item.titulo });
}

window.baixador = {
  onEvento(ev) {
    const item = itens.get(ev.id);
    if (item) aplicar(item, ev);
    else pendentes.set(ev.id, ev);
  },
};

// ------------------------------------------------------------------ início

async function iniciar() {
  const r = await api().iniciar();
  window.__config = r.config;
  $("versao").textContent = `versão ${r.versao}`;
  $("pasta").textContent = r.config.pasta;
  const radio = document.querySelector(`input[name="tipo"][value="${r.config.tipo}"]`);
  if (radio) radio.checked = true;
  $("url").focus();
  const nova = await api().verificar_atualizacao();
  if (nova) {
    $("atualizacao-versao").textContent = nova.versao;
    $("atualizacao-link").onclick = () => api().abrir_link(nova.link);
    $("atualizacao").hidden = false;
  }
}

$("form-link").addEventListener("submit", (e) => { e.preventDefault(); buscar(); });
$("colar").addEventListener("click", async () => {
  const texto = await api().colar();
  if (!texto) { mostrarErro("Nada copiado. Copie o link do vídeo e clique em Colar de novo."); return; }
  $("url").value = texto;
  buscar();
});
// Colar com Ctrl+V já busca
$("url").addEventListener("paste", () => setTimeout(() => $("url").value.trim() && buscar(), 0));
$("baixar").addEventListener("click", baixar);
document.querySelectorAll('input[name="tipo"]').forEach((r) => r.addEventListener("change", atualizarTipo));
$("trocar-pasta").addEventListener("click", async () => { $("pasta").textContent = (await api().escolher_pasta()).pasta; });
$("abrir-pasta").addEventListener("click", () => api().abrir_pasta_destino());

if (window.pywebview && window.pywebview.api) iniciar();
else window.addEventListener("pywebviewready", iniciar, { once: true });
