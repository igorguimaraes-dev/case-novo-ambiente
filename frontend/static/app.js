"use strict";
const $ = (id) => document.getElementById(id);
const reais = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const compactReais = new Intl.NumberFormat("pt-BR", {
  style: "currency", currency: "BRL", notation: "compact", maximumFractionDigits: 1,
});
const pageSize = 10;
let lot = null;
let selected = null;
let filter = "all";
let page = 0;
let refreshSequence = 0;
let records = [];
let auditLots = [];
let uploadFile = null;
let importing = false;
let selectedForDeletion = null;
let dashboardProduct = null;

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
const displayReais = (value) => value == null ? "—" : reais.format(value / 100);

function formatPriceField(field) {
  const value = field.value.trim().replace(/^R\$\s*/, "");
  if (!/^(?:[0-9]{1,12}|[0-9]{1,3}(?:\.[0-9]{3}){1,3})(?:,[0-9]{1,2})?$/.test(value)) return;
  field.value = reais.format(Number(value.replaceAll(".", "").replace(",", ".")));
}
const endpoint = () => "/api/lotes/" + lot.sha256;
const dateQuery = () => $("date").value ? "?data=" + encodeURIComponent($("date").value) : "";
const normalized = (value) => value.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");
const searchTerms = (value) => normalized(value).trim().split(/\s+/).filter(Boolean);
const matches = (terms, value) => {
  const haystack = normalized(value);
  return terms.every((term) => haystack.includes(term));
};
const importDate = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });
const auditDate = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "medium" });
const URL_FILTERS = { pending: "pendentes", empty: "sem-preco", exceptions: "excecoes", audit: "alteracoes", dashboard: "dashboard" };
const AUDIT_GROUPS = ".audit-batch, .audit-group";

const LOT_STATUS = {
  incomplete: { label: "Incompleto", tone: "warning", action: "Ver falhas de leitura", query: "" },
  pending: { label: "Com pendências", tone: "danger", action: "Continuar revisão →", query: "?retomar=1" },
  missing: { label: "Preços a preencher", tone: "warning", action: "Preencher preços →", query: "?filtro=sem-preco" },
  complete: { label: "Concluído", tone: "success", action: "Concluído", query: "" },
};

function renderHistory() {
  const search = searchTerms($("history-search").value);
  const state = $("history-filter").value;
  const visible = records.filter((entry) =>
    matches(search, entry.supplier + " tabela " + entry.table + " " + entry.filename)
    && (state === "all" || entry.status === state));
  $("history-count").textContent = visible.length === 1 ? "1 lote" : visible.length + " lotes";
  const rows = visible.map((entry) => {
    const row = node("tr");
    const supplier = node("td");
    supplier.append(node("strong", entry.supplier), node("small", entry.filename, "history-file"),
      node("small", "Tabela " + entry.table + " · " + displayDate(entry.start), "history-mobile-meta"));
    const { label, tone } = LOT_STATUS[entry.status];
    const status = node("td");
    status.append(node("span", label, "status-badge " + tone));
    const open = node("a", "Abrir →", "button open-record");
    open.href = entry.review_url;
    open.setAttribute("aria-label", "Abrir tabela " + entry.table + " de " + entry.supplier);
    const action = node("td");
    const remove = node("button", "Excluir", "delete-record");
    remove.type = "button";
    remove.setAttribute("aria-label", "Excluir tabela " + entry.table + " de " + entry.supplier);
    remove.onclick = () => openDelete(entry);
    const buttons = node("div", "", "record-actions");
    buttons.append(open, remove);
    action.append(buttons);
    row.append(supplier, node("td", "Nº " + entry.table), node("td", displayDate(entry.start)),
      node("td", importDate.format(new Date(entry.created))), status, action);
    return row;
  });
  if (!rows.length) {
    const row = node("tr");
    const message = records.length ? "Nenhum lote corresponde à busca." : "Nenhuma importação ainda. Importe um PDF para começar.";
    const cell = node("td", message, "empty-history");
    cell.colSpan = 6;
    row.append(cell);
    rows.push(row);
  }
  $("records").replaceChildren(...rows);
}

function openDelete(entry) {
  selectedForDeletion = entry;
  $("delete-lot-name").textContent = entry.supplier + " · Tabela " + entry.table;
  $("delete-error").hidden = true;
  $("delete-lot").showModal();
}

function initDelete(onDeleted) {
  const dialog = $("delete-lot");
  const confirm = $("confirm-delete");
  const cancel = $("cancel-delete");
  const errorMessage = $("delete-error");
  cancel.onclick = () => dialog.close();
  dialog.oncancel = (event) => { if (confirm.disabled) event.preventDefault(); };
  dialog.onclose = () => { selectedForDeletion = null; };
  confirm.onclick = async () => {
    if (!selectedForDeletion) return;
    const id = selectedForDeletion.id;
    confirm.disabled = cancel.disabled = true;
    confirm.textContent = "Excluindo…";
    errorMessage.hidden = true;
    try {
      await request("/api/lotes/" + encodeURIComponent(id), { method: "DELETE" });
      dialog.close();
      onDeleted(id);
    } catch (error) {
      errorMessage.textContent = error.message;
      errorMessage.hidden = false;
    } finally {
      confirm.disabled = cancel.disabled = false;
      confirm.textContent = "Excluir lote";
    }
  };
}

function renderReviewQueue(latest) {
  const queue = $("review-queue");
  const items = latest?.review_queue ?? [];
  const complete = latest?.status === "complete";
  queue.hidden = !items.length && !complete;
  const list = $("review-queue-items");
  const seeAll = $("review-queue-all");
  list.hidden = seeAll.hidden = !items.length;
  $("review-queue-complete").hidden = !complete;
  if (complete) $("review-queue-export").href = "/api/lotes/" + encodeURIComponent(latest.id) + "/excel";
  if (items.length) seeAll.href = latest.review_url + "?filtro=" + URL_FILTERS.exceptions;
  list.replaceChildren(...items.map((item) => {
    const row = node("li");
    const title = node("div");
    title.append(node("strong", item.product), node("p", item.code + " · " + item.variation, "muted"));
    const reason = node("span", item.reason, "status-badge " + (item.pending ? "danger" : "warning"));
    const link = node("a", item.pending ? "Conferir item →" : "Abrir variação →", "button open-record");
    const query = new URLSearchParams({ filtro: URL_FILTERS[item.pending ? "pending" : "empty"], item: item.id });
    link.href = latest.review_url + "?" + query;
    link.setAttribute("aria-label", link.textContent + " " + item.product + " " + item.variation);
    row.append(title, reason, link);
    return row;
  }));
}

async function loadImports() {
  records = await request("/api/lotes");
  const latest = records[0];
  if ($("latest-lot")) {
    renderReviewQueue(latest);
    $("latest-lot").hidden = !latest;
    if (latest) {
      const status = LOT_STATUS[latest.status];
      $("latest-lot").dataset.status = latest.status;
      $("latest-title").textContent = latest.supplier + " · Tabela " + latest.table;
      $("latest-meta").textContent = "Vigência " + displayDate(latest.start) + " · " + status.label;
      $("latest-total").textContent = latest.total;
      $("latest-pending").textContent = latest.pending;
      $("latest-missing").textContent = latest.missing_prices;
      const action = $("resume-lot");
      action.textContent = status.action;
      action.href = latest.review_url + status.query;
      action.title = latest.status === "complete" ? "Abrir lote concluído" : status.label;
    }
  }
  if ($("records")) renderHistory();
}

function saveReviewUrl(push = false) {
  const query = new URLSearchParams();
  if (filter !== "all") query.set("filtro", URL_FILTERS[filter]);
  if ($("date").value !== lot.start) query.set("data", $("date").value);
  if (selected !== null) query.set("item", selected);
  const path = location.pathname + (query.size ? "?" + query.toString() : "");
  if (path !== location.pathname + location.search) {
    if (push) window.history.pushState(null, "", path);
    else window.history.replaceState(null, "", path);
  }
}

async function loadReview() {
  const sequence = ++refreshSequence;
  const id = document.body.dataset.lotId;
  const query = new URLSearchParams(location.search);
  $("date").value = query.get("data") || "";
  const data = await request("/api/lotes/" + id + dateQuery());
  if (sequence !== refreshSequence) return;
  lot = data;
  const firstPending = query.has("retomar") && lot.items.find((row) => row.pending);
  filter = firstPending ? "pending"
    : Object.keys(URL_FILTERS).find((key) => URL_FILTERS[key] === query.get("filtro")) || "all";
  page = 0;
  $("search").value = "";
  $("date").value ||= lot.start;
  const linkedItem = lot.items.find((row) => String(row.id) === query.get("item"));
  selected = firstPending ? firstPending.id : linkedItem?.id ?? null;
  $("workspace").setAttribute("aria-busy", "false");
  $("review-toolbar").hidden = $("split").hidden = $("review-actions").hidden = false;
  $("supplier").textContent = lot.supplier;
  $("metadata").textContent = lot.filename + " · " + lot.pages.length + " páginas · Vigência " + displayDate(lot.start);
  if (lot.issues.length) notify("Lote incompleto. " + lot.issues.join(" · "));
  else if (query.has("importado")) {
    notify("PDF processado. " + lot.items.length + " variações em " + lot.pages.length + " páginas.", true);
  } else notify("");
  saveReviewUrl();
  render(true);
}

async function refresh(forceInspector = false) {
  const sequence = ++refreshSequence;
  const updated = await request(endpoint() + dateQuery());
  if (sequence !== refreshSequence) return false;
  lot = updated;
  render(false, forceInspector);
  return true;
}

function render(revealSelection = false, forceInspector = false) {
  const quality = lot.quality;
  $("quality-pages").textContent = quality.pages_read + " de " + quality.pages_total;
  $("quality-variants").textContent = quality.variants;
  $("quality-ocr").textContent = quality.ocr_variants;
  $("quality-resolved").textContent = quality.resolved;
  $("quality").hidden = false;
  const search = searchTerms($("search").value);
  const showAudit = filter === "audit";
  const showDashboard = filter === "dashboard";
  const auditAlreadyOpen = !$("audit-view").hidden;
  const counts = { all: lot.items.length, pending: lot.items.filter((i) => i.pending).length,
    empty: lot.items.filter((i) => i.price == null).length,
    exceptions: lot.items.filter((i) => i.pending || i.price == null).length, audit: lot.changes.length };
  for (const button of document.querySelectorAll("[data-filter]")) {
    if (button.dataset.filter === "exceptions") button.hidden = filter !== "exceptions";
    button.setAttribute("aria-pressed", String(button.dataset.filter === filter));
    const count = button.querySelector("span");
    if (count) count.textContent = counts[button.dataset.filter];
  }
  $("export").href = endpoint() + "/excel" + dateQuery();
  $("export").textContent = lot.issues.length || counts.pending ? "Exportar prévia Excel" : "Exportar Excel";
  $("audit-view").hidden = !showAudit;
  $("dashboard-view").hidden = !showDashboard;
  $("split").hidden = showAudit || showDashboard;
  $("search").hidden = showDashboard;
  const dashboardQuery = new URLSearchParams(dateQuery());
  dashboardQuery.set("filtro", "dashboard");
  $("dashboard-nav").href = lot.review_url + "?" + dashboardQuery;
  if (showDashboard) {
    $("dashboard-nav").setAttribute("aria-current", "page");
    $("history").removeAttribute("aria-current");
  } else {
    $("dashboard-nav").removeAttribute("aria-current");
    $("history").setAttribute("aria-current", "true");
  }
  if (showDashboard) {
    renderDashboard(counts);
    return;
  }
  const searchLabel = showAudit ? "Buscar item ou responsável" : "Buscar código ou produto";
  $("search").placeholder = searchLabel;
  $("search").setAttribute("aria-label", searchLabel);
  if (showAudit) {
    renderAudit([lot], search, auditAlreadyOpen);
    return;
  }
  const filtered = lot.items.filter((row) =>
    (filter === "all" || (filter === "pending" && row.pending) || (filter === "empty" && row.price == null)
      || (filter === "exceptions" && (row.pending || row.price == null)))
    && matches(search, row.code + " " + row.product + " " + row.variation));
  if (revealSelection) {
    const index = filtered.findIndex((row) => row.id === selected);
    if (index >= 0) page = Math.floor(index / pageSize);
  }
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
      node("td", displayReais(row.price), "money"));
    const state = node("td", "", "state");
    const checked = row.review.decision === "Conferido";
    state.append(node("span", "", "dot" + (row.pending ? " pending" : checked ? " checked" : "")),
      document.createTextNode(row.pending ? "Revisar"
        : checked && row.commercial !== "Preço manual" ? "Conferido" : row.commercial));
    tr.append(state);
    const activate = (keyboard = false) => {
      selected = row.id;
      saveReviewUrl(true);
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
  renderInspector(lot.items.find((item) => item.id === selected), forceInspector);
}

function renderDashboard(counts) {
  const statusKey = lot.issues.length || !counts.all ? "incomplete"
    : counts.pending ? "pending" : counts.empty ? "missing" : "complete";
  const status = LOT_STATUS[statusKey];
  $("dashboard-status").className = "status-badge " + status.tone;
  $("dashboard-status").textContent = status.label;
  $("dashboard-date").textContent = "Tabela nº " + lot.table + " · Data de referência " + displayDate($("date").value);

  renderProductChart(lot.items);

  const missingOnly = lot.items.filter((item) => !item.pending && item.price == null).length;
  const categories = [
    { label: "Com preço e sem pendência", count: counts.all - counts.pending - missingOnly, color: "#22613e" },
    { label: "Para revisar", count: counts.pending, color: "#a21012" },
    { label: "Sem preço e sem pendência", count: missingOnly, color: "#c26816" },
  ];
  let offset = 0;
  const stops = [];
  for (const category of categories) {
    if (category.count === 0) continue;
    const end = offset + category.count / counts.all * 100;
    stops.push(category.color + " " + offset + "% " + end + "%");
    offset = end;
  }
  $("state-pie").style.background = stops.length ? "conic-gradient(" + stops.join(", ") + ")" : "var(--line)";
  $("state-total").textContent = counts.all;
  $("state-legend").replaceChildren(...categories.map(({ label, count, color }) => {
    const entry = node("li");
    const swatch = node("span", "", "legend-swatch");
    swatch.style.backgroundColor = color;
    swatch.setAttribute("aria-hidden", "true");
    entry.append(swatch, node("span", label), node("strong", count));
    return entry;
  }));

  const adjusted = lot.items.filter((item) => item.commercial === "Preço manual");
  $("dashboard-filled").textContent = adjusted.filter((item) => item.printed == null).length;
  $("dashboard-corrected").textContent = adjusted.filter((item) => item.printed != null).length;
}

function summarizePrices(items) {
  const pricedItems = items.filter((item) => item.price != null);
  return {
    count: items.length, priced: pricedItems.length,
    total: pricedItems.reduce((sum, item) => sum + item.price, 0),
    min: pricedItems.reduce((min, item) => Math.min(min ?? item.price, item.price), null),
    max: pricedItems.reduce((max, item) => Math.max(max ?? item.price, item.price), null),
  };
}

function showProductTotals(product) {
  dashboardProduct = product?.name ?? null;
  const detail = $("product-chart-detail");
  if (!product) {
    detail.textContent = "Nenhum produto disponível nesta tabela.";
    return;
  }
  const label = node("strong", product.name);
  const value = product.priced ? displayReais(product.total) : "Sem preço aplicável";
  detail.replaceChildren(label, document.createTextNode(
    " · " + product.count + " " + (product.count === 1 ? "variação" : "variações")
    + " · " + product.priced + " com preço · Total " + value));
}

function renderProductChart(items) {
  const grouped = new Map();
  for (const item of items) {
    if (!grouped.has(item.product)) grouped.set(item.product, []);
    grouped.get(item.product).push(item);
  }
  const summary = summarizePrices(items);
  $("dashboard-value-total").textContent = displayReais(summary.priced ? summary.total : null);
  $("dashboard-value-average").textContent = displayReais(summary.priced ? Math.round(summary.total / summary.priced) : null);
  $("dashboard-value-min").textContent = displayReais(summary.min);
  $("dashboard-value-max").textContent = displayReais(summary.max);

  const mode = $("product-chart-mode").value;
  const products = [...grouped].map(([name, variants]) => ({ name, ...summarizePrices(variants) }));
  products.sort((left, right) => right[mode] - left[mode] || left.name.localeCompare(right.name, "pt-BR"));
  const chart = $("product-chart");
  const leaders = products.slice(0, 8);
  const peak = Math.max(1, ...leaders.map((product) => product[mode]));
  $("product-chart-caption").textContent = leaders.length + " de " + products.length + " produtos por "
    + (mode === "count" ? "quantidade de variações." : "soma dos preços das variações.");
  showProductTotals(leaders.find((product) => product.name === dashboardProduct) || leaders[0]);
  chart.replaceChildren(...leaders.map((product) => {
    const entry = node("li");
    const button = node("button", "", "product-column");
    const fullValue = mode === "count" ? String(product.count)
      : displayReais(product.priced ? product.total : null);
    button.type = "button";
    button.setAttribute("aria-label", product.name + " · " + fullValue);
    button.setAttribute("aria-pressed", String(product.name === dashboardProduct));
    button.title = product.name + " · " + fullValue;
    const plot = node("span", "", "product-plot");
    plot.style.setProperty("--bar-height", (product[mode] / peak * 100) + "%");
    const value = mode === "count" || !product.priced ? fullValue : compactReais.format(product.total / 100);
    plot.append(node("span", value, "product-bar-value"), node("span", "", "product-bar"));
    button.append(plot, node("span", product.name, "product-axis-label"));
    button.onclick = () => {
      showProductTotals(product);
      for (const column of chart.querySelectorAll(".product-column")) {
        column.setAttribute("aria-pressed", String(column === button));
      }
    };
    entry.append(button);
    return entry;
  }));
  $("product-totals").replaceChildren(...products.map((product) => {
    const row = node("tr");
    row.append(node("td", product.name), node("td", product.count, "money"),
      node("td", product.priced, "money"), node("td", displayReais(product.min), "money"),
      node("td", displayReais(product.max), "money"),
      node("td", displayReais(product.priced ? product.total : null), "money"));
    return row;
  }));
}

function updateAuditToggle() {
  const groups = [...$("audit-events").querySelectorAll(AUDIT_GROUPS)];
  const toggle = $("audit-toggle");
  toggle.hidden = groups.length === 0;
  toggle.textContent = groups.every((group) => group.open) ? "Recolher todos" : "Expandir todos";
}

function renderAudit(batches, search, preserveOpen) {
  const list = $("audit-events");
  const expanded = new Set(preserveOpen
    ? [...list.querySelectorAll("details[open]")].map((group) => group.dataset.key) : []);
  const groups = [];
  for (const batch of batches) {
    const metadata = [batch.supplier, "tabela", batch.table, batch.filename].join(" ");
    const events = batch.changes.filter((event) => matches(search,
      [metadata, event.code, event.product, event.variation, event.author].join(" ")));
    if (events.length) groups.push(auditBatch(batch, events, expanded));
  }
  list.replaceChildren(...groups);
  updateAuditToggle();
  $("audit-empty").hidden = groups.length > 0;
  $("audit-empty").textContent = batches.some((batch) => batch.changes.length)
    ? "Nenhuma alteração corresponde à busca." : "Nenhuma alteração registrada.";
}

function auditDetails(kind, key, expanded) {
  const group = node("details", "", kind);
  group.dataset.key = JSON.stringify(key);
  group.open = expanded.has(group.dataset.key);
  group.ontoggle = updateAuditToggle;
  return group;
}

function auditBatch(batch, events, expanded) {
  const grouped = new Map();
  for (const event of events) {
    if (!grouped.has(event.product)) grouped.set(event.product, []);
    grouped.get(event.product).push(event);
  }
  const batchGroup = auditDetails("audit-batch", [batch.sha256], expanded);
  const header = node("summary", "", "audit-group-summary audit-batch-summary");
  const identity = node("div", "", "audit-batch-identity");
  identity.append(node("strong", "Tabela nº " + batch.table + " · " + batch.supplier));
  identity.append(node("small", "Vigência " + displayDate(batch.start) + " · " + batch.filename, "muted"));
  const count = (total, singular, plural) => total + " " + (total === 1 ? singular : plural);
  header.append(identity, node("span", count(grouped.size, "produto", "produtos")
    + " · " + count(events.length, "registro", "registros"), "audit-count"));
  const contents = node("div", "", "audit-batch-content");
  const imported = node("span", "Importado em " + importDate.format(new Date(batch.imported_at)), "muted");
  const meta = node("div", "", "audit-batch-meta");
  meta.append(imported);
  if (document.body.dataset.view === "audit") {
    const link = node("a", "Abrir lote →");
    link.href = batch.review_url + "?filtro=alteracoes";
    meta.append(link);
  }
  contents.append(meta);
  const products = node("ol", "", "audit-products");
  products.append(...[...grouped].map(([product, revisions]) => {
    const item = node("li");
    const group = auditDetails("audit-group", [batch.sha256, product], expanded);
    const summary = node("summary", "", "audit-group-summary");
    summary.append(node("strong", product),
      node("span", count(revisions.length, "registro", "registros"), "audit-count"));
    const cards = node("ol", "", "audit-revisions");
    cards.append(...revisions.map(auditCard));
    group.append(summary, cards);
    item.append(group);
    return item;
  }));
  contents.append(products);
  batchGroup.append(header, contents);
  const entry = node("li");
  entry.append(batchGroup);
  return entry;
}

function auditCard(event) {
  const card = node("li", "", "audit-card");
  const header = node("header", "", "audit-card-header");
  const attribution = node("div", "", "audit-attribution");
  const timestamp = node("time", auditDate.format(new Date(event.at)), "muted");
  timestamp.dateTime = event.at;
  attribution.append(node("strong", event.author), timestamp);
  header.append(node("strong", event.code + " · " + event.variation), attribution);

  const table = node("table", "", "audit-table");
  const headings = node("tr");
  for (const label of ["Campo", "Antes", "Depois"]) {
    const heading = node("th", label);
    heading.scope = "col";
    headings.append(heading);
  }
  const head = node("thead");
  head.append(headings);
  const body = node("tbody");
  for (const field of event.fields) {
    const row = node("tr");
    const format = (value) => field.money ? displayReais(value) : value || "—";
    row.append(node("td", field.field), node("td", format(field.before)), node("td", format(field.after)));
    body.append(row);
  }
  table.append(head, body);
  card.append(header, table);
  return card;
}

function evidence(label, page, text, itemId, kind) {
  const block = node("div", "", "evidence");
  const line = node("div", "", "source-line");
  const link = node("a", "Abrir PDF ↗");
  link.href = endpoint() + "/pdf#page=" + page;
  link.target = "_blank";
  link.rel = "noopener";
  line.append(node("strong", label + " · Página " + page), link);
  const excerpt = node("img", "", "pdf-excerpt");
  excerpt.alt = "Trecho destacado da página " + page + " do PDF";
  const fallback = node("p", "Trecho sem destaque disponível. Consulte a página completa.", "muted");
  fallback.hidden = true;
  excerpt.onerror = () => { excerpt.hidden = true; fallback.hidden = false; };
  excerpt.src = endpoint() + "/recorte/" + itemId + "/" + kind;
  const details = node("details");
  const image = node("img", "", "pdf-preview");
  image.alt = "Imagem da página " + page + " do PDF importado";
  details.append(node("summary", "Visualizar página"), image);
  details.ontoggle = () => {
    if (details.open && !image.hasAttribute("src")) image.src = endpoint() + "/pagina/" + page;
  };
  block.append(line, excerpt, fallback, node("p", text, "source-text"), details);
  return block;
}

function renderInspector(row, force = false) {
  const panel = $("inspector");
  panel.hidden = !row;
  $("split").classList.toggle("with-inspector", Boolean(row));
  if (!row) {
    panel.replaceChildren();
    return;
  }
  // Preserve text in progress when the user searches or paginates the table.
  if (!force && panel.dataset.item === String(row.id)
      && (panel.querySelector("form")?.contains(document.activeElement) || document.activeElement.id === "manual-price")) return;
  panel.dataset.item = row.id;
  const title = node("div", "", "dialog-title");
  const close = node("button", "×");
  close.type = "button";
  close.setAttribute("aria-label", "Fechar revisão");
  close.onclick = () => { selected = null; saveReviewUrl(true); render(); $("search").focus(); };
  title.append(node("h2", "Revisão do item"), close);
  panel.replaceChildren(title, node("p", row.product, "item-heading"),
    node("p", row.code + " / " + row.variation, "muted"));
  const comparison = node("dl", "", "price-comparison");
  const prices = [];
  let manualField = null;
  if (row.corrected != null) prices.push(["Na tabela", row.printed], ["Na errata", row.corrected]);
  if (row.editable_price) {
    const entry = node("div", "", "price-editor");
    const label = node("label", "Preço aplicável (R$)");
    label.htmlFor = "manual-price";
    const value = node("dd");
    manualField = node("input");
    manualField.id = "manual-price";
    manualField.type = "text";
    manualField.inputMode = "decimal";
    manualField.autocomplete = "off";
    manualField.maxLength = 24;
    manualField.placeholder = "R$ 0,00";
    const editableValue = row.review.manual_price ?? row.source_price;
    manualField.value = editableValue == null ? "" : displayReais(editableValue);
    manualField.onblur = () => formatPriceField(manualField);
    manualField.setAttribute("form", "review-form");
    manualField.setAttribute("aria-describedby", "manual-price-help");
    const clearHelp = row.source_price == null
      ? "Para retirar o preço, deixe o campo vazio."
      : "Para voltar ao preço extraído, deixe o campo vazio.";
    const help = node("small", "A alteração entra no Excel ao marcar como conferido. " + clearHelp);
    help.id = "manual-price-help";
    const rawValue = row.printed != null ? displayReais(row.printed)
      : row.raw === "sob consulta" ? "Sob consulta" : "Traço na fonte";
    value.append(manualField, help);
    const term = node("dt");
    term.append(label);
    entry.append(term, value);
    comparison.append(entry);
    panel.append(node("p", "No PDF: " + rawValue, "muted"));
  } else if (row.corrected == null || row.price !== row.corrected) prices.push(["Preço aplicável", row.price]);
  for (const [label, value] of prices) {
    const entry = node("div");
    entry.append(node("dt", label), node("dd", displayReais(value)));
    comparison.append(entry);
  }
  panel.append(comparison, node("p", row.commercial + " · " + displayDate($("date").value), "muted"));
  if (row.alert) panel.append(node("p", row.alert + ". Verifique a fonte ou confirme com o fornecedor.", "alert"));
  panel.append(evidence("Tabela original", row.page, row.source, row.id, "original"));
  if (row.rule_source) panel.append(evidence("Regra comercial", row.rule_page, row.rule_source, row.id, "regra"));

  const form = node("form");
  form.id = "review-form";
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
    const details = { decision: event.submitter?.value || "Conferido", note: note.value, author: name.value };
    if (manualField) {
      details.manual_price = manualField.value.trim() || null;
      manualField.disabled = true;
    }
    try {
      await request(endpoint() + "/revisao/" + row.id, { method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(details) });
      localStorage.setItem("reviewer", name.value);
      if (await refresh(true)) notify("Decisão de conferência registrada.", true);
    } catch (error) {
      showError(error);
    } finally {
      confirm.disabled = pending.disabled = false;
      if (manualField) manualField.disabled = false;
    }
  };
  if (row.review.decision) {
    panel.append(node("p", row.review.decision + " · " + row.review.author, "muted"));
  }
  panel.append(form);
}

function showError(error) { notify(error.message); }

async function importPdf(data, control, errorOutput = $("upload-error")) {
  if (importing) return;
  importing = true;
  control.disabled = true;
  if ($("pdf-file")) $("pdf-file").disabled = true;
  const label = control.textContent;
  control.textContent = "Processando PDF…";
  if (errorOutput) errorOutput.hidden = true;
  try {
    const result = await request("/api/lotes", { method: "POST", body: data });
    location.assign(result.review_url + "?importado=1");
  } catch (error) {
    if (errorOutput) {
      errorOutput.textContent = error.message;
      errorOutput.hidden = false;
    } else showError(error);
    control.textContent = label;
    control.disabled = false;
    if ($("pdf-file")) $("pdf-file").disabled = false;
    importing = false;
  }
}

function importCasePdf(control, errorOutput) {
  const data = new FormData();
  data.set("example", "1");
  return importPdf(data, control, errorOutput);
}

function setUploadFile(file) {
  uploadFile = file;
  $("file-label").textContent = file ? file.name : "Arraste o PDF ou clique para selecionar";
  $("upload-error").hidden = true;
}

function initUpload() {
  $("pdf-file").onchange = (event) => setUploadFile(event.target.files[0] || null);
  const dropZone = $("drop-zone");
  dropZone.ondragover = (event) => {
    event.preventDefault();
    if (!importing) dropZone.classList.add("dragging");
  };
  dropZone.ondragleave = () => dropZone.classList.remove("dragging");
  dropZone.ondrop = (event) => {
    event.preventDefault();
    dropZone.classList.remove("dragging");
    if (!importing) setUploadFile(event.dataTransfer.files[0] || null);
  };
  $("upload-form").onsubmit = (event) => {
    event.preventDefault();
    if (!uploadFile || !/\.pdf$/i.test(uploadFile.name) || uploadFile.size > 20 * 1024 * 1024) {
      $("upload-error").textContent = "Selecione um arquivo PDF de até 20 MB.";
      $("upload-error").hidden = false;
      return;
    }
    const data = new FormData();
    data.set("pdf", uploadFile);
    importPdf(data, $("upload-submit"));
  };
}

function initAuditToggle() {
  $("audit-toggle").onclick = () => {
    const groups = [...$("audit-events").querySelectorAll(AUDIT_GROUPS)];
    const expand = groups.some((group) => !group.open);
    for (const group of groups) group.open = expand;
    updateAuditToggle();
  };
}

async function loadGlobalAudit() {
  auditLots = await request("/api/alteracoes");
  renderAudit(auditLots, searchTerms($("audit-search").value), false);
}

function initTableAssistant(root, getContext) {
  const buttons = root.querySelectorAll("[data-lot-question]");
  const transcript = root.querySelector(".chat-messages");
  const viewport = root.querySelector(".chat-scroll");
  const threads = new Map();
  let displayed = null;

  function message(role, content) {
    const entry = node("article", "", "chat-message chat-" + role);
    if (role === "agent") entry.append(node("span", "✦", "chat-avatar"));
    const bubble = node("div", "", "chat-bubble");
    bubble.append(node("span", role === "agent" ? "Agente IA" : "Você", "chat-speaker sr-only"),
      node("p", content, "chat-text"));
    entry.append(bubble);
    return entry;
  }

  function scrollToLatest() { viewport.scrollTop = viewport.scrollHeight; }
  function setQuestionsDisabled(disabled) {
    for (const button of buttons) button.disabled = disabled;
  }

  function welcomeMessage() {
    const entry = message("agent", "");
    const text = entry.querySelector(".chat-text");
    "Como posso ajudar hoje?".split(" ").forEach((word, index) => {
      const segment = node("span", word, "chat-welcome-word");
      segment.style.setProperty("--word-index", index);
      if (index) text.append(" ");
      text.append(segment);
    });
    return entry;
  }

  function showThread(context) {
    if (!context) return;
    const key = context.id;
    if (key === displayed && transcript.childElementCount) return;
    displayed = key;
    if (!threads.has(key)) {
      threads.set(key, { lastItem: null, busy: false, turns: [], messages: [welcomeMessage()] });
    }
    const thread = threads.get(key);
    transcript.replaceChildren(...thread.messages);
    setQuestionsDisabled(thread.busy);
    scrollToLatest();
  }

  async function submitQuestion(text) {
    const context = getContext();
    if (!context) return;
    showThread(context);
    const thread = threads.get(context.id);
    if (thread.busy) return;
    thread.busy = true;
    setQuestionsDisabled(true);
    const sent = message("user", text);
    const reply = message("agent", "");
    const answer = reply.querySelector(".chat-text");
    const dots = node("span", "", "chat-typing");
    dots.setAttribute("aria-hidden", "true");
    dots.append(node("span"), node("span"), node("span"));
    answer.append(node("span", "Preparando resposta", "sr-only"), dots);
    const sources = node("ul", "", "chat-sources");
    sources.setAttribute("aria-label", "Fontes da resposta");
    thread.messages.push(sent, reply);
    transcript.append(sent, reply);
    scrollToLatest();
    try {
      const result = await request("/api/lotes/" + encodeURIComponent(context.id) + "/perguntar", {
        method: "POST", headers: { "Content-Type": "application/json" },
        signal: AbortSignal.timeout(110000),
        body: JSON.stringify({ pergunta: text, data: context.date, contexto: thread.lastItem, historico: thread.turns }),
      });
      answer.textContent = result.answer;
      thread.turns = [...thread.turns, { pergunta: text, resposta: result.answer.slice(0, 800) }].slice(-3);
      const ids = [...new Set(result.items.map((row) => row.id))];
      if (ids.length) thread.lastItem = ids.length === 1 ? ids[0] : null;
      for (const row of result.items) {
        const entry = node("li");
        entry.append(node("strong", row.code + " · " + displayDate(row.date)));
        const value = row.price == null ? "Sem preço aplicável" : displayReais(row.price);
        entry.append(node("p", value + " · " + row.status + (row.pending ? " · Para revisar" : ""), "muted"));
        for (const source of row.sources) {
          const links = node("span", "", "answer-links");
          for (const [label, url] of [[source.label + " · pág. " + source.page, source.pdf],
                                      ["Ver destaque", source.excerpt]]) {
            const link = node("a", label);
            link.href = url;
            link.target = "_blank";
            link.rel = "noopener";
            links.append(link);
          }
          entry.append(links);
        }
        sources.append(entry);
      }
      for (const source of result.sources ?? []) {
        const entry = node("li");
        const link = node("a", source.label);
        link.href = source.pdf;
        link.target = "_blank";
        link.rel = "noopener";
        entry.append(link);
        sources.append(entry);
      }
      if (sources.childElementCount) reply.querySelector(".chat-bubble").append(sources);
    } catch (error) {
      answer.textContent = error.name === "TimeoutError"
        ? "A resposta demorou mais que o esperado. Tente enviar a mensagem novamente."
        : error.message;
    } finally {
      thread.busy = false;
      if (displayed === context.id) {
        setQuestionsDisabled(false);
        scrollToLatest();
      }
    }
  }
  for (const button of buttons) button.onclick = () => submitQuestion(button.dataset.lotQuestion);
  showThread(getContext());
  return { refresh: () => showThread(getContext()) };
}

function initAgent() {
  const dialog = $("agent-dialog");
  const empty = $("agent-empty");
  const lotStatus = $("agent-lot");
  const run = $("run-eval");
  const result = $("eval-result");
  const cases = $("eval-cases");
  let selectedLot = null;
  const picker = $("agent-lot-select");
  const currentLotId = document.body.dataset.lotId;
  const chat = initTableAssistant(dialog.querySelector(".table-assistant"), () => {
    if (!selectedLot) return null;
    const reviewDate = selectedLot.id === currentLotId ? $("date")?.value : null;
    return { id: selectedLot.id, date: reviewDate || selectedLot.start };
  });
  function selectLot(lot) {
    if (selectedLot?.id !== lot?.id) {
      result.hidden = true;
      cases.replaceChildren();
      $("agent-evaluation").open = false;
    }
    selectedLot = lot;
    lotStatus.textContent = lot ? lot.supplier + " · Tabela nº " + lot.table : "";
    lotStatus.hidden = !lot;
    empty.hidden = Boolean(lot);
    $("agent-tools").hidden = !lot;
    $("agent-evaluation").hidden = lot?.table !== "27";
    if (lot) chat.refresh();
  }
  picker.onchange = () => selectLot(records.find((lot) => lot.id === picker.value));
  $("open-agent").onclick = async () => {
    lotStatus.textContent = "Carregando lotes importados…";
    lotStatus.hidden = false;
    empty.hidden = true;
    $("agent-import-error").hidden = true;
    $("agent-tools").hidden = true;
    dialog.showModal();
    try {
      await loadImports();
      const chosen = records.find((lot) => lot.id === (selectedLot?.id ?? currentLotId)) ?? records[0];
      picker.replaceChildren(...records.map((lot) => {
        const option = node("option", lot.supplier + " · Tabela " + lot.table + " · " + importDate.format(new Date(lot.created)));
        option.value = lot.id;
        return option;
      }));
      $("agent-picker").hidden = records.length < 2;
      if (chosen) picker.value = chosen.id;
      selectLot(chosen);
    } catch (error) {
      lotStatus.textContent = error.message;
    }
  };
  const example = $("agent-example");
  if (example) example.onclick = () => importCasePdf(example, $("agent-import-error"));
  $("close-agent").onclick = () => dialog.close();
  run.onclick = async () => {
    if (!selectedLot || run.disabled) return;
    const evaluatedLot = selectedLot.id;
    run.disabled = true;
    result.hidden = false;
    result.textContent = "Executando a avaliação…";
    cases.replaceChildren();
    try {
      const evaluation = await request("/api/lotes/" + encodeURIComponent(evaluatedLot) + "/avaliar",
                                       { method: "POST" });
      if (selectedLot?.id !== evaluatedLot) return;
      result.textContent = evaluation.passed + " de " + evaluation.total + " casos aprovados.";
      const values = (items) => items.length ? items.map((value) => value == null
        ? "Sem preço" : displayReais(value)).join(" · ") : "Sem resultado";
      cases.replaceChildren(...evaluation.cases.map((test) => {
        const entry = node("li");
        const heading = node("div", "", "eval-case-header");
        heading.append(node("strong", test.name), node("span", test.passed ? "Aprovado" : "Verificar",
          "status-badge " + (test.passed ? "success" : "warning")));
        entry.append(heading, node("p", test.question, "muted"), node("p", values(test.actual)));
        if (!test.passed) entry.append(node("p", "Esperado: " + values(test.expected), "muted"));
        return entry;
      }));
    } catch (error) {
      if (selectedLot?.id === evaluatedLot) result.textContent = error.message;
    } finally {
      run.disabled = false;
    }
  };
}

function initReview() {
  const chat = initTableAssistant($("dashboard-view").querySelector(".table-assistant"),
    () => lot && { id: lot.sha256, date: $("date").value });
  const remove = $("delete-current-lot");
  remove.onclick = () => openDelete({ id: lot.sha256, supplier: lot.supplier, table: lot.table });
  initDelete(() => location.assign(remove.dataset.returnUrl));
  $("dashboard-nav").onclick = (event) => {
    if (!lot || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    filter = "dashboard";
    page = 0;
    saveReviewUrl(true);
    render();
    chat.refresh();
  };
  $("product-chart-mode").onchange = () => renderProductChart(lot.items);
  $("dashboard-audit").onclick = () => {
    const tab = document.querySelector('[data-filter="audit"]');
    tab.click();
    tab.focus();
  };
  window.addEventListener("pageshow", (event) => {
    if (event.persisted && filter === "audit") renderAudit([lot], searchTerms($("search").value), false);
  });
  $("search").oninput = () => { page = 0; render(); };
  $("date").onchange = () => {
    if (!$("date").value) $("date").value = lot.start;
    saveReviewUrl(true);
    refresh().catch(showError);
  };
  $("previous").onclick = () => { page -= 1; render(); };
  $("next").onclick = () => { page += 1; render(); };
  document.querySelectorAll("[data-filter]").forEach((button) => {
    button.onclick = () => { filter = button.dataset.filter; page = 0; saveReviewUrl(true); render(); };
  });
  const openReview = () => loadReview().then(() => {
    if (filter === "dashboard") chat.refresh();
  }).catch(showError);
  window.addEventListener("popstate", openReview);
  openReview();
}

if ($("example")) {
  $("example").onclick = () => importCasePdf($("example"));
}
if ($("records") || $("latest-lot")) {
  if ($("records")) {
    $("history-search").oninput = renderHistory;
    $("history-filter").onchange = renderHistory;
    initDelete((id) => {
      records = records.filter((entry) => entry.id !== id);
      renderHistory();
      $("history-title").focus();
      notify("Lote excluído.", true);
    });
  }
  window.addEventListener("pageshow", (event) => { if (event.persisted) loadImports().catch(showError); });
  loadImports().catch(showError);
}
if ($("upload-form")) initUpload();
if ($("open-agent")) initAgent();
if ($("audit-toggle")) initAuditToggle();
if ($("audit-search")) {
  $("audit-search").oninput = () => renderAudit(auditLots, searchTerms($("audit-search").value), true);
  window.addEventListener("pageshow", (event) => { if (event.persisted) loadGlobalAudit().catch(showError); });
  loadGlobalAudit().catch(showError);
}
if ($("workspace")) initReview();
window.addEventListener("pageshow", (event) => {
  // Returning from the newly imported lot can restore a frozen page with disabled controls.
  if (!event.persisted || !importing) return;
  importing = false;
  for (const id of ["example", "agent-example"]) {
    const button = $(id);
    if (button) {
      button.disabled = false;
      button.textContent = "Usar PDF do case";
    }
  }
  if ($("upload-submit")) {
    $("upload-submit").disabled = $("pdf-file").disabled = false;
    $("upload-submit").textContent = "Processar PDF";
  }
});
