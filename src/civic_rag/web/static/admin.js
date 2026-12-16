// Management & Audit Console client — History/KPIs, Escalation Review, Technical Lab, and Corpus
// Strict XSS-safe DOM rendering (textContent only)

import { initThemeToggle } from "./theme.js";

const PRESET_QUERIES = {
  "vado-multidoc":
    "Quiero poner un vado permanente en Zona A: ¿qué documentos necesito presentar y cuánto cuesta el metro lineal al año?",
  "obra-sabado":
    "¿En qué horario se pueden hacer obras menores un sábado no festivo y se permite usar martillo neumático?",
  "vigencia-2026":
    "¿Cuál es la tarifa anual vigente por metro lineal para un vado en Zona A y qué bonificación existe para PMR?",
  "trampa-abstencion":
    "¿Hay alguna subvención municipal en 2026 para instalar aerotermia o placas solares en viviendas?",
};

const CHANNEL_LABELS = {
  citizen_kiosk: "Kiosco",
  technical_lab: "Lab técnico",
  voice: "Voz ASR",
};

const REVIEW_LABELS = {
  none: "Automática",
  pending: "Pendiente",
  in_review: "En revisión",
  resolved: "Resuelta",
};

const state = {
  activeFilter: "all",
  selectedQueryId: null,
};

const el = {
  // Health
  healthDb: document.getElementById("health-db"),
  healthEmb: document.getElementById("health-emb"),
  healthLlm: document.getElementById("health-llm"),
  healthAsr: document.getElementById("health-asr"),
  // Tabs
  tabs: Array.from(document.querySelectorAll('[role="tab"]')),
  panels: {
    "tab-history": document.getElementById("panel-history"),
    "tab-inspector": document.getElementById("panel-inspector"),
    "tab-corpus": document.getElementById("panel-corpus"),
  },
  // KPIs & History
  kpiTotal: document.getElementById("kpi-total"),
  kpiGrounded: document.getElementById("kpi-grounded"),
  kpiAbstained: document.getElementById("kpi-abstained"),
  kpiPending: document.getElementById("kpi-pending"),
  kpiLatency: document.getElementById("kpi-latency"),
  historySummary: document.getElementById("history-summary"),
  historyTbody: document.getElementById("history-tbody"),
  refreshHistoryBtn: document.getElementById("refresh-history-btn"),
  filterChips: Array.from(document.querySelectorAll(".filter-chip")),
  // Audit detail
  auditEmpty: document.getElementById("audit-empty-state"),
  auditContent: document.getElementById("audit-detail-content"),
  auditMetaLine: document.getElementById("audit-meta-line"),
  auditQuestion: document.getElementById("audit-question-heading"),
  auditTicketBadge: document.getElementById("audit-ticket-badge"),
  auditGroundingBadge: document.getElementById("audit-grounding-badge"),
  auditConfidencePill: document.getElementById("audit-confidence-pill"),
  auditLatencyPill: document.getElementById("audit-latency-pill"),
  auditModePill: document.getElementById("audit-mode-pill"),
  auditContactBox: document.getElementById("audit-contact-box"),
  auditAnswerBody: document.getElementById("audit-answer-body"),
  auditCitationsBlock: document.getElementById("audit-citations-block"),
  auditCitationsList: document.getElementById("audit-citations-list"),
  auditEscalationBlock: document.getElementById("audit-escalation-block"),
  auditEscalationDept: document.getElementById("audit-escalation-dept"),
  auditEscalationPriority: document.getElementById("audit-escalation-priority"),
  auditEscalationReason: document.getElementById("audit-escalation-reason"),
  auditEscalationPre: document.getElementById("audit-escalation-pre"),
  auditCopyBtn: document.getElementById("audit-copy-btn"),
  auditCopyFeedback: document.getElementById("audit-copy-feedback"),
  auditReviewForm: document.getElementById("audit-review-form"),
  auditStatusSelect: document.getElementById("audit-status-select"),
  auditNotesInput: document.getElementById("audit-notes-input"),
  auditSaveReviewBtn: document.getElementById("audit-save-review-btn"),
  auditReviewFeedback: document.getElementById("audit-review-feedback"),
  auditChunksCount: document.getElementById("audit-chunks-count"),
  auditChunksAccordion: document.getElementById("audit-chunks-accordion"),
  // Technical Inspector tab
  queryForm: document.getElementById("query-form"),
  questionInput: document.getElementById("question-input"),
  modeSelect: document.getElementById("mode-select"),
  topKSelect: document.getElementById("topk-select"),
  onlyActiveCheckbox: document.getElementById("only-active-checkbox"),
  rerankCheckbox: document.getElementById("rerank-checkbox"),
  submitQueryBtn: document.getElementById("submit-query-btn"),
  voiceForm: document.getElementById("voice-form"),
  voiceStatusText: document.getElementById("voice-status-text"),
  audioInput: document.getElementById("audio-input"),
  submitVoiceBtn: document.getElementById("submit-voice-btn"),
  statusBanner: document.getElementById("status-banner"),
  resultSection: document.getElementById("result-section"),
  transcriptionCard: document.getElementById("transcription-card"),
  transcriptionMeta: document.getElementById("transcription-meta"),
  transcriptionText: document.getElementById("transcription-text"),
  groundingBadge: document.getElementById("grounding-badge"),
  confidencePill: document.getElementById("confidence-pill"),
  latencyPill: document.getElementById("latency-pill"),
  modePill: document.getElementById("mode-pill"),
  answerBody: document.getElementById("answer-body"),
  citationsBlock: document.getElementById("citations-block"),
  citationsList: document.getElementById("citations-list"),
  escalationCard: document.getElementById("escalation-card"),
  escalationDepartment: document.getElementById("escalation-department"),
  escalationPriority: document.getElementById("escalation-priority"),
  escalationReason: document.getElementById("escalation-reason"),
  escalationSourcesWrap: document.getElementById("escalation-sources-wrap"),
  escalationSources: document.getElementById("escalation-sources"),
  escalationDraftText: document.getElementById("escalation-draft-text"),
  copyEscalationBtn: document.getElementById("copy-escalation-btn"),
  copyFeedback: document.getElementById("copy-feedback"),
  chunksSummary: document.getElementById("chunks-summary"),
  chunksAccordion: document.getElementById("chunks-accordion"),
  toggleAllChunksBtn: document.getElementById("toggle-all-chunks-btn"),
  // Corpus tab
  corpusSummary: document.getElementById("corpus-summary"),
  docsTbody: document.getElementById("docs-tbody"),
  refreshDocsBtn: document.getElementById("refresh-docs-btn"),
  ingestForm: document.getElementById("ingest-form"),
  ingestSubmitBtn: document.getElementById("ingest-submit-btn"),
  ingestFeedback: document.getElementById("ingest-feedback"),
};

function clearElement(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

function createTextEl(tag, text, className = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = text;
  return node;
}

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleString("es-ES", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return String(iso || "");
  }
}

function formatLatency(ms) {
  const value = Number(ms || 0);
  if (value >= 1000) {
    return `${(value / 1000).toFixed(2)} s`;
  }
  return `${Math.round(value)} ms`;
}

// Accessible Tablist management
function activateTab(targetTab, { moveFocus = false } = {}) {
  for (const tab of el.tabs) {
    const selected = tab === targetTab;
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    const panel = el.panels[tab.id];
    if (panel) panel.hidden = !selected;
  }
  if (moveFocus) targetTab.focus();
  if (targetTab.id === "tab-history") {
    loadHistoryAndStats();
  } else if (targetTab.id === "tab-corpus") {
    fetchDocuments();
  }
}

el.tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => activateTab(tab));
  tab.addEventListener("keydown", (event) => {
    let nextIdx = null;
    if (event.key === "ArrowRight") nextIdx = (index + 1) % el.tabs.length;
    else if (event.key === "ArrowLeft") nextIdx = (index - 1 + el.tabs.length) % el.tabs.length;
    else if (event.key === "Home") nextIdx = 0;
    else if (event.key === "End") nextIdx = el.tabs.length - 1;
    if (nextIdx !== null) {
      event.preventDefault();
      activateTab(el.tabs[nextIdx], { moveFocus: true });
    }
  });
});

// Shared Chunk Accordion renderer
function renderChunksInto(container, chunks, citations = []) {
  clearElement(container);
  if (!chunks || !chunks.length) {
    container.appendChild(
      createTextEl("p", "No se recuperaron fragmentos candidatos para esta consulta.", "muted small")
    );
    return;
  }

  const citedIds = new Set((citations || []).map((c) => c.chunk_id));

  chunks.forEach((chunk, idx) => {
    const details = document.createElement("details");
    const summary = document.createElement("summary");

    summary.appendChild(
      createTextEl(
        "span",
        `#${idx + 1} · ${chunk.section} — ${chunk.title} (pág. ${chunk.page})`,
        "chunk-summary-main"
      )
    );

    const scoresDiv = document.createElement("span");
    scoresDiv.className = "chunk-scores";
    if (citedIds.has(chunk.chunk_id)) {
      scoresDiv.appendChild(createTextEl("span", "CITADO", "score-pill primary"));
    }
    scoresDiv.appendChild(createTextEl("span", `RRF ${Number(chunk.rrf_score).toFixed(4)}`, "score-pill"));
    if (chunk.vector_score !== null && chunk.vector_score !== undefined) {
      scoresDiv.appendChild(
        createTextEl("span", `Vec ${Number(chunk.vector_score).toFixed(3)} (#${chunk.vector_rank})`, "score-pill")
      );
    }
    if (chunk.bm25_score !== null && chunk.bm25_score !== undefined) {
      scoresDiv.appendChild(
        createTextEl("span", `BM25 ${Number(chunk.bm25_score).toFixed(3)} (#${chunk.bm25_rank})`, "score-pill")
      );
    }
    if (chunk.rerank_score !== null && chunk.rerank_score !== undefined) {
      scoresDiv.appendChild(
        createTextEl("span", `Rerank ${Number(chunk.rerank_score).toFixed(3)}`, "score-pill primary")
      );
    }
    summary.appendChild(scoresDiv);
    details.appendChild(summary);

    const bodyDiv = document.createElement("div");
    bodyDiv.className = "chunk-body";
    const statusText = chunk.vigente ? "Vigente" : "DEROGADA";
    bodyDiv.appendChild(
      createTextEl(
        "p",
        `chunk_id=${chunk.chunk_id} · familia=${chunk.doc_family} · año=${chunk.year} · estado=${statusText} · pág. ${chunk.page}`,
        "chunk-meta-line"
      )
    );
    bodyDiv.appendChild(createTextEl("p", chunk.content, "chunk-text"));
    details.appendChild(bodyDiv);
    container.appendChild(details);
  });
}

// Health
async function fetchHealth() {
  try {
    const resp = await fetch("/api/health");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();

    el.healthDb.textContent = data.database_ok
      ? `PostgreSQL + pgvector: OK (${data.documents_active} vigentes)`
      : "PostgreSQL + pgvector: sin conexión";
    el.healthDb.dataset.state = data.database_ok ? "ok" : "error";

    el.healthEmb.textContent = `Embeddings: ${data.embeddings.model}`;
    el.healthEmb.dataset.state = data.embeddings.ok ? "ok" : "error";

    el.healthLlm.textContent = `LLM: ${data.llm.model}`;
    el.healthLlm.dataset.state = data.llm.ok ? "ok" : "error";

    const asr = data.asr;
    const asrReady = Boolean(asr && asr.ok);
    el.healthAsr.textContent = asrReady
      ? `Voz ASR: ${asr.provider} (${asr.model})`
      : "Voz ASR: opcional (desactivado)";
    el.healthAsr.dataset.state = asrReady ? "ok" : "warn";

    el.audioInput.disabled = !asrReady;
    el.submitVoiceBtn.disabled = !asrReady;
    el.voiceStatusText.textContent = asrReady
      ? `Activo (${asr.provider} · ${asr.detail}). Formatos: .wav, .ogg, .mp3.`
      : "Opcional: instala `uv sync --extra voice` y activa `ASR_ENABLED=true` en `.env`.";
  } catch (err) {
    el.healthDb.textContent = "Backend no disponible";
    el.healthDb.dataset.state = "error";
    el.voiceStatusText.textContent = `No se pudo comprobar estado del servidor (${err.message}).`;
  }
}

// History & KPIs
function buildHistoryQueryUrl() {
  const params = new URLSearchParams({ limit: "60" });
  if (state.activeFilter === "pending") params.set("review_status", "pending");
  else if (state.activeFilter === "resolved") params.set("review_status", "resolved");
  else if (state.activeFilter === "abstained") params.set("abstained", "true");
  else if (state.activeFilter === "grounded") params.set("abstained", "false");
  return `/api/history?${params.toString()}`;
}

async function loadHistoryAndStats() {
  try {
    const [statsResp, listResp] = await Promise.all([
      fetch("/api/history/stats"),
      fetch(buildHistoryQueryUrl()),
    ]);
    if (!statsResp.ok || !listResp.ok) throw new Error("Error cargando histórico");

    const stats = await statsResp.json();
    const rows = await listResp.json();

    el.kpiTotal.textContent = String(stats.total_queries);
    el.kpiGrounded.textContent = `${Math.round((stats.grounded_rate || 0) * 100)}%`;
    el.kpiAbstained.textContent = `${Math.round((stats.abstention_rate || 0) * 100)}%`;
    el.kpiPending.textContent = String(stats.pending_escalations);
    el.kpiLatency.textContent = formatLatency(stats.avg_latency_ms || 0);

    el.historySummary.textContent = `${rows.length} consulta(s) mostradas · filtro: ${state.activeFilter}`;
    clearElement(el.historyTbody);

    if (!rows.length) {
      const tr = document.createElement("tr");
      const td = createTextEl(
        "td",
        "Todavía no hay consultas registradas con este filtro. Realiza una consulta en Atención Ciudadana o en el Inspector Técnico.",
        "muted"
      );
      td.colSpan = 5;
      tr.appendChild(td);
      el.historyTbody.appendChild(tr);
      return;
    }

    for (const item of rows) {
      const tr = document.createElement("tr");
      tr.className = "history-row";
      tr.dataset.queryId = String(item.id);
      if (item.id === state.selectedQueryId) {
        tr.dataset.selected = "true";
      }
      tr.addEventListener("click", (event) => {
        if (event.target.closest("button")) return;
        loadAuditDetail(item.id);
      });

      const tdId = document.createElement("td");
      tdId.className = "cell-id";
      const btn = createTextEl(
        "button",
        item.ticket_code || `#${item.id}`,
        item.ticket_code ? "row-select-btn row-ticket-btn" : "row-select-btn"
      );
      btn.type = "button";
      btn.addEventListener("click", () => loadAuditDetail(item.id));
      tdId.appendChild(btn);
      tdId.appendChild(
        createTextEl("span", formatDate(item.created_at), "doc-sub")
      );
      tdId.appendChild(
        createTextEl("span", CHANNEL_LABELS[item.channel] || item.channel, "channel-tag")
      );
      tr.appendChild(tdId);

      const tdQ = document.createElement("td");
      tdQ.className = "cell-question";
      tdQ.appendChild(createTextEl("span", item.question, "history-question-text"));
      if (item.suggested_department) {
        tdQ.appendChild(createTextEl("span", item.suggested_department, "doc-sub history-dept"));
      }
      tr.appendChild(tdQ);

      const tdRag = document.createElement("td");
      tdRag.className = "cell-rag";
      tdRag.appendChild(
        createTextEl(
          "span",
          item.abstained ? "Abstained" : "Grounded",
          `validity-pill ${item.abstained ? "superseded" : "active"}`
        )
      );
      tdRag.appendChild(
        createTextEl("span", `${Math.round((item.confidence || 0) * 100)}% conf.`, "doc-sub cell-sub-metric")
      );
      tr.appendChild(tdRag);

      const tdLat = document.createElement("td");
      tdLat.className = "num-col cell-latency";
      tdLat.appendChild(createTextEl("span", formatLatency(item.latency_ms), "latency-value"));
      tdLat.appendChild(
        createTextEl("span", item.reranked ? `${item.retrieval_mode}+rr` : item.retrieval_mode, "doc-sub cell-sub-metric")
      );
      tr.appendChild(tdLat);

      const tdRev = document.createElement("td");
      tdRev.className = "cell-review";
      const revClass =
        item.review_status === "resolved"
          ? "active"
          : item.review_status === "pending" || item.review_status === "in_review"
            ? "superseded"
            : "neutral";
      tdRev.appendChild(
        createTextEl("span", REVIEW_LABELS[item.review_status] || item.review_status, `validity-pill ${revClass}`)
      );
      tr.appendChild(tdRev);

      el.historyTbody.appendChild(tr);
    }

    if (state.selectedQueryId === null && rows.length > 0) {
      loadAuditDetail(rows[0].id);
    }
  } catch (err) {
    el.historySummary.textContent = `No se pudo cargar el histórico (${err.message})`;
  }
}

async function loadAuditDetail(queryId) {
  state.selectedQueryId = queryId;
  try {
    const resp = await fetch(`/api/history/${queryId}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const detail = await resp.json();

    el.auditEmpty.hidden = true;
    el.auditContent.hidden = false;
    el.auditReviewFeedback.textContent = "";
    el.auditCopyFeedback.textContent = "";

    el.auditMetaLine.textContent = `Consulta #${detail.id} · ${formatDate(detail.created_at)} · Canal: ${CHANNEL_LABELS[detail.channel] || detail.channel}`;
    el.auditQuestion.textContent = detail.question;

    if (detail.ticket_code) {
      el.auditTicketBadge.hidden = false;
      el.auditTicketBadge.textContent = detail.ticket_code;
    } else {
      el.auditTicketBadge.hidden = true;
    }

    if (detail.grounded && !detail.abstained) {
      el.auditGroundingBadge.textContent = "✓ Grounded · Verificada";
      el.auditGroundingBadge.dataset.state = "grounded";
    } else {
      el.auditGroundingBadge.textContent = "⚠ Abstained · Escalada";
      el.auditGroundingBadge.dataset.state = "abstained";
    }
    el.auditConfidencePill.textContent = `Confianza: ${Math.round((detail.confidence || 0) * 100)}%`;
    el.auditLatencyPill.textContent = `${Math.round(detail.latency_ms || 0)} ms`;
    el.auditModePill.textContent = detail.reranked
      ? `${detail.retrieval_mode} + rerank`
      : detail.retrieval_mode;

    if (detail.citizen_name || detail.citizen_contact) {
      el.auditContactBox.hidden = false;
      const parts = [];
      if (detail.citizen_name) parts.push(`Ciudadano: ${detail.citizen_name}`);
      if (detail.citizen_contact) parts.push(`Contacto: ${detail.citizen_contact}`);
      el.auditContactBox.textContent = parts.join(" · ");
    } else {
      el.auditContactBox.hidden = true;
    }

    el.auditAnswerBody.textContent = detail.answer;

    clearElement(el.auditCitationsList);
    if (detail.citations && detail.citations.length) {
      el.auditCitationsBlock.hidden = false;
      for (const cite of detail.citations) {
        el.auditCitationsList.appendChild(createTextEl("li", cite.label, "citation-chip"));
      }
    } else {
      el.auditCitationsBlock.hidden = true;
    }

    if (detail.escalation_draft) {
      el.auditEscalationBlock.hidden = false;
      el.auditEscalationDept.textContent = detail.escalation_draft.suggested_department;
      el.auditEscalationPriority.textContent = `Prioridad: ${detail.escalation_draft.priority}`;
      el.auditEscalationReason.textContent = detail.escalation_draft.reason;
      el.auditEscalationPre.textContent = detail.escalation_draft.draft_message;
    } else {
      el.auditEscalationBlock.hidden = true;
    }

    const selectableStatus =
      detail.review_status === "none" ? "resolved" : detail.review_status;
    el.auditStatusSelect.value = selectableStatus;
    el.auditNotesInput.value = detail.staff_notes || "";

    const chunks = detail.retrieved_chunks || [];
    el.auditChunksCount.textContent = `${chunks.length} chunk(s)`;
    renderChunksInto(el.auditChunksAccordion, chunks, detail.citations || []);

    // Highlight selected row in table
    el.historyTbody.querySelectorAll("tr.history-row").forEach((row) => {
      row.dataset.selected = row.dataset.queryId === String(queryId) ? "true" : "false";
    });
  } catch (err) {
    el.auditEmpty.hidden = false;
    el.auditContent.hidden = true;
    el.historySummary.textContent = `Error al abrir auditoría #${queryId}: ${err.message}`;
  }
}

el.auditReviewForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.selectedQueryId) return;

  el.auditSaveReviewBtn.disabled = true;
  el.auditReviewFeedback.textContent = "Guardando…";
  try {
    const resp = await fetch(`/api/history/${state.selectedQueryId}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        review_status: el.auditStatusSelect.value,
        staff_notes: el.auditNotesInput.value,
      }),
    });
    const updated = await resp.json();
    if (!resp.ok) throw new Error(updated.detail || `HTTP ${resp.status}`);
    el.auditReviewFeedback.textContent = `✓ Guardado (${REVIEW_LABELS[updated.review_status]})`;
    await loadHistoryAndStats();
  } catch (err) {
    el.auditReviewFeedback.textContent = `Error: ${err.message}`;
  } finally {
    el.auditSaveReviewBtn.disabled = false;
  }
});

el.auditCopyBtn.addEventListener("click", async () => {
  const text = el.auditEscalationPre.textContent || "";
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    el.auditCopyFeedback.textContent = "Borrador copiado.";
  } catch {
    el.auditCopyFeedback.textContent = "Selecciona el texto manualmente para copiar.";
  }
});

el.filterChips.forEach((chip) => {
  chip.addEventListener("click", () => {
    state.activeFilter = chip.dataset.filter || "all";
    el.filterChips.forEach((c) => c.setAttribute("aria-pressed", String(c === chip)));
    loadHistoryAndStats();
  });
});

el.refreshHistoryBtn.addEventListener("click", loadHistoryAndStats);

// Technical Inspector Tab
function showLabStatus(message, kind = "info") {
  clearElement(el.statusBanner);
  if (kind === "loading") {
    const row = document.createElement("span");
    row.className = "loading-row";
    const spinner = document.createElement("span");
    spinner.className = "spinner";
    spinner.setAttribute("aria-hidden", "true");
    row.append(spinner, createTextEl("span", message));
    el.statusBanner.appendChild(row);
  } else {
    el.statusBanner.textContent = message;
  }
  el.statusBanner.dataset.kind = kind;
  el.statusBanner.hidden = false;
}

function hideLabStatus() {
  el.statusBanner.hidden = true;
}

function renderLabTranscription(transcription) {
  if (!transcription) {
    el.transcriptionCard.hidden = true;
    return;
  }
  el.transcriptionCard.hidden = false;
  el.transcriptionText.textContent = transcription.text;
  clearElement(el.transcriptionMeta);
  el.transcriptionMeta.appendChild(createTextEl("span", `Idioma: ${transcription.language}`, "metric-pill"));
  el.transcriptionMeta.appendChild(createTextEl("span", `Dispositivo: ${transcription.device_used}`, "metric-pill"));
  el.transcriptionMeta.appendChild(
    createTextEl("span", `Duración: ${Number(transcription.duration_seconds || 0).toFixed(1)}s`, "metric-pill")
  );
}

function renderLabResponse(data, transcription = null) {
  el.resultSection.hidden = false;
  renderLabTranscription(transcription);

  if (data.grounded && !data.abstained) {
    el.groundingBadge.textContent = "✓ Grounded · Respuesta verificada";
    el.groundingBadge.dataset.state = "grounded";
  } else {
    el.groundingBadge.textContent = "⚠ Abstained · Escalado a funcionario";
    el.groundingBadge.dataset.state = "abstained";
  }

  el.confidencePill.textContent = `Confianza: ${Math.round((data.confidence || 0) * 100)}%`;
  el.latencyPill.textContent = `${Math.round(data.latency_ms || 0)} ms`;
  el.modePill.textContent = data.reranked ? `${data.retrieval_mode} + rerank` : data.retrieval_mode;
  el.answerBody.textContent = data.answer;

  clearElement(el.citationsList);
  if (data.citations && data.citations.length) {
    el.citationsBlock.hidden = false;
    for (const cite of data.citations) {
      el.citationsList.appendChild(createTextEl("li", cite.label, "citation-chip"));
    }
  } else {
    el.citationsBlock.hidden = true;
  }

  const esc = data.escalation_draft;
  if (esc) {
    el.escalationCard.hidden = false;
    el.escalationDepartment.textContent = esc.suggested_department;
    el.escalationPriority.textContent = `Prioridad: ${esc.priority}`;
    el.escalationReason.textContent = esc.reason;
    el.escalationDraftText.textContent = esc.draft_message;
    el.copyFeedback.textContent = "";
    clearElement(el.escalationSources);
    if (esc.checked_sources && esc.checked_sources.length) {
      el.escalationSourcesWrap.hidden = false;
      for (const src of esc.checked_sources) {
        el.escalationSources.appendChild(createTextEl("li", src));
      }
    } else {
      el.escalationSourcesWrap.hidden = true;
    }
  } else {
    el.escalationCard.hidden = true;
  }

  const chunks = data.retrieved_chunks || [];
  el.chunksSummary.textContent = `${chunks.length} fragmento(s) recuperado(s) · modo ${data.retrieval_mode}`;
  el.toggleAllChunksBtn.setAttribute("aria-expanded", "false");
  el.toggleAllChunksBtn.textContent = "Expandir todos";
  renderChunksInto(el.chunksAccordion, chunks, data.citations || []);
}

async function runLabQuery() {
  const question = el.questionInput.value.trim();
  if (question.length < 2) {
    showLabStatus("Introduce una consulta de al menos 2 caracteres.", "error");
    el.questionInput.focus();
    return;
  }
  el.submitQueryBtn.disabled = true;
  showLabStatus("Ejecutando recuperación híbrida y generación verificada…", "loading");
  try {
    const resp = await fetch("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        top_k: Number(el.topKSelect.value),
        mode: el.modeSelect.value,
        only_active: el.onlyActiveCheckbox.checked,
        rerank: el.rerankCheckbox.checked,
        channel: "technical_lab",
      }),
    });
    const payload = await resp.json();
    if (!resp.ok) throw new Error(payload.detail || `Error HTTP ${resp.status}`);
    hideLabStatus();
    renderLabResponse(payload, null);
  } catch (err) {
    showLabStatus(`No se pudo completar la consulta: ${err.message}`, "error");
  } finally {
    el.submitQueryBtn.disabled = false;
  }
}

el.queryForm.addEventListener("submit", (event) => {
  event.preventDefault();
  runLabQuery();
});

el.questionInput.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    event.preventDefault();
    runLabQuery();
  }
});

document.querySelectorAll(".preset-btn[data-preset]").forEach((button) => {
  button.addEventListener("click", () => {
    const key = button.dataset.preset;
    if (key && PRESET_QUERIES[key]) {
      el.questionInput.value = PRESET_QUERIES[key];
      runLabQuery();
    }
  });
});

el.voiceForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = el.audioInput.files?.[0];
  if (!file) {
    showLabStatus("Selecciona un archivo de audio (.wav, .ogg, .mp3) antes de enviar.", "error");
    return;
  }
  el.submitVoiceBtn.disabled = true;
  showLabStatus("Transcribiendo audio localmente y ejecutando pipeline RAG…", "loading");
  try {
    const formData = new FormData();
    formData.append("audio", file);
    formData.append("top_k", el.topKSelect.value);
    formData.append("mode", el.modeSelect.value);
    formData.append("only_active", String(el.onlyActiveCheckbox.checked));
    formData.append("rerank", String(el.rerankCheckbox.checked));

    const resp = await fetch("/api/query/voice", { method: "POST", body: formData });
    const payload = await resp.json();
    if (!resp.ok) throw new Error(payload.detail || `Error HTTP ${resp.status}`);
    el.questionInput.value = payload.transcription.text;
    hideLabStatus();
    renderLabResponse(payload.rag, payload.transcription);
  } catch (err) {
    showLabStatus(`Error en consulta por voz: ${err.message}`, "error");
  } finally {
    el.submitVoiceBtn.disabled = false;
  }
});

el.toggleAllChunksBtn.addEventListener("click", () => {
  const items = el.chunksAccordion.querySelectorAll(":scope > details");
  const shouldExpand = el.toggleAllChunksBtn.getAttribute("aria-expanded") !== "true";
  items.forEach((d) => {
    d.open = shouldExpand;
  });
  el.toggleAllChunksBtn.setAttribute("aria-expanded", String(shouldExpand));
  el.toggleAllChunksBtn.textContent = shouldExpand ? "Contraer todos" : "Expandir todos";
});

el.copyEscalationBtn.addEventListener("click", async () => {
  const text = el.escalationDraftText.textContent || "";
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    el.copyFeedback.textContent = "Borrador copiado al portapapeles.";
  } catch {
    el.copyFeedback.textContent = "Selecciona el texto manualmente para copiar.";
  }
});

// Corpus Tab
async function fetchDocuments() {
  try {
    const resp = await fetch("/api/documents");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const docs = await resp.json();

    clearElement(el.docsTbody);
    if (!docs.length) {
      el.corpusSummary.textContent = "0 documentos indexados";
      const row = document.createElement("tr");
      const cell = createTextEl("td", "Sin documentos. Ejecuta scripts.ingest_samples o sube un PDF.", "muted");
      cell.colSpan = 5;
      row.appendChild(cell);
      el.docsTbody.appendChild(row);
      return;
    }

    const activeCount = docs.filter((d) => d.vigente).length;
    const supersededCount = docs.length - activeCount;
    el.corpusSummary.textContent = `${docs.length} documentos · ${activeCount} vigentes · ${supersededCount} derogada(s)`;

    for (const doc of docs) {
      const tr = document.createElement("tr");
      tr.appendChild(createTextEl("td", doc.title, "doc-title"));
      tr.appendChild(createTextEl("td", doc.doc_family, "doc-sub"));
      tr.appendChild(createTextEl("td", String(doc.year)));

      const tdState = document.createElement("td");
      tdState.appendChild(
        createTextEl(
          "span",
          doc.vigente ? "Vigente" : "Derogada",
          `validity-pill ${doc.vigente ? "active" : "superseded"}`
        )
      );
      tr.appendChild(tdState);
      tr.appendChild(createTextEl("td", `${doc.page_count} pág. / ${doc.chunk_count}`));
      el.docsTbody.appendChild(tr);
    }
  } catch (err) {
    el.corpusSummary.textContent = `Error al cargar corpus (${err.message})`;
  }
}

el.ingestForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(el.ingestForm);
  el.ingestSubmitBtn.disabled = true;
  el.ingestFeedback.textContent = "Indexando PDF…";
  try {
    const resp = await fetch("/api/ingest", { method: "POST", body: formData });
    const payload = await resp.json();
    if (!resp.ok) throw new Error(payload.detail || `Error HTTP ${resp.status}`);
    if (payload.status === "skipped_duplicate") {
      el.ingestFeedback.textContent = `Duplicado SHA-256 omitido (id=${payload.document_id}, ${payload.chunk_count} chunks).`;
    } else {
      const sup = payload.superseded_document_ids?.length
        ? ` · derogó ID(s): ${payload.superseded_document_ids.join(", ")}`
        : "";
      el.ingestFeedback.textContent = `Indexado id=${payload.document_id} (${payload.chunk_count} chunks, vigente=${payload.vigente}${sup}).`;
    }
    el.ingestForm.reset();
    await Promise.all([fetchDocuments(), fetchHealth()]);
  } catch (err) {
    el.ingestFeedback.textContent = `Error: ${err.message}`;
  } finally {
    el.ingestSubmitBtn.disabled = false;
  }
});

el.refreshDocsBtn.addEventListener("click", () => {
  fetchDocuments();
  fetchHealth();
});

// Initial load
initThemeToggle();
fetchHealth();
loadHistoryAndStats();
fetchDocuments();
