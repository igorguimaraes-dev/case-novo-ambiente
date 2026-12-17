"use strict";
const $ = (id) => document.getElementById(id);
const money = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const pageSize = 10;
let lot = null;
let selected = null;
let filter = "all";
let page = 0;
let route = 0;
let refreshSequence = 0;

async function request(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Não foi possível concluir a operação.");
  return data;
}

function node(tag, text = "", classes = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  if (classes) element.className = classes;
  return element;
}

function notify(message, success = false) {
  $("notice").textContent = message;
  $("notice").hidden = !message;
  $("notice").classList.toggle("success", success);
}

const displayDate = (value) => value ? value.split("-").reverse().join("/") : "";
const displayMoney = (value) => value == null ? "—" : money.format(value / 100);
const endpoint = () => "/api/lotes/" + lot.sha256;
const dateQuery = () => $("date").value ? "?data=" + encodeURIComponent($("date").value) : "";
const normalized = (value) => value.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");

async function history() {
  const version = ++route;
  lot = null;
  $("landing").hidden = false;
  $("workspace").hidden = true;
  $("crumb").hidden = true;
  notify("");
  const records = await request("/api/lotes");
  if (version !== route) return;
  $("records").replaceChildren(...records.map((record) => {
    const button = node("button", "", "record");
    button.append(node("strong", record.supplier + " · Tabela " + record.table),
      node("span", record.filename, "muted"));
    button.onclick = () => openLot(record.id).catch(showError);
    return button;
  }));
}

async function openLot(id) {
  const version = ++route;
  const data = await request("/api/lotes/" + id);
  if (version !== route) return;
  lot = data;
  filter = "all";
  page = 0;
  $("search").value = "";
  $("date").value = lot.start;
  selected = null;
  $("landing").hidden = true;
  $("workspace").hidden = false;
  $("crumb").hidden = false;
  $("crumb").textContent = "/ Tabela nº " + lot.table;
  $("supplier").textContent = lot.supplier;
  $("metadata").textContent = lot.filename + " · " + lot.pages.length + " páginas · Vigência " + displayDate(lot.start);
  notify(lot.issues.length ? "Lote incompleto. " + lot.issues.join(" · ") : "");
  render();
}

async function refresh() {
  const current = route;
  const sequence = ++refreshSequence;
  const updated = await request(endpoint() + dateQuery());
  if (current !== route || sequence !== refreshSequence) return false;
  lot = updated;
  render();
  return true;
}

function render() {
  const search = normalized($("search").value.trim());
  const filtered = lot.items.filter((row) =>
    (filter === "all" || (filter === "pending" && row.pending) || (filter === "empty" && row.price == null))
    && normalized(row.code + " " + row.product + " " + row.variation).includes(search));
  const counts = { all: lot.items.length, pending: lot.items.filter((i) => i.pending).length,
    empty: lot.items.filter((i) => i.price == null).length };
  for (const button of document.querySelectorAll("[data-filter]")) {
    button.setAttribute("aria-pressed", String(button.dataset.filter === filter));
    button.querySelector("span").textContent = counts[button.dataset.filter];
  }
  $("export").href = endpoint() + "/excel" + dateQuery();
  $("export").textContent = lot.issues.length || counts.pending ? "Exportar prévia Excel" : "Exportar Excel";
  page = Math.min(page, Math.max(0, Math.ceil(filtered.length / pageSize) - 1));
  const start = page * pageSize;
  const body = $("rows");
  body.replaceChildren();
  for (const row of filtered.slice(start, start + pageSize)) {
    const tr = node("tr");
    tr.tabIndex = 0;
    tr.setAttribute("aria-label", "Revisar " + row.product + " " + row.variation);
    tr.classList.toggle("selected", row.id === selected);
    tr.append(node("td", row.code), node("td", row.product), node("td", row.variation),
      node("td", displayMoney(row.price), "money"));
    const state = node("td", "", "state");
    const checked = row.review.decision === "Conferido";
    state.append(node("span", "", "dot" + (row.pending ? " pending" : checked ? " checked" : "")),
      document.createTextNode(row.pending ? "Revisar" : checked ? "Conferido" : row.commercial));
    tr.append(state);
    const activate = (keyboard = false) => {
      selected = row.id;
      render();
      if (keyboard) $("inspector").querySelector("button").focus();
    };
    tr.onclick = () => activate();
    tr.onkeydown = (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        activate(true);
      }
    };
    body.append(tr);
  }
  if (!filtered.length) {
    const empty = node("td", "Nenhuma variação encontrada.", "muted");
    empty.colSpan = 5;
    const tr = node("tr");
    tr.append(empty);
    body.append(tr);
  }
  $("range").textContent = filtered.length ? (start + 1) + "–" + Math.min(filtered.length, start + pageSize) + " de " + filtered.length : "0 variações";
  $("previous").disabled = page === 0;
  $("next").disabled = start + pageSize >= filtered.length;
  renderInspector(lot.items.find((item) => item.id === selected));
}

function evidence(row, page, text) {
  const block = node("div");
  const line = node("div", "", "source-line");
  const link = node("a", "Abrir PDF ↗");
  link.href = endpoint() + "/pdf#page=" + page;
  link.target = "_blank";
  link.rel = "noopener";
  line.append(node("strong", "Página " + page + " de " + lot.pages.length), link);
  const details = node("details");
  const image = node("img", "", "pdf-preview");
  image.alt = "Imagem da página " + page + " do PDF importado";
  details.append(node("summary", "Visualizar página"), image);
  details.ontoggle = () => {
    if (details.open && !image.hasAttribute("src")) image.src = endpoint() + "/pagina/" + page;
  };
  block.append(line, node("p", text, "source-text"), details);
  return block;
}

function renderInspector(row) {
  const panel = $("inspector");
  panel.hidden = !row;
  $("split").classList.toggle("with-inspector", Boolean(row));
  if (!row) {
    panel.replaceChildren();
    return;
  }
  // Preserve text in progress when the user searches or paginates the table.
  if (panel.dataset.item === String(row.id) && panel.querySelector("form")?.contains(document.activeElement)) return;
  panel.dataset.item = row.id;
  const title = node("div", "", "dialog-title");
  const close = node("button", "×");
  close.type = "button";
  close.setAttribute("aria-label", "Fechar revisão");
  close.onclick = () => { selected = null; render(); $("search").focus(); };
  title.append(node("h2", "Revisão do item"), close);
  panel.replaceChildren(title, node("p", row.product, "item-heading"),
    node("p", row.code + " / " + row.variation, "muted"),
    node("p", row.commercial + " · " + displayMoney(row.price) + " · " + displayDate($("date").value)));
  if (row.alert) panel.append(node("p", row.alert + ". Verifique a fonte ou confirme com o fornecedor.", "alert"));
  panel.append(evidence(row, row.page, row.source));
  if (row.rule_source) panel.append(evidence(row, row.rule_page, row.rule_source));

  const form = node("form");
  const responsible = node("label", "Responsável");
  const name = node("input");
  name.required = true;
  name.maxLength = 80;
  name.value = row.review.author || localStorage.getItem("reviewer") || "";
  responsible.append(name);
  const noteLabel = node("label", "Observação");
  const note = node("textarea");
  note.required = true;
  note.maxLength = 1000;
  note.value = row.review.note || "";
  note.placeholder = "Registre o motivo da decisão";
  noteLabel.append(note);
  const actions = node("div", "", "actions");
  const confirm = node("button", "Marcar conferido", "primary");
  confirm.value = "Conferido";
  const pending = node("button", "Registrar pendência");
  pending.value = "Pendente";
  actions.append(confirm, pending);
  form.append(responsible, noteLabel, actions);
  form.onsubmit = async (event) => {
    event.preventDefault();
    confirm.disabled = pending.disabled = true;
    try {
      await request(endpoint() + "/revisao/" + row.id, { method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision: event.submitter?.value || "Conferido", note: note.value, author: name.value }) });
      localStorage.setItem("reviewer", name.value);
      if (await refresh()) notify("Decisão de conferência registrada.", true);
    } catch (error) {
      showError(error);
    } finally {
      confirm.disabled = pending.disabled = false;
    }
  };
  if (row.review.decision) {
    panel.append(node("p", row.review.decision + " · " + row.review.author, "muted"));
  }
  panel.append(form);
}

function showError(error) { notify(error.message); }

async function importPdf(data, control, dialog = false) {
  control.disabled = true;
  const label = control.textContent;
  control.textContent = "Processando PDF…";
  $("upload-error").hidden = true;
  try {
    const result = await request("/api/lotes", { method: "POST", body: data });
    if (dialog) { $("upload").close(); $("upload-form").reset(); }
    await openLot(result.id);
  } catch (error) {
    if (dialog && $("upload").open) {
      $("upload-error").textContent = error.message;
      $("upload-error").hidden = false;
    } else showError(error);
  } finally {
    control.textContent = label;
    control.disabled = false;
  }
}

$("open-upload").onclick = $("landing-upload").onclick = () => {
  $("upload-error").hidden = true;
  $("upload").showModal();
};
$("close-upload").onclick = () => $("upload").close();
$("upload-form").onsubmit = (event) => {
  event.preventDefault();
  importPdf(new FormData(event.currentTarget), $("upload-submit"), true);
};
$("example").onclick = () => {
  const data = new FormData();
  data.set("example", "1");
  importPdf(data, $("example"));
};
$("history").onclick = () => history().catch(showError);
$("search").oninput = () => { page = 0; render(); };
$("date").onchange = () => {
  if (!$("date").value) $("date").value = lot.start;
  refresh().catch(showError);
};
$("previous").onclick = () => { page -= 1; render(); };
$("next").onclick = () => { page += 1; render(); };
document.querySelectorAll("[data-filter]").forEach((button) => {
  button.onclick = () => { filter = button.dataset.filter; page = 0; render(); };
});
history().catch(showError);
