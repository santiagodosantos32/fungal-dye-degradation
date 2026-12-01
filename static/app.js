let jobId = null;
let modelData = [];
let downloadedArticles = [];
let articleEntityData = [];
let entitiesByArticleLoaded = false;
let visibleArticleCount = 5;
let entityArticleSearchTerm = "";
let entityArticleLabelFilter = "ALL";
let activeRelationshipType = "dye-organism";
let activeRelationshipView = "network";
let pathwayData = null;
let relationshipData = {};
let selectedRelationshipNode = null;
let relationshipSearchTerm = "";
let visibleRelationshipCount = 35;
let rawPercentageRelations = [];
let dyeCatalog = [];
let visibleDyeCount = 5;
let selectedRelationshipDye = "";
let visibleRelationshipChemicalCount = 5;
const RELATIONSHIP_CHEMICALS_PER_PAGE = 5;
const relationshipChemicalLookupsStarted = new Set();
const DYES_PER_PAGE = 5;
const dyeChemicalData = new Map();
const dyeAutoLookupPromises = new Map();
const ARTICLES_PER_PAGE = 5;
const $ = (id) => document.getElementById(id);

const RELATIONSHIP_TYPES = [
  { key: "dye-organism", label: "DYE–ORGANISM", short: "Colorante–organismo" },
  { key: "dye-percentage", label: "DYE–PERCENTAGE", short: "Colorante–porcentaje" },
  { key: "organism-enzyme", label: "ORGANISM–ENZYME", short: "Organismo–enzima" },
  { key: "dye-enzyme", label: "DYE–ENZYME", short: "Colorante–enzima" }
];

const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[ch]));

function normalizeName(value) {
  return String(value ?? "").normalize("NFKC").replace(/\s+/g, " ").trim().toLocaleLowerCase();
}

function showMessage(text, error = false) {
  $("message").textContent = text;
  $("message").className = error ? "message error" : "message";
}

async function api(url, options = {}) {
  const response = await fetch(url, options);
  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await response.json() : {};
  if (!response.ok) {
    const detail = data.detail;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail || response.statusText));
  }
  return data;
}

function selectedModel() {
  return $("modelSelect").value || "V3";
}

function renderModelInfo(key) {
  const model = modelData.find((item) => item.key === key);
  if (!model) return;
  $("modelDescription").innerHTML = `
    <strong>${escapeHtml(model.name)}${model.recommended ? " · Recomendado" : ""}</strong>
    <span>${escapeHtml(model.focus)}. ${model.available ? "Modelo disponible." : "No se encontró el archivo del modelo."}</span>`;
  $("modelMetrics").innerHTML = [
    ["PRECISIÓN VALIDACIÓN", model.precision],
    ["RECALL VALIDACIÓN", model.recall],
    ["F1 VALIDACIÓN", model.f1],
    ["MACRO F1", model.macro_f1]
  ].map(([label, value]) => `
    <div><span>${label}</span><strong>${Number(value).toFixed(2)}%</strong></div>`).join("");
  $("modelSelect").value = key;
  $("processModel").value = key;
  $("selectedModelNote").textContent = `Se usará ${model.name} en esta búsqueda. Métricas históricas de validación; no son una garantía para abstracts nuevos.`;
}

async function checkHealth() {
  try {
    const data = await api("/api/health");
    modelData = data.models || [];
    const available = modelData.filter((model) => model.available);
    $("modelSelect").innerHTML = modelData.map((model) => `
      <option value="${escapeHtml(model.key)}" ${model.available ? "" : "disabled"}>
        ${escapeHtml(model.name)} · P ${Number(model.precision).toFixed(2)}% · F1 ${Number(model.f1).toFixed(2)}%${model.available ? "" : " · no instalado"}
      </option>`).join("");
    $("processModel").innerHTML = modelData.map((model) => `
      <option value="${escapeHtml(model.key)}" ${model.available ? "" : "disabled"}>
        ${escapeHtml(model.name)}${model.recommended ? " · Recomendado DYE–PERCENTAGE" : ""}${model.available ? "" : " · no instalado"}
      </option>`).join("");
    const preferred = modelData.find((m) => m.key === data.default_model && m.available) || available[0];
    if (preferred) {
      renderModelInfo(preferred.key);
      $("modelBadge").innerHTML = `<span class="status-dot"></span> ${available.length}/3 modelos disponibles`;
      $("modelBadge").classList.toggle("warning", available.length < 3);
    } else {
      $("modelBadge").textContent = "No se encontraron modelos NER";
      $("modelBadge").classList.add("bad");
      $("processBtn").disabled = true;
    }
    $("modelSelect").disabled = available.length === 0;
    $("modelSelect").addEventListener("change", () => renderModelInfo(selectedModel()));
    $("processModel").addEventListener("change", () => {
      $("selectedModelNote").textContent = `Se usará NER ${$("processModel").value} en esta búsqueda.`;
    });
  } catch (error) {
    $("modelBadge").textContent = "Error de conexión con la aplicación";
    $("modelBadge").classList.add("bad");
  }
}

function setExportLinks(entitiesReady = false) {
  if (!jobId) return;
  const links = {
    exportArticles: `/api/jobs/${jobId}/export/articles`,
    exportEntities: `/api/jobs/${jobId}/export/entities_by_article`,
    exportXlsx: `/api/jobs/${jobId}/export/xlsx`
  };
  const ready = {
    exportArticles: true,
    exportEntities: entitiesReady,
    exportXlsx: true
  };
  Object.entries(links).forEach(([id, href]) => {
    const link = $(id);
    if (!link) return;
    link.href = href;
    link.classList.toggle("disabled", !ready[id]);
    link.setAttribute("aria-disabled", ready[id] ? "false" : "true");
    link.style.pointerEvents = ready[id] ? "auto" : "none";
    link.style.opacity = ready[id] ? "1" : ".42";
    link.title = ready[id]
      ? "Descargar archivo de investigación"
      : "Ejecuta NER para generar este archivo";
  });
  updateRelationshipExport();
}

function updateRelationshipExport() {
  const link = $("exportCurrentRelationship");
  if (!link) return;
  const ready = Boolean(jobId && relationshipData[activeRelationshipType]);
  if (ready) {
    link.href = `/api/jobs/${jobId}/export/relationship-map/${activeRelationshipType}`;
    link.classList.remove("disabled");
    link.removeAttribute("aria-disabled");
    link.style.pointerEvents = "auto";
    link.style.opacity = "1";
  } else {
    link.removeAttribute("href");
    link.classList.add("disabled");
    link.setAttribute("aria-disabled", "true");
    link.style.pointerEvents = "none";
    link.style.opacity = ".42";
  }
}

function labelClass(label) {
  return `label-${String(label || "").toLowerCase().replace(/[^a-z0-9]+/g, "_")}`;
}

function renderHighlightedAbstract(abstract, entities) {
  const text = String(abstract || "");
  const spans = (entities || []).flatMap((entity) => entity.spans || [])
    .filter((span) => Number.isInteger(Number(span.start)) && Number.isInteger(Number(span.end))
      && Number(span.start) >= 0 && Number(span.end) > Number(span.start) && Number(span.end) <= text.length)
    .sort((a, b) => Number(a.start) - Number(b.start) || Number(b.end) - Number(a.end));
  if (!spans.length) return escapeHtml(text);
  let output = "";
  let cursor = 0;
  for (const span of spans) {
    const start = Number(span.start);
    const end = Number(span.end);
    if (start < cursor) continue;
    output += escapeHtml(text.slice(cursor, start));
    output += `<mark class="ner-mark ${labelClass(span.label)}" title="${escapeHtml(span.label)}">${escapeHtml(text.slice(start, end))}</mark>`;
    cursor = end;
  }
  output += escapeHtml(text.slice(cursor));
  return output;
}

function renderArticleEntityGroups(entities) {
  if (!entities || !entities.length) {
    return entitiesByArticleLoaded
      ? `<div class="article-no-entities">El modelo no identificó entidades en este abstract.</div>`
      : `<div class="article-no-entities">Ejecuta NER para mostrar las entidades reconocidas en este artículo.</div>`;
  }
  return `<div class="article-entity-groups">${entities.map((entity, index) => `
    <details class="article-entity-group">
      <summary>
        <span class="entity-category-tag ${labelClass(entity.label)}">${escapeHtml(entity.label)}</span>
        <span class="article-entity-name">${escapeHtml(entity.text)}</span>
        <span class="entity-mention-count">${Number(entity.mention_count || 1)} mención(es)</span>
      </summary>
      <div class="entity-evidence-list">
        ${(entity.evidence || []).map((item) => `
          <div class="entity-evidence-item">
            ${escapeHtml(item.sentence)}
            <small>Oración ${escapeHtml(item.sentence_number || "—")}</small>
          </div>`).join("") || `<small>Sin oración de evidencia disponible.</small>`}
      </div>
    </details>`).join("")}</div>`;
}

function getFilteredArticleData() {
  const query = normalizeName(entityArticleSearchTerm);
  const labelFilter = String(entityArticleLabelFilter || "ALL").toUpperCase();
  return articleEntityData.filter((article) => {
    const entities = article.entities || [];
    const labelMatch = labelFilter === "ALL"
      || entities.some((entity) => String(entity.label).toUpperCase() === labelFilter);
    if (!labelMatch) return false;
    if (!query) return true;
    const entityText = entities.map((entity) => `${entity.label} ${entity.text}`).join(" ");
    return normalizeName(`${article.title} ${article.pmid} ${article.abstract} ${entityText}`).includes(query);
  });
}

function renderArticles() {
  const list = $("articleList");
  const filtered = getFilteredArticleData();
  const total = filtered.length;
  if (!articleEntityData.length) {
    list.className = "article-list empty-state";
    list.innerHTML = "Los abstracts aparecerán aquí después de la búsqueda en PubMed.";
    $("articleLabel").textContent = "0 artículos";
    $("entityArticleSummary").textContent = "Sin resultados";
    return;
  }
  if (!total) {
    list.className = "article-list empty-state";
    list.innerHTML = "No hay artículos que coincidan con los filtros seleccionados.";
    $("entityArticleSummary").textContent = "0 coincidencias";
    return;
  }

  const shown = Math.min(visibleArticleCount, total);
  const cards = filtered.slice(0, shown).map((article) => {
    const abstract = String(article.abstract || "");
    const preview = abstract.length > 340 ? `${abstract.slice(0, 340)}…` : abstract;
    const entities = article.entities || [];
    const activeLabelFilter = String(entityArticleLabelFilter || "ALL").toUpperCase();
    const displayEntities = activeLabelFilter === "ALL"
      ? entities
      : entities.filter((entity) => String(entity.label).toUpperCase() === activeLabelFilter);
    const highlighted = renderHighlightedAbstract(abstract, displayEntities);
    return `
      <article class="article-card article-entity-card">
        <div class="article-entity-card-head">
          <h4><a href="https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(article.pmid)}/" target="_blank" rel="noopener">${escapeHtml(article.title || "Artículo sin título")} ↗</a></h4>
        </div>
        <div class="article-entity-meta">
          <span>PMID ${escapeHtml(article.pmid)}</span>
          <span>${escapeHtml(article.year || "Año no indicado")}</span>
          <span>${Number(article.entity_count || 0)} menciones · ${Number(article.unique_entity_count || 0)} entidades únicas</span>
        </div>
        <p class="article-abstract-preview">${escapeHtml(preview || "Este registro no contiene abstract disponible.")}</p>
        ${abstract ? `<details class="article-abstract-details"><summary>Ver abstract completo con entidades resaltadas</summary><div class="article-abstract-full">${highlighted}</div></details>` : ""}
        ${renderArticleEntityGroups(displayEntities)}
      </article>`;
  }).join("");

  const nextCount = Math.min(ARTICLES_PER_PAGE, total - shown);
  const controls = total > ARTICLES_PER_PAGE || shown > ARTICLES_PER_PAGE ? `
    <div class="article-list-controls">
      <span>Mostrando ${shown} de ${total} artículos${entityArticleSearchTerm || entityArticleLabelFilter !== "ALL" ? " filtrados" : ""}</span>
      <div class="article-list-control-buttons">
        ${shown < total ? `<button class="button secondary small" type="button" data-action="articles-more">Ver ${nextCount} más</button>` : ""}
        ${shown > ARTICLES_PER_PAGE ? `<button class="button secondary small" type="button" data-action="articles-less">Ver menos</button>` : ""}
      </div>
    </div>` : `<div class="article-list-controls"><span>Mostrando ${shown} de ${total} artículos</span></div>`;

  list.className = "article-list";
  list.innerHTML = cards + controls;
  $("articleLabel").textContent = `${articleEntityData.length} artículos`;
  if (entitiesByArticleLoaded) {
    const withEntities = articleEntityData.filter((article) => Number(article.entity_count || 0) > 0).length;
    const mentions = articleEntityData.reduce((sum, article) => sum + Number(article.entity_count || 0), 0);
    $("entityArticleSummary").textContent = `${mentions.toLocaleString("es-CO")} menciones · ${withEntities} artículos con entidades · ${total} coincidencias`;
  } else {
    $("entityArticleSummary").textContent = "Muestra inicial: 5 abstracts. Ejecuta NER para ver las entidades.";
  }
}

function resetResults() {
  $("entityCount").textContent = "—";
  $("relationCount").textContent = "—";
  $("organismRelationCount").textContent = "—";
  $("dyeCount").textContent = "0";
  $("dyeList").innerHTML = "Los colorantes detectados aparecerán aquí después de ejecutar NER.";
  $("dyeList").className = "dye-list empty-state";
  articleEntityData = [];
  entitiesByArticleLoaded = false;
  visibleArticleCount = ARTICLES_PER_PAGE;
  entityArticleSearchTerm = "";
  entityArticleLabelFilter = "ALL";
  if ($("entityArticleSearch")) $("entityArticleSearch").value = "";
  if ($("entityArticleLabel")) {
    $("entityArticleLabel").value = "ALL";
    $("entityArticleLabel").disabled = true;
  }
  $("entityArticleSummary").textContent = "Ejecuta NER para ver las entidades por artículo.";
  relationshipData = {};
  pathwayData = null;
  visibleRelationshipCount = 35;
  activeRelationshipView = "network";
  document.querySelectorAll("[data-action='relationship-view']").forEach((button) => {
    const active = button.dataset.view === "network";
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  });
  selectedRelationshipNode = null;
  selectedRelationshipDye = "";
  dyeCatalog = [];
  visibleDyeCount = DYES_PER_PAGE;
  dyeChemicalData.clear();
  dyeAutoLookupPromises.clear();
  relationshipSearchTerm = "";
  if ($("relationshipSearch")) $("relationshipSearch").value = "";
  $("relationshipGraph").className = "network-graph empty-state";
  $("relationshipGraph").textContent = "Ejecuta NER para construir los mapas de relaciones.";
  $("relationshipList").innerHTML = "";
  $("relationshipDiagnostic").textContent = "Las asociaciones se mostrarán con la oración y el PMID que las respalda.";
  $("relationshipSummary").textContent = "Sin datos";
  $("relationshipLabel").textContent = "Sin datos";
  $("articleList").className = "article-list empty-state";
  $("articleList").textContent = "Los abstracts aparecerán aquí después de la búsqueda en PubMed.";
  $("articleLabel").textContent = "0 artículos";
}

async function runSearch() {
  $("searchBtn").disabled = true;
  $("processBtn").disabled = true;
  resetResults();
  showMessage("Consultando PubMed y descargando abstracts…");
  try {
    const data = await api("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: $("query").value, limit: Number($("limit").value) })
    });
    jobId = data.job_id;
    $("articleCount").textContent = data.downloaded;
    $("abstractCount").textContent = data.with_abstract;
    $("entityCount").textContent = "—";
    $("relationCount").textContent = "—";
    $("organismRelationCount").textContent = "—";
    $("resultHint").textContent = `${data.total_hits} coincidencias en PubMed · ${data.downloaded} registros descargados`;
    downloadedArticles = Array.isArray(data.articles) ? data.articles : [];
    articleEntityData = downloadedArticles.map((article) => ({
      ...article, entities: [], entity_count: 0, unique_entity_count: 0, label_counts: {}
    }));
    visibleArticleCount = ARTICLES_PER_PAGE;
    entitiesByArticleLoaded = false;
    renderArticles();
    $("processBtn").disabled = data.with_abstract === 0 || !modelData.some((m) => m.available);
    $("processModel").value = selectedModel();
    $("selectedModelNote").textContent = `Se usará ${$("processModel").value}. Puedes cambiar el modelo antes de ejecutar el análisis.`;
    setExportLinks();
    showMessage("Búsqueda completada. Se muestran 5 abstracts; pulsa «Ver más» para consultar los siguientes. Ejecuta NER para ver sus entidades.");
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    $("searchBtn").disabled = false;
  }
}

async function runProcess() {
  if (!jobId) return;
  $("processBtn").disabled = true;
  const model = $("processModel").value || "V3";
  showMessage(`Ejecutando ${model}, extracción de entidades y relaciones…`);
  try {
    const data = await api(`/api/jobs/${jobId}/process`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model })
    });
    $("entityCount").textContent = data.counts.entities;
    $("relationCount").textContent = data.counts.relations;
    $("organismRelationCount").textContent = data.counts.organism_dye_relations ?? 0;
    $("resultHint").textContent = `Procesamiento con ${data.model} · ${data.counts.articles} artículos`;
    const sections = await Promise.allSettled([
      loadEntities(), loadRelations(), loadDyes(), loadRelationshipMap(activeRelationshipType), loadRelationshipPathways()
    ]);
    setExportLinks(true);
    const failedSections = sections
      .map((result, index) => result.status === "rejected"
        ? ["entidades", "relaciones DYE–PERCENTAGE", "colorantes", "mapa de relaciones", "rutas Sankey"][index]
        : null)
      .filter(Boolean);
    if (failedSections.length) {
      showMessage(`NER finalizado, pero no se pudieron cargar: ${failedSections.join(", ")}.`, true);
    } else {
      showMessage(`Procesamiento finalizado con ${data.model}. Puedes cambiar entre los cuatro mapas de relaciones.`);
    }
  } catch (error) {
    $("relationshipGraph").className = "network-graph empty-state";
    $("relationshipGraph").textContent = error.message;
    showMessage(error.message, true);
  } finally {
    $("processBtn").disabled = false;
  }
}

async function loadEntities() {
  const data = await api(`/api/jobs/${jobId}/entities/by-article`);
  articleEntityData = data.articles || [];
  entitiesByArticleLoaded = true;
  visibleArticleCount = ARTICLES_PER_PAGE;
  $("entityCount").textContent = Number(data.total_entities || 0).toLocaleString("es-CO");
  $("entityArticleLabel").disabled = false;
  renderArticles();
  return data;
}

async function loadRelations() {
  const data = await api(`/api/jobs/${jobId}/relations`);
  rawPercentageRelations = data.relations || [];
  return data;
}

async function loadRelationshipMap(kind = activeRelationshipType) {
  activeRelationshipType = kind;
  visibleRelationshipCount = 35;
  visibleRelationshipChemicalCount = RELATIONSHIP_CHEMICALS_PER_PAGE;
  const data = await api(`/api/jobs/${jobId}/relationship-map/${kind}`);
  relationshipData[kind] = data;
  selectedRelationshipNode = null;
  if (!["dye-organism", "dye-enzyme", "dye-percentage"].includes(kind) && activeRelationshipView !== "sankey") selectedRelationshipDye = "";
  renderRelationshipMap();
  updateRelationshipExport();
  document.querySelectorAll("[data-action='relationship-type']").forEach((button) => {
    const active = button.dataset.type === kind;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  });
  return data;
}

async function loadRelationshipPathways() {
  pathwayData = await api(`/api/jobs/${jobId}/relationship-pathways`);
  if (activeRelationshipView === "sankey") renderRelationshipMap();
  return pathwayData;
}

function setRelationshipView(view) {
  activeRelationshipView = view;
  visibleRelationshipChemicalCount = RELATIONSHIP_CHEMICALS_PER_PAGE;
  document.querySelectorAll("[data-action='relationship-view']").forEach((button) => {
    const active = button.dataset.view === view;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  });
  renderRelationshipMap();
}


function getRelationshipDyeCandidates() {
  const totals = new Map();
  const add = (name, articleCount = 1) => {
    const clean = String(name || "").trim();
    if (!clean) return;
    const key = normalizeName(clean);
    const current = totals.get(key) || { name: clean, article_count: 0 };
    current.article_count += Math.max(1, Number(articleCount || 1));
    totals.set(key, current);
  };

  if (activeRelationshipView === "sankey") {
    (pathwayData?.paths || []).forEach((path) => add(path.dye, path.article_count));
  } else {
    const data = relationshipData[activeRelationshipType];
    (data?.relations || []).forEach((relation) => {
      if (String(relation.left_label || "").toUpperCase() === "DYE") {
        add(relation.left, relation.article_count);
      }
      if (String(relation.right_label || "").toUpperCase() === "DYE") {
        add(relation.right, relation.article_count);
      }
    });
  }

  return [...totals.values()].sort((a, b) =>
    b.article_count - a.article_count || a.name.localeCompare(b.name)
  );
}

function renderRelationshipChemicalGallery() {
  const gallery = $("relationshipChemicalGallery");
  if (!gallery) return;
  const candidates = getRelationshipDyeCandidates();
  if (!candidates.length) {
    gallery.hidden = true;
    gallery.innerHTML = "";
    return;
  }

  gallery.hidden = false;
  const visible = candidates.slice(0, visibleRelationshipChemicalCount);
  const cards = visible.map((item) => {
    const key = normalizeName(item.name);
    const chemical = dyeChemicalData.get(key);
    const confirmed = chemical && !chemical.needs_confirmation && !chemical.lookup_failed;
    const image = confirmed && chemical.image_url
      ? `<img src="${escapeHtml(chemical.image_url)}" alt="Estructura 2D de ${escapeHtml(item.name)}" loading="lazy">`
      : `<div class="relationship-chemical-thumb-placeholder">${chemical?.needs_confirmation ? "CID por confirmar" : chemical?.lookup_failed ? "Estructura no disponible" : "Consultando PubChem…"}</div>`;
    const formula = confirmed ? (chemical.molecular_formula || "Fórmula no disponible") : "Fórmula pendiente";
    const meta = confirmed
      ? `CID ${escapeHtml(chemical.cid || "—")} · ${escapeHtml(chemical.molecular_weight || "—")} g/mol`
      : chemical?.needs_confirmation
        ? "PubChem requiere confirmar la identidad"
        : chemical?.lookup_failed
          ? "Puedes buscar o confirmar el compuesto"
          : "Identidad química en consulta";
    return `<article class="relationship-chemical-card${normalizeName(selectedRelationshipDye) === key ? " selected" : ""}">
      <div class="relationship-chemical-card-image">${image}</div>
      <div class="relationship-chemical-card-body">
        <strong>${escapeHtml(item.name)}</strong>
        <span class="relationship-chemical-formula">${escapeHtml(formula)}</span>
        <small>${meta}</small>
        <small>${item.article_count} respaldo(s) acumulados en esta visualización</small>
        <div class="relationship-chemical-card-actions">
          <button class="button secondary small" type="button" data-action="select-relationship-chemical" data-dye="${escapeHtml(item.name)}">Ver en gráfico</button>
          ${!confirmed ? `<button class="button secondary small" type="button" data-action="chemical-search" data-dye="${escapeHtml(item.name)}">Buscar CID</button>` : ""}
          ${confirmed && chemical.pubchem_url ? `<a class="button secondary small" href="${escapeHtml(chemical.pubchem_url)}" target="_blank" rel="noopener">PubChem ↗</a>` : ""}
        </div>
      </div>
    </article>`;
  }).join("");

  const controls = candidates.length > RELATIONSHIP_CHEMICALS_PER_PAGE || visibleRelationshipChemicalCount > RELATIONSHIP_CHEMICALS_PER_PAGE
    ? `<div class="relationship-chemical-gallery-controls"><span>Mostrando ${visible.length} de ${candidates.length} colorantes de esta visualización</span><div>${visibleRelationshipChemicalCount > RELATIONSHIP_CHEMICALS_PER_PAGE ? `<button class="button secondary small" type="button" data-action="relationship-chemicals-less">Ver menos</button>` : ""}${visibleRelationshipChemicalCount < candidates.length ? `<button class="button secondary small" type="button" data-action="relationship-chemicals-more">Ver ${Math.min(RELATIONSHIP_CHEMICALS_PER_PAGE, candidates.length-visibleRelationshipChemicalCount)} más</button>` : ""}</div></div>`
    : `<div class="relationship-chemical-gallery-controls"><span>${candidates.length} colorante(s) en esta visualización</span></div>`;

  gallery.innerHTML = `<div class="relationship-chemical-gallery-heading"><div><h3>Identidad química en esta visualización</h3><p>Las estructuras 2D y fórmulas se integran con los colorantes de las relaciones. Selecciona un colorante para resaltar sus conexiones y consultar sus evidencias.</p></div><span class="relationship-chemical-gallery-count">${candidates.length} colorantes</span></div><div class="relationship-chemical-gallery-grid">${cards}</div>${controls}`;

  // Query only the first five visible dyes by default. Additional compounds are
  // queried only after the user chooses "Ver más", avoiding unnecessary requests.
  visible.forEach((item) => {
    const key = normalizeName(item.name);
    if (!dyeChemicalData.has(key) && !relationshipChemicalLookupsStarted.has(key)) {
      relationshipChemicalLookupsStarted.add(key);
      void autoLookupDye(item.name);
    }
  });
}

function selectRelationshipChemical(name) {
  selectedRelationshipDye = String(name || "");
  selectedRelationshipNode = null;
  const data = relationshipData[activeRelationshipType];
  if (activeRelationshipView !== "sankey" && data) {
    const relation = (data.relations || []).find((item) =>
      (String(item.left_label || "").toUpperCase() === "DYE" && normalizeName(item.left) === normalizeName(name)) ||
      (String(item.right_label || "").toUpperCase() === "DYE" && normalizeName(item.right) === normalizeName(name))
    );
    if (relation) {
      const isLeft = String(relation.left_label || "").toUpperCase() === "DYE" && normalizeName(relation.left) === normalizeName(name);
      selectedRelationshipNode = { side: isLeft ? "left" : "right", key: isLeft ? relation.left_key : relation.right_key };
    }
  }
  renderRelationshipMap();
  renderRelationshipChemicalPanel(name);
  if (!dyeChemicalData.has(normalizeName(name))) {
    relationshipChemicalLookupsStarted.add(normalizeName(name));
    void autoLookupDye(name);
  }
}

function renderRelationshipMap() {
  const data = relationshipData[activeRelationshipType];
  if (!data) return;
  const query = normalizeName(relationshipSearchTerm);
  let relations = (data.relations || []).filter((relation) => {
    const searchable = `${relation.left} ${relation.right} ${(relation.left_aliases || []).join(" ")} ${(relation.right_aliases || []).join(" ")}`;
    const matchesSearch = !query || normalizeName(searchable).includes(query);
    const matchesNode = !selectedRelationshipNode ||
      (selectedRelationshipNode.side === "left" && relation.left_key === selectedRelationshipNode.key) ||
      (selectedRelationshipNode.side === "right" && relation.right_key === selectedRelationshipNode.key);
    return matchesSearch && matchesNode;
  });
  $("relationshipLabel").textContent = `${data.total} asociaciones · ${data.evidence_count || data.mentions} evidencias · ${data.article_count || 0} artículos`;
  $("relationshipSummary").textContent = `${relations.length} de ${data.total} asociaciones visibles`;
  const diagnostic = data.diagnostics?.message || "Las asociaciones conservan la evidencia textual y el PMID.";
  $("relationshipDiagnostic").textContent = diagnostic;
  const graph = $("relationshipGraph");
  renderRelationshipChemicalGallery();
  const dyeRelationActive = ["dye-organism", "dye-enzyme", "dye-percentage"].includes(activeRelationshipType);
  if (!dyeRelationActive && activeRelationshipView !== "sankey") selectedRelationshipDye = "";
  const viewNote = $("relationshipViewNote");

  if (activeRelationshipView === "sankey") {
    viewNote.textContent = "Rutas ORGANISMO → ENZIMA → COLORANTE corroboradas por las tres relaciones por pares, un PMID común y evidencia en un intervalo máximo de dos oraciones. Selecciona un colorante para consultar su estructura y fórmula de PubChem.";
    const paths = (pathwayData?.paths || []).filter((p) =>
      (!query || normalizeName(`${p.organism} ${p.enzyme} ${p.dye}`).includes(query)) &&
      (!selectedRelationshipDye || normalizeName(p.dye) === normalizeName(selectedRelationshipDye))
    );
    if (!paths.length) {
      graph.className = "network-graph empty-state";
      graph.textContent = pathwayData ? "No se encontraron rutas completas con evidencia de las tres relaciones por pares. Las relaciones individuales siguen disponibles en las otras visualizaciones." : "Cargando rutas…";
      $("relationshipList").innerHTML = "";
      if (selectedRelationshipDye) renderRelationshipChemicalPanel(selectedRelationshipDye);
      else hideRelationshipChemicalPanel();
      return;
    }
    const visible = paths.slice(0, 28);
    const organisms = [...new Set(visible.map((p) => p.organism))];
    const enzymes = [...new Set(visible.map((p) => p.enzyme))];
    const dyes = [...new Set(visible.map((p) => p.dye))];
    const H = Math.max(260, Math.max(organisms.length, enzymes.length, dyes.length) * 54 + 70);
    const yMap = (items) => new Map(items.map((name, i) => [name, 48 + i * ((H - 90) / Math.max(1, items.length - 1))]));
    const oy = yMap(organisms), ey = yMap(enzymes), dy = yMap(dyes);
    const pathsSvg = visible.map((p) => {
      const w = 1.8 + Math.sqrt(Number(p.article_count || 1)) * 2.2;
      return `<path class="sankey-link" stroke-width="${w}" d="M 245 ${oy.get(p.organism)} C 330 ${oy.get(p.organism)}, 350 ${ey.get(p.enzyme)}, 440 ${ey.get(p.enzyme)}"><title>${escapeHtml(p.organism)} → ${escapeHtml(p.enzyme)} · ${p.article_count} artículo(s)</title></path>
      <path class="sankey-link" stroke-width="${w}" d="M 630 ${ey.get(p.enzyme)} C 690 ${ey.get(p.enzyme)}, 720 ${dy.get(p.dye)}, 770 ${dy.get(p.dye)}"><title>${escapeHtml(p.enzyme)} → ${escapeHtml(p.dye)} · ${p.article_count} artículo(s)</title></path>`;
    }).join("");
    const nodes = (items, ys, x, cls) => items.map((name) => {
      const chemical = cls === "dye" ? dyeChemicalData.get(normalizeName(name)) : null;
      const confirmed = chemical && !chemical.needs_confirmation && !chemical.lookup_failed;
      const formula = confirmed ? (chemical.molecular_formula || "") : "";
      const image = confirmed && chemical.image_url
        ? `<image href="${escapeHtml(chemical.image_url)}" x="${x+178}" y="${ys.get(name)-16}" width="34" height="34" preserveAspectRatio="xMidYMid meet" class="chemical-node-image"/>`
        : "";
      const label = String(name).slice(0, cls === "dye" ? 21 : 27);
      const title = cls === "dye" ? `${name}${formula ? ` · ${formula}` : ""}${chemical?.cid ? ` · CID ${chemical.cid}` : ""}` : name;
      const width = cls === "dye" ? 220 : 190;
      return `<g ${cls === "dye" ? `class="sankey-dye-node" data-dye-name="${escapeHtml(name)}" tabindex="0" role="button"` : ""}><title>${escapeHtml(title)}</title><rect class="sankey-node ${cls}" x="${x}" y="${ys.get(name)-19}" width="${width}" height="38" rx="8"/><text class="chart-axis-label" x="${x+8}" y="${ys.get(name)-2}">${escapeHtml(label)}</text>${formula ? `<text class="chemical-formula-node" x="${x+8}" y="${ys.get(name)+12}">${escapeHtml(formula.slice(0,22))}</text>` : ""}${image}</g>`;
    }).join("");
    graph.className = "network-graph";
    graph.innerHTML = `<svg viewBox="0 0 1010 ${H}" role="img" aria-label="Diagrama Sankey organismo enzima colorante con identidad química"><text class="network-column-label" x="35" y="22">ORGANISMOS</text><text class="network-column-label" x="440" y="22">ENZIMAS</text><text class="network-column-label" x="770" y="22">COLORANTES · FÓRMULA Y ESTRUCTURA 2D</text>${pathsSvg}${nodes(organisms,oy,35,"organism")}${nodes(enzymes,ey,440,"enzyme")}${nodes(dyes,dy,770,"dye")}</svg>`;
    if (selectedRelationshipDye) renderRelationshipChemicalPanel(selectedRelationshipDye);
    $("relationshipList").innerHTML = visible.slice(0, 20).map((p) => `<article class="relationship-item"><div class="relationship-item-heading"><strong>${escapeHtml(p.organism)} → ${escapeHtml(p.enzyme)} → ${escapeHtml(p.dye)}</strong><span class="relationship-count">${p.article_count} art.</span></div><details><summary>Consultar evidencia (${p.records.length})</summary>${p.records.slice(0,5).map((r) => `<div class="relationship-evidence"><blockquote>${escapeHtml(r.sentence)}</blockquote><small><a href="https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(r.pmid)}/" target="_blank" rel="noopener">PMID ${escapeHtml(r.pmid)} ↗</a> · ${escapeHtml(r.method)}</small></div>`).join("")}</details></article>`).join("");
    $("relationshipSummary").textContent = `${paths.length} rutas candidatas · ${visible.length} visibles`;
    return;
  }

  if (!relations.length) {
    graph.className = "network-graph empty-state";
    graph.textContent = data.total ? "No hay asociaciones que coincidan con el filtro seleccionado." : (diagnostic || "No se encontraron relaciones para esta búsqueda.");
    $("relationshipList").innerHTML = "";
    return;
  }
  const leftFrequency = new Map(), rightFrequency = new Map();
  relations.forEach((r) => {
    const weight = Number(r.article_count || 0);
    leftFrequency.set(r.left_key, (leftFrequency.get(r.left_key) || 0) + weight);
    rightFrequency.set(r.right_key, (rightFrequency.get(r.right_key) || 0) + weight);
  });
  const leftNodes = [...leftFrequency.entries()].sort((a,b)=>b[1]-a[1]).slice(0,20).map(([k])=>k);
  const rightNodes = [...rightFrequency.entries()].sort((a,b)=>b[1]-a[1]).slice(0,20).map(([k])=>k);
  const leftSet = new Set(leftNodes), rightSet = new Set(rightNodes);
  const visibleEdges = relations.filter((r)=>leftSet.has(r.left_key)&&rightSet.has(r.right_key)).slice(0,100);
  const leftNames = new Map(relations.map((r)=>[r.left_key,r.left]));
  const rightNames = new Map(relations.map((r)=>[r.right_key,r.right]));
  const top = 62, rowGap = 54;
  const height = Math.max(190,Math.max(leftNodes.length,rightNodes.length)*rowGap+70);
  const leftY = new Map(leftNodes.map((k,i)=>[k,top+i*rowGap]));
  const rightY = new Map(rightNodes.map((k,i)=>[k,top+i*rowGap]));
  let markup = "";
  if (activeRelationshipView === "network") {
    viewNote.textContent = "Red bipartita ponderada: el grosor y el número del enlace representan artículos únicos. Al pasar el cursor verás también las oraciones de evidencia. Se muestran hasta 20 nodos por lado y 100 conexiones; usa el filtro para explorar el resto.";
    const edges = visibleEdges.map((r)=>{
      const y1=leftY.get(r.left_key), y2=rightY.get(r.right_key), mid=(y1+y2)/2;
      const evidence=Number(r.evidence_count||r.mentions||1), articles=Number(r.article_count||1);
      const width=1.2+Math.sqrt(articles)*1.65;
      return `<g><line class="network-edge" style="stroke-width:${width}" x1="355" y1="${y1}" x2="645" y2="${y2}"><title>${escapeHtml(r.left)} — ${escapeHtml(r.right)} · ${articles} artículo(s) único(s) · ${evidence} evidencia(s)</title></line><text class="network-edge-label" x="500" y="${mid-5}" text-anchor="middle">${articles}</text></g>`;
    }).join("");
    const nodeMarkup=(keys,ys,side,names,cls)=>keys.map((key)=>{
      const active=selectedRelationshipNode?.side===side&&selectedRelationshipNode?.key===key;
      const x=side==="left"?18:645;
      const name = String(names.get(key)||"");
      const isDye = (side === "left" && String(data.left_title||"").includes("COLORANTES")) || (side === "right" && String(data.right_title||"").includes("COLORANTES"));
      const chemical = isDye ? dyeChemicalData.get(normalizeName(name)) : null;
      const confirmed = chemical && !chemical.needs_confirmation && !chemical.lookup_failed;
      const formula = confirmed ? (chemical.molecular_formula || "") : "";
      const image = confirmed && chemical.image_url
        ? `<image href="${escapeHtml(chemical.image_url)}" x="${x+284}" y="${ys.get(key)-21}" width="42" height="42" preserveAspectRatio="xMidYMid meet" class="chemical-node-image"/>`
        : "";
      const title = isDye ? `${name}${formula ? ` · ${formula}` : ""}${chemical?.cid ? ` · CID ${chemical.cid}` : ""}` : name;
      return `<g class="network-node ${cls}${active?" selected":""}" data-node-side="${side}" data-node-value="${escapeHtml(key)}" data-node-name="${escapeHtml(name)}" data-is-dye="${isDye?"1":"0"}" tabindex="0" role="button"><title>${escapeHtml(title)}</title><rect x="${x}" y="${ys.get(key)-24}" width="337" height="48" rx="9"></rect><text class="network-node-text" x="${x+14}" y="${ys.get(key)+(formula? -4:5)}">${escapeHtml(name.slice(0, image ? 31 : 42))}</text>${formula?`<text class="chemical-formula-node" x="${x+14}" y="${ys.get(key)+14}">${escapeHtml(formula.slice(0,30))}</text>`:""}${image}</g>`;
    }).join("");
    markup=`<svg viewBox="0 0 1000 ${height}" role="img" aria-label="Red bipartita ponderada"><text class="network-column-label" x="18" y="25">${escapeHtml(data.left_title)}</text><text class="network-column-label" x="645" y="25">${escapeHtml(data.right_title)}</text>${edges}${nodeMarkup(leftNodes,leftY,"left",leftNames,"network-node-left")}${nodeMarkup(rightNodes,rightY,"right",rightNames,"network-node-right")}</svg>`;
  } else if (activeRelationshipView === "heatmap") {
    viewNote.textContent = "Mapa de calor: el número y la intensidad de cada celda representan artículos únicos que respaldan la asociación. Al pasar el cursor verás también el número de oraciones de evidencia.";
    const cellW=42, cellH=34, leftW=210, topH=110;
    const W=leftW+rightNodes.length*cellW+20, H=topH+leftNodes.length*cellH+20;
    const cellData=new Map(visibleEdges.map(r=>[`${r.left_key}|${r.right_key}`,{
      evidence:Number(r.evidence_count||r.mentions||0), articles:Number(r.article_count||0)
    }]));
    const max=Math.max(1,...visibleEdges.map(r=>Number(r.article_count||0)));
    const rightIsDye = String(data.right_label || "").toUpperCase() === "DYE";
    const leftIsDye = String(data.left_label || "").toUpperCase() === "DYE";
    const xLabels=rightNodes.map((key,i)=>{const name=String(rightNames.get(key)||"");const chemical=rightIsDye?dyeChemicalData.get(normalizeName(name)):null;const formula=chemical&&!chemical.needs_confirmation&&!chemical.lookup_failed?chemical.molecular_formula||"":"";const label=formula?`${name} · ${formula}`:name;return `<text class="chart-axis-label" transform="translate(${leftW+i*cellW+17},${topH-8}) rotate(-55)" text-anchor="start"><title>${escapeHtml(label)}${chemical?.cid?` · CID ${escapeHtml(chemical.cid)}`:""}</title>${escapeHtml(label.slice(0,24))}</text>`}).join("");
    const yLabels=leftNodes.map((key,i)=>{const name=String(leftNames.get(key)||"");const chemical=leftIsDye?dyeChemicalData.get(normalizeName(name)):null;const formula=chemical&&!chemical.needs_confirmation&&!chemical.lookup_failed?chemical.molecular_formula||"":"";const label=formula?`${name} · ${formula}`:name;return `<text class="chart-axis-label" x="${leftW-10}" y="${topH+i*cellH+21}" text-anchor="end"><title>${escapeHtml(label)}${chemical?.cid?` · CID ${escapeHtml(chemical.cid)}`:""}</title>${escapeHtml(label.slice(0,28))}</text>`}).join("");
    const cells=leftNodes.map((lk,i)=>rightNodes.map((rk,k)=>{const item=cellData.get(`${lk}|${rk}`)||{evidence:0,articles:0};const count=item.articles;const alpha=count?(.12+.78*count/max):.035;return `<rect class="heatmap-cell" x="${leftW+k*cellW}" y="${topH+i*cellH}" width="${cellW-3}" height="${cellH-3}" rx="4" fill="rgba(19,127,131,${alpha})"><title>${escapeHtml(leftNames.get(lk))} × ${escapeHtml(rightNames.get(rk))}: ${item.articles} artículo(s) único(s) · ${item.evidence} oración(es) de evidencia</title></rect>${count?`<text class="chart-value-label" x="${leftW+k*cellW+18}" y="${topH+i*cellH+20}" text-anchor="middle">${count}</text>`:""}`}).join("")).join("");
    markup=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Mapa de calor de relaciones">${xLabels}${yLabels}${cells}</svg>`;
  } else {
    viewNote.textContent = "Barras: compara cuántos artículos únicos respaldan cada asociación. El detalle conserva también el número de oraciones de evidencia.";
    const topRelations=relations.slice(0,25), labelW=330, barW=520, rowH=30;
    const max=Math.max(1,...topRelations.map(r=>Number(r.article_count||0)));
    const H=topRelations.length*rowH+35;
    const bars=topRelations.map((r,i)=>{const y=22+i*rowH,evidence=Number(r.evidence_count||r.mentions||0),articles=Number(r.article_count||0),w=barW*articles/max;const leftChem=String(r.left_label||"").toUpperCase()==="DYE"?dyeChemicalData.get(normalizeName(r.left)):null;const rightChem=String(r.right_label||"").toUpperCase()==="DYE"?dyeChemicalData.get(normalizeName(r.right)):null;const leftLabel=leftChem&&!leftChem.needs_confirmation&&!leftChem.lookup_failed&&leftChem.molecular_formula?`${r.left} (${leftChem.molecular_formula})`:r.left;const rightLabel=rightChem&&!rightChem.needs_confirmation&&!rightChem.lookup_failed&&rightChem.molecular_formula?`${r.right} (${rightChem.molecular_formula})`:r.right;return `<text class="chart-axis-label" x="0" y="${y+14}"><title>${escapeHtml(`${leftLabel} → ${rightLabel}`)}</title>${escapeHtml(`${leftLabel} → ${rightLabel}`.slice(0,58))}</text><rect x="${labelW}" y="${y}" width="${Math.max(2,w)}" height="17" rx="4" fill="#16858a"><title>${articles} artículos únicos · ${evidence} evidencias</title></rect><text class="chart-value-label" x="${labelW+w+8}" y="${y+13}">${articles}</text>`}).join("");
    markup=`<svg viewBox="0 0 ${labelW+barW+70} ${H}" role="img" aria-label="Barras de frecuencia por artículos">${bars}</svg>`;
  }
  graph.className="network-graph";
  graph.innerHTML=markup;
  if (selectedRelationshipDye) renderRelationshipChemicalPanel(selectedRelationshipDye);
  else hideRelationshipChemicalPanel();

  const cards = relations.slice(0,visibleRelationshipCount).map((relation)=>{
    const records=relation.records||[];
    const aliases = [
      ...(relation.left_aliases || []).map((alias) => `${alias} → ${relation.left}`),
      ...(relation.right_aliases || []).map((alias) => `${alias} → ${relation.right}`)
    ];
    const aliasMarkup = aliases.length
      ? `<small class="relationship-alias-note">Abreviaciones unificadas: ${escapeHtml([...new Set(aliases)].join("; "))}</small>`
      : "";
    const evidenceMarkup=records.slice(0,6).map((record)=>{
      const pmid=String(record.pmid||""), sentence=record.sentence||record.evidence||"Sin evidencia textual disponible.";
      const reviewControls=activeRelationshipType==="dye-percentage"&&record.id?`<div class="relationship-review-actions"><span class="review-status" id="status-${record.id}">${escapeHtml(record.status||"PROVISIONAL")}</span><button class="button tiny accept" data-action="review" data-id="${record.id}" data-decision="ACCEPT">Aceptar</button><button class="button tiny reject" data-action="review" data-id="${record.id}" data-decision="REJECT">Rechazar</button><button class="button tiny uncertain" data-action="review" data-id="${record.id}" data-decision="UNCERTAIN">Incierta</button></div>`:"";
      return `<div class="relationship-evidence"><blockquote>${escapeHtml(sentence)}</blockquote><small>${pmid?`<a href="https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(pmid)}/" target="_blank" rel="noopener">PMID ${escapeHtml(pmid)} ↗</a>`:"PMID no disponible"} · ${escapeHtml(record.year||"Año no indicado")} · oración ${escapeHtml(record.sentence_number||"—")} · ${escapeHtml(record.method||"")}</small>${reviewControls}</div>`;
    }).join("");
    return `<article class="relationship-item"><div class="relationship-item-heading"><strong>${escapeHtml(relation.left)} <span>→</span> ${escapeHtml(relation.right)}</strong><span class="relationship-count">${relation.article_count} art. · ${relation.evidence_count||relation.mentions} evid.</span></div><small>${escapeHtml(relation.left_label)} → ${escapeHtml(relation.right_label)}</small>${aliasMarkup}<details><summary>Consultar evidencia científica (${records.length})</summary>${evidenceMarkup||"<p>Sin evidencia textual adicional.</p>"}${records.length>6?"<small>Se muestran 6 evidencias. El CSV incluye todas.</small>":""}</details></article>`;
  }).join("");
  const pagination = relations.length > 35 ? `<div class="relationship-pagination"><span>Mostrando ${Math.min(visibleRelationshipCount, relations.length)} de ${relations.length} asociaciones</span><div>${visibleRelationshipCount > 35 ? `<button class="button secondary small" type="button" data-action="relationship-less">Ver menos</button>` : ""}${visibleRelationshipCount < relations.length ? `<button class="button secondary small" type="button" data-action="relationship-more">Ver ${Math.min(35, relations.length-visibleRelationshipCount)} más</button>` : ""}</div></div>` : "";
  $("relationshipList").innerHTML=cards+pagination;
}

async function loadDyes() {
  const data = await api(`/api/jobs/${jobId}/dyes`);
  const unique = new Map();
  for (const dye of (data.dyes || [])) {
    const key = normalizeName(dye.name);
    if (!key) continue;
    if (!unique.has(key)) unique.set(key, { ...dye, pmids: new Set(dye.pmids || []), aliases: new Set(dye.aliases || []), organisms: new Map() });
    const item = unique.get(key);
    item.mentions = Math.max(Number(item.mentions || 0), Number(dye.mentions || 0));
    (dye.pmids || []).forEach((pmid) => item.pmids.add(String(pmid)));
    (dye.aliases || []).forEach((alias) => item.aliases.add(String(alias)));
    (dye.organisms || []).forEach((organism) => {
      const organismKey = `${organism.label || "ORGANISM"}:${normalizeName(organism.name)}`;
      if (!item.organisms.has(organismKey)) item.organisms.set(organismKey, { ...organism, pmids: new Set(organism.pmids || []) });
      const target = item.organisms.get(organismKey);
      target.mentions = Math.max(Number(target.mentions || 0), Number(organism.mentions || 0));
      target.article_count = Math.max(Number(target.article_count || 0), Number(organism.article_count || 0));
      (organism.pmids || []).forEach((pmid) => target.pmids.add(String(pmid)));
    });
    if (dye.chemical) dyeChemicalData.set(key, dye.chemical);
  }
  dyeCatalog = [...unique.values()].sort((a, b) => Number(b.mentions) - Number(a.mentions) || a.name.localeCompare(b.name));
  visibleDyeCount = DYES_PER_PAGE;
  renderDyeCards();
  return data;
}

function renderDyeCards() {
  const dyes = dyeCatalog.slice(0, visibleDyeCount);
  $("dyeCount").textContent = `${dyeCatalog.length} colorantes únicos`;
  if (!dyeCatalog.length) {
    $("dyeList").className = "dye-list empty-state";
    $("dyeList").innerHTML = "No se detectaron entidades con etiqueta DYE en estos abstracts.";
    return;
  }
  const cards = dyes.map((dye) => {
    const organisms = [...dye.organisms.values()];
    const aliases = [...dye.aliases].filter((alias) => normalizeName(alias) !== normalizeName(dye.name));
    const chemical = dyeChemicalData.get(normalizeName(dye.name));
    return `<article class="dye-card" data-dye="${escapeHtml(dye.name)}">
      <div class="dye-card-main"><div class="dye-symbol">DYE</div><div><strong>${escapeHtml(dye.name)}</strong><small>${Number(dye.mentions || 0)} mención(es) · ${dye.pmids.size} PMID únicos</small></div></div>
      ${aliases.length ? `<small class="relationship-alias-note">Abreviaciones y variantes agrupadas: ${escapeHtml(aliases.join(", "))}</small>` : ""}
      <div class="organism-associations"><strong>Organismos asociados en los abstracts</strong><div>${organisms.length ? organisms.slice(0,8).map((org) => `<span class="organism-chip">${escapeHtml(org.name)} · ${Number(org.article_count || 0)} art.</span>`).join("") : `<small>No se encontró una asociación candidata para este colorante.</small>`}</div></div>
      <div class="pubchem-results" id="${pubchemElementId(dye.name)}">${chemical ? (chemical.needs_confirmation ? renderPubChemChoices(dye.name, chemical.matches || [], chemical.message || "") : renderDyeChemicalPreview(chemical)) : `<div class="inline-loading">Consultando identidad química en PubChem…</div>`}</div>
      <div class="dye-card-actions"><button class="button secondary small" data-action="pubchem-search" data-dye="${escapeHtml(dye.name)}">Buscar/cambiar compuesto</button><button class="button secondary small" data-action="show-dye-in-relations" data-dye="${escapeHtml(dye.name)}">Ver en relaciones</button></div>
    </article>`;
  }).join("");
  const controls = dyeCatalog.length > DYES_PER_PAGE || visibleDyeCount > DYES_PER_PAGE
    ? `<div class="dye-list-controls"><span>Mostrando ${dyes.length} de ${dyeCatalog.length} colorantes únicos</span><div class="dye-list-control-buttons">${visibleDyeCount > DYES_PER_PAGE ? `<button class="button secondary small" data-action="dyes-less">Ver menos</button>` : ""}${visibleDyeCount < dyeCatalog.length ? `<button class="button secondary small" data-action="dyes-more">Ver ${Math.min(DYES_PER_PAGE,dyeCatalog.length-visibleDyeCount)} más</button>` : ""}</div></div>`
    : `<div class="dye-list-controls"><span>${dyeCatalog.length} colorantes únicos</span></div>`;
  $("dyeList").className = "dye-list";
  $("dyeList").innerHTML = cards + controls;
  // Only visible cards trigger PubChem requests. Exact unique matches are selected
  // automatically; ambiguous identities still require a human CID choice.
  void (async () => {
    for (const dye of dyes) {
      if (!dyeChemicalData.has(normalizeName(dye.name))) await autoLookupDye(dye.name);
    }
  })();
}

function pubchemElementId(name) {
  return `pubchem-${encodeURIComponent(name).replace(/%/g, "_")}`;
}

function renderDyeChemicalPreview(compound) {
  if (!compound) return "";
  return `<div class="dye-chemical-preview"><img src="${escapeHtml(compound.image_url || "")}" alt="Estructura 2D de ${escapeHtml(compound.title || compound.query || "colorante")}" loading="lazy"><div><strong>${escapeHtml(compound.title || compound.query || "Compuesto PubChem")}</strong><small>Fórmula: <b>${escapeHtml(compound.molecular_formula || "No disponible")}</b></small><small>Peso molecular: ${escapeHtml(compound.molecular_weight || "No disponible")} · CID ${escapeHtml(compound.cid || "—")}</small><small>Coincidencia exacta de nombre/sinónimo</small><small><a href="${escapeHtml(compound.pubchem_url || "#")}" target="_blank" rel="noopener">Consultar PubChem ↗</a></small></div></div>`;
}

async function autoLookupDye(name) {
  const key = normalizeName(name);
  if (dyeChemicalData.has(key)) return dyeChemicalData.get(key);
  if (dyeAutoLookupPromises.has(key)) return dyeAutoLookupPromises.get(key);
  const request = (async () => {
    try {
      const data = await api(`/api/jobs/${jobId}/pubchem/auto`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name })
      });
      if (data.selected) dyeChemicalData.set(key, data.selected);
      else dyeChemicalData.set(key, { needs_confirmation: true, matches: data.matches || [], message: data.message || "Identidad química pendiente." });
      const card = [...document.querySelectorAll(".dye-card")].find((item) => normalizeName(item.dataset.dye) === key);
      if (card) {
        const target = card.querySelector(".pubchem-results");
        target.innerHTML = data.selected ? renderDyeChemicalPreview(data.selected) : renderPubChemChoices(name, data.matches || [], data.message || "");
      }
      if (normalizeName(selectedRelationshipDye) === key) renderRelationshipChemicalPanel(name);
      renderRelationshipMap();
      return data.selected || null;
    } catch (error) {
      dyeChemicalData.set(key, { lookup_failed: true, message: error.message || "No fue posible consultar PubChem." });
      const card = [...document.querySelectorAll(".dye-card")].find((item) => normalizeName(item.dataset.dye) === key);
      if (card) card.querySelector(".pubchem-results").innerHTML = `<div class="pubchem-empty">No se pudo consultar PubChem automáticamente. Usa «Buscar/cambiar compuesto». ${escapeHtml(error.message)}</div>`;
      renderRelationshipMap();
      return null;
    } finally {
      dyeAutoLookupPromises.delete(key);
    }
  })();
  dyeAutoLookupPromises.set(key, request);
  return request;
}

function renderPubChemChoices(name, matches, message) {
  if (!matches.length) return `<div class="pubchem-empty">${escapeHtml(message || "No se encontró una coincidencia automática.")}</div>`;
  return `<div class="match-note">${escapeHtml(message || "Selecciona el compuesto correcto.")}</div>${matches.map((match) => `<div class="compound-match"><div><strong>${escapeHtml(match.title)}</strong><small>CID ${match.cid} · ${escapeHtml(match.molecular_formula || "Fórmula no disponible")}</small></div><button class="button tiny" data-action="pubchem-select" data-dye="${escapeHtml(name)}" data-cid="${match.cid}">Seleccionar CID</button></div>`).join("")}`;
}

function pubchemTarget(name) {
  const encoded = encodeURIComponent(name).replace(/%/g, "_");
  return document.getElementById(`pubchem-${encoded}`);
}

async function lookupDye(name, target) {
  target = target || pubchemTarget(name);
  if (!target) return;
  target.innerHTML = `<div class="inline-loading">Consultando PubChem para “${escapeHtml(name)}”…</div>`;
  try {
    const data = await api(`/api/jobs/${jobId}/pubchem/search`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name })
    });
    dyeChemicalData.set(normalizeName(name), { needs_confirmation: true, matches: data.matches || [], message: data.message || "" });
    target.innerHTML = renderPubChemChoices(name, data.matches || [], data.message || "");
    if (normalizeName(selectedRelationshipDye) === normalizeName(name)) renderRelationshipChemicalPanel(name);
    renderRelationshipMap();
  } catch (error) {
    target.innerHTML = `<div class="pubchem-empty error">${escapeHtml(error.message)}</div>`;
  }
}

async function selectPubChem(name, cid, button) {
  const target = pubchemTarget(name) || [...document.querySelectorAll(".dye-card")].find((item) => normalizeName(item.dataset.dye) === normalizeName(name))?.querySelector(".pubchem-results");
  if (button) button.disabled = true;
  try {
    const data = await api(`/api/jobs/${jobId}/pubchem/select`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, cid: Number(cid) })
    });
    const compound = data.selected;
    dyeChemicalData.set(normalizeName(name), compound);
    if (target) target.innerHTML = renderDyeChemicalPreview(compound);
    const card = [...document.querySelectorAll(".dye-card")].find((item) => normalizeName(item.dataset.dye) === normalizeName(name));
    if (card) card.querySelector(".pubchem-results").innerHTML = renderDyeChemicalPreview(compound);
    if (normalizeName(selectedRelationshipDye) === normalizeName(name)) renderRelationshipChemicalPanel(name);
    renderRelationshipMap();
    showMessage(`Identidad química guardada para ${name} (CID ${compound.cid}).`);
  } catch (error) {
    showMessage(error.message, true);
    if (button) button.disabled = false;
  }
}

function hideRelationshipChemicalPanel() {
  const panel = $("relationshipChemicalPanel");
  if (!panel) return;
  panel.hidden = true;
  panel.innerHTML = "";
}

function renderRelationshipChemicalPanel(name) {
  const panel = $("relationshipChemicalPanel");
  if (!panel || !name) return hideRelationshipChemicalPanel();
  panel.hidden = false;
  const chemical = dyeChemicalData.get(normalizeName(name));
  if (!chemical || chemical.needs_confirmation || chemical.lookup_failed) {
    const matches = chemical?.matches || [];
    panel.innerHTML = `<div class="relationship-chemical-content"><h4>${escapeHtml(name)} · identidad química</h4><p>${escapeHtml(chemical?.message || "Consultando PubChem. Si no hay coincidencia exacta, será necesaria una selección del CID.")}</p><div class="relationship-chemical-actions"><button class="button secondary small" data-action="chemical-search" data-dye="${escapeHtml(name)}">Buscar en PubChem</button></div>${matches.length ? renderPubChemChoices(name,matches,chemical.message) : ""}</div>`;
    return;
  }
  const related = [];
  for (const map of Object.values(relationshipData)) {
    for (const relation of map?.relations || []) {
      if (normalizeName(relation.left) === normalizeName(name) && relation.left_label === "DYE") related.push(`${relation.right} · ${relation.article_count} art.`);
      else if (normalizeName(relation.right) === normalizeName(name) && relation.right_label === "DYE") related.push(`${relation.left} · ${relation.article_count} art.`);
    }
  }
  const paths = (pathwayData?.paths || []).filter((item) => normalizeName(item.dye) === normalizeName(name));
  paths.forEach((item) => related.push(`${item.organism} → ${item.enzyme} · ${item.article_count} art.`));
  const uniqueRelated = [...new Set(related)].slice(0,12);
  panel.innerHTML = `<div class="relationship-chemical-structure"><img src="${escapeHtml(chemical.image_url || "")}" alt="Estructura química 2D de ${escapeHtml(name)}" loading="lazy"></div><div class="relationship-chemical-content"><h4>${escapeHtml(name)} · estructura química asociada</h4><div class="relationship-chemical-meta"><span>Fórmula molecular <b>${escapeHtml(chemical.molecular_formula || "No disponible")}</b></span><span>Peso molecular <b>${escapeHtml(chemical.molecular_weight || "No disponible")}</b></span><span>CID <b>${escapeHtml(chemical.cid || "—")}</b></span></div><p>Coincidencia exacta de nombre/sinónimo en PubChem. La identidad debe contrastarse con el contexto del artículo.</p><p><strong>Relaciones documentadas:</strong> ${uniqueRelated.length ? uniqueRelated.map(escapeHtml).join(" · ") : "Consulta los enlaces y evidencias del mapa."}</p><div class="relationship-chemical-actions"><a class="button secondary small" href="${escapeHtml(chemical.pubchem_url || "#")}" target="_blank" rel="noopener">Abrir ficha PubChem ↗</a><button class="button secondary small" data-action="chemical-search" data-dye="${escapeHtml(name)}">Cambiar compuesto</button></div></div>`;
}

async function reviewRelation(id, decision) {
  try {
    const data = await api(`/api/jobs/${jobId}/relations/${id}/${decision}`, { method: "POST" });
    const status = $(`status-${id}`);
    if (status) status.textContent = data.status;
    const card = document.querySelector(`[data-id="${id}"][data-decision="${decision}"]`)?.closest(".relationship-item");
    if (card) card.classList.add("reviewed");
  } catch (error) {
    showMessage(error.message, true);
  }
}

function clearRelationshipFilter() {
  selectedRelationshipNode = null;
  visibleRelationshipCount = 35;
  relationshipSearchTerm = "";
  $("relationshipSearch").value = "";
  renderRelationshipMap();
}

document.addEventListener("click", (event) => {
  const sankeyDyeNode = event.target.closest("[data-dye-name]");
  if (sankeyDyeNode && jobId) {
    const nextDye = sankeyDyeNode.dataset.dyeName || "";
    selectedRelationshipDye = normalizeName(selectedRelationshipDye) === normalizeName(nextDye) ? "" : nextDye;
    renderRelationshipMap();
    if (selectedRelationshipDye && !dyeChemicalData.has(normalizeName(selectedRelationshipDye))) autoLookupDye(selectedRelationshipDye);
    return;
  }
  const node = event.target.closest("[data-node-side]");
  if (node && jobId) {
    const next = { side: node.dataset.nodeSide, key: node.dataset.nodeValue };
    const isSame = selectedRelationshipNode?.side === next.side && selectedRelationshipNode?.key === next.key;
    selectedRelationshipNode = isSame ? null : next;
    if (node.dataset.isDye === "1") {
      selectedRelationshipDye = isSame ? "" : (node.dataset.nodeName || "");
      if (selectedRelationshipDye && !dyeChemicalData.has(normalizeName(selectedRelationshipDye))) autoLookupDye(selectedRelationshipDye);
    } else { selectedRelationshipDye = ""; }
    renderRelationshipMap();
    return;
  }
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const action = button.dataset.action;
  if (action === "review" && jobId) {
    reviewRelation(Number(button.dataset.id), button.dataset.decision);
  } else if (action === "articles-more") {
    visibleArticleCount = Math.min(downloadedArticles.length, visibleArticleCount + ARTICLES_PER_PAGE);
    renderArticles();
  } else if (action === "articles-less") {
    visibleArticleCount = ARTICLES_PER_PAGE;
    renderArticles();
  } else if (action === "pubchem-search" && jobId) {
    const card = button.closest(".dye-card");
    lookupDye(button.dataset.dye, card.querySelector(".pubchem-results"));
  } else if (action === "pubchem-select" && jobId) {
    selectPubChem(button.dataset.dye, Number(button.dataset.cid), button);
  } else if (action === "dyes-more") {
    visibleDyeCount = Math.min(dyeCatalog.length, visibleDyeCount + DYES_PER_PAGE);
    renderDyeCards();
  } else if (action === "dyes-less") {
    visibleDyeCount = DYES_PER_PAGE;
    renderDyeCards();
  } else if (action === "show-dye-in-relations" && jobId) {
    selectedRelationshipDye = button.dataset.dye || "";
    activeRelationshipType = "dye-organism";
    loadRelationshipMap("dye-organism").then(() => {
      selectedRelationshipNode = { side: "left", key: normalizeName(selectedRelationshipDye) };
      renderRelationshipMap();
      renderRelationshipChemicalPanel(selectedRelationshipDye);
      $("relationships-section").scrollIntoView({ behavior: "smooth", block: "start" });
      if (!dyeChemicalData.has(normalizeName(selectedRelationshipDye))) autoLookupDye(selectedRelationshipDye);
    }).catch((error) => showMessage(error.message, true));
  } else if (action === "chemical-search" && jobId) {
    selectedRelationshipDye = button.dataset.dye || "";
    selectedRelationshipNode = null;
    renderRelationshipMap();
    const chemicalPanel = $("relationshipChemicalPanel");
    chemicalPanel.hidden = false;
    lookupDye(selectedRelationshipDye, chemicalPanel);
  } else if (action === "relationship-type" && jobId) {
    loadRelationshipMap(button.dataset.type).catch((error) => showMessage(error.message, true));
  } else if (action === "relationship-more") {
    visibleRelationshipCount += 35;
    renderRelationshipMap();
  } else if (action === "relationship-less") {
    visibleRelationshipCount = 35;
    renderRelationshipMap();
  } else if (action === "relationship-chemicals-more") {
    visibleRelationshipChemicalCount += RELATIONSHIP_CHEMICALS_PER_PAGE;
    renderRelationshipMap();
  } else if (action === "relationship-chemicals-less") {
    visibleRelationshipChemicalCount = RELATIONSHIP_CHEMICALS_PER_PAGE;
    renderRelationshipMap();
  } else if (action === "select-relationship-chemical" && jobId) {
    selectRelationshipChemical(button.dataset.dye || "");
  } else if (action === "relationship-view" && jobId) {
    setRelationshipView(button.dataset.view);
  } else if (action === "clear-relationship-filter") {
    clearRelationshipFilter();
  }
});

document.addEventListener("keydown", (event) => {
  const dyeNode = event.target.closest?.("[data-dye-name]");
  if (dyeNode && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    dyeNode.click();
    return;
  }
  const node = event.target.closest?.("[data-node-side]");
  if (node && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    node.click();
  }
});

$("relationshipSearch").addEventListener("input", (event) => {
  relationshipSearchTerm = event.target.value;
  selectedRelationshipNode = null;
  visibleRelationshipCount = 35;
  renderRelationshipMap();
});

$("entityArticleSearch").addEventListener("input", (event) => {
  entityArticleSearchTerm = event.target.value;
  visibleArticleCount = ARTICLES_PER_PAGE;
  renderArticles();
});

$("entityArticleLabel").addEventListener("change", (event) => {
  entityArticleLabelFilter = event.target.value || "ALL";
  visibleArticleCount = ARTICLES_PER_PAGE;
  renderArticles();
});

$("searchBtn").addEventListener("click", runSearch);
$("processBtn").addEventListener("click", runProcess);
checkHealth();
