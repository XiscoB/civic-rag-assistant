// Technical RAG Inspector client — strict XSS-safe DOM rendering (textContent only)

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

const el = {
  healthDb: document.getElementById("health-db"),
  healthEmb: document.getElementById("health-emb"),
  healthLlm: document.getElementById("health-llm"),
  healthAsr: document.getElementById("health-asr"),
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
  corpusSummary: document.getElementById("corpus-summary"),
  docsTbody: document.getElementById("docs-tbody"),
  refreshDocsBtn: document.getElementById("refresh-docs-btn"),
  ingestForm: document.getElementById("ingest-form"),
  ingestSubmitBtn: document.getElementById("ingest-submit-btn"),
  ingestFeedback: document.getElementById("ingest-feedback"),
};

function showStatus(message, kind = "info") {
  el.statusBanner.textContent = message;
  el.statusBanner.dataset.kind = kind;
  el.statusBanner.hidden = false;
}

function hideStatus() {
  el.statusBanner.hidden = true;
}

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
      cell.colSpan = 3;
      row.appendChild(cell);
      el.docsTbody.appendChild(row);
      return;
    }

    const activeCount = docs.filter((d) => d.vigente).length;
    const supersededCount = docs.length - activeCount;
    el.corpusSummary.textContent = `${docs.length} documentos · ${activeCount} vigentes · ${supersededCount} derogada(s)`;

    for (const doc of docs) {
      const tr = document.createElement("tr");

      const tdTitle = document.createElement("td");
      tdTitle.appendChild(createTextEl("span", doc.title, "doc-title"));
      tdTitle.appendChild(
        createTextEl("span", `${doc.doc_family} · ${doc.year} · ${doc.page_count} pág.`, "doc-sub")
      );
      tr.appendChild(tdTitle);

      const tdState = document.createElement("td");
      tdState.appendChild(
        createTextEl(
          "span",
          doc.vigente ? "Vigente" : "Derogada",
          `validity-pill ${doc.vigente ? "active" : "superseded"}`
        )
      );
      tr.appendChild(tdState);

      tr.appendChild(createTextEl("td", String(doc.chunk_count)));
      el.docsTbody.appendChild(tr);
    }
  } catch (err) {
    el.corpusSummary.textContent = `Error al cargar corpus (${err.message})`;
  }
}

function renderTranscription(transcription) {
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
  if (transcription.hotwords_applied && transcription.hotwords_applied.length) {
    el.transcriptionMeta.appendChild(
      createTextEl("span", `Hotwords: ${transcription.hotwords_applied.length}`, "metric-pill")
    );
  }
}

function renderQueryResponse(data, transcription = null) {
  el.resultSection.hidden = false;
  renderTranscription(transcription);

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

  // Citations
  clearElement(el.citationsList);
  if (data.citations && data.citations.length > 0) {
    el.citationsBlock.hidden = false;
    for (const cite of data.citations) {
      el.citationsList.appendChild(createTextEl("li", cite.label, "citation-chip"));
    }
  } else {
    el.citationsBlock.hidden = true;
  }

  // Human-in-the-Loop Escalation Card
  const esc = data.escalation_draft;
  if (esc) {
    el.escalationCard.hidden = false;
    el.escalationDepartment.textContent = esc.suggested_department;
    el.escalationPriority.textContent = `Prioridad: ${esc.priority}`;
    el.escalationReason.textContent = esc.reason;
    el.escalationDraftText.textContent = esc.draft_message;
    el.copyFeedback.textContent = "";

    clearElement(el.escalationSources);
    if (esc.checked_sources && esc.checked_sources.length > 0) {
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

  // Retrieved chunks transparency accordion
  const chunks = data.retrieved_chunks || [];
  el.chunksSummary.textContent = `${chunks.length} fragmento(s) recuperado(s) · modo ${data.retrieval_mode}`;
  clearElement(el.chunksAccordion);
  el.toggleAllChunksBtn.setAttribute("aria-expanded", "false");
  el.toggleAllChunksBtn.textContent = "Expandir todos";

  if (!chunks.length) {
    el.chunksAccordion.appendChild(
      createTextEl("p", "No se recuperaron fragmentos candidatos para esta consulta.", "muted small")
    );
    return;
  }

  const citedIds = new Set((data.citations || []).map((c) => c.chunk_id));

  chunks.forEach((chunk, idx) => {
    const details = document.createElement("details");
    const summary = document.createElement("summary");

    const titleSpan = createTextEl(
      "span",
      `#${idx + 1} · ${chunk.section} — ${chunk.title} (pág. ${chunk.page})`,
      "chunk-summary-main"
    );
    summary.appendChild(titleSpan);

    const scoresDiv = document.createElement("span");
    scoresDiv.className = "chunk-scores";

    if (citedIds.has(chunk.chunk_id)) {
      scoresDiv.appendChild(createTextEl("span", "CITADO", "score-pill primary"));
    }
    scoresDiv.appendChild(createTextEl("span", `RRF ${Number(chunk.rrf_score).toFixed(4)}`, "score-pill"));
    if (chunk.vector_score !== null && chunk.vector_score !== undefined) {
      scoresDiv.appendChild(
        createTextEl(
          "span",
          `Vec ${Number(chunk.vector_score).toFixed(3)} (#${chunk.vector_rank})`,
          "score-pill"
        )
      );
    }
    if (chunk.bm25_score !== null && chunk.bm25_score !== undefined) {
      scoresDiv.appendChild(
        createTextEl(
          "span",
          `BM25 ${Number(chunk.bm25_score).toFixed(3)} (#${chunk.bm25_rank})`,
          "score-pill"
        )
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
    el.chunksAccordion.appendChild(details);
  });
}

async function runTextQuery() {
  const question = el.questionInput.value.trim();
  if (question.length < 2) {
    showStatus("Introduce una consulta de al menos 2 caracteres.", "error");
    el.questionInput.focus();
    return;
  }

  el.submitQueryBtn.disabled = true;
  showStatus("Ejecutando recuperación híbrida y generación verificada…", "info");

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
      }),
    });
    const payload = await resp.json();
    if (!resp.ok) {
      throw new Error(payload.detail || `Error HTTP ${resp.status}`);
    }
    hideStatus();
    renderQueryResponse(payload, null);
  } catch (err) {
    showStatus(`No se pudo completar la consulta: ${err.message}`, "error");
  } finally {
    el.submitQueryBtn.disabled = false;
  }
}

async function runVoiceQuery(event) {
  event.preventDefault();
  const file = el.audioInput.files?.[0];
  if (!file) {
    showStatus("Selecciona un archivo de audio (.wav, .ogg, .mp3) antes de enviar.", "error");
    return;
  }

  el.submitVoiceBtn.disabled = true;
  showStatus("Transcribiendo audio localmente y ejecutando pipeline RAG…", "info");

  try {
    const formData = new FormData();
    formData.append("audio", file);
    formData.append("top_k", el.topKSelect.value);
    formData.append("mode", el.modeSelect.value);
    formData.append("only_active", String(el.onlyActiveCheckbox.checked));
    formData.append("rerank", String(el.rerankCheckbox.checked));

    const resp = await fetch("/api/query/voice", { method: "POST", body: formData });
    const payload = await resp.json();
    if (!resp.ok) {
      throw new Error(payload.detail || `Error HTTP ${resp.status}`);
    }
    el.questionInput.value = payload.transcription.text;
    hideStatus();
    renderQueryResponse(payload.rag, payload.transcription);
  } catch (err) {
    showStatus(`Error en consulta por voz: ${err.message}`, "error");
  } finally {
    el.submitVoiceBtn.disabled = false;
  }
}

async function runIngest(event) {
  event.preventDefault();
  const formData = new FormData(el.ingestForm);
  el.ingestSubmitBtn.disabled = true;
  el.ingestFeedback.textContent = "Indexando PDF…";

  try {
    const resp = await fetch("/api/ingest", { method: "POST", body: formData });
    const payload = await resp.json();
    if (!resp.ok) {
      throw new Error(payload.detail || `Error HTTP ${resp.status}`);
    }
    if (payload.status === "skipped_duplicate") {
      el.ingestFeedback.textContent = `Duplicado SHA-256 omitido (id=${payload.document_id}, ${payload.chunk_count} chunks existentes).`;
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
}

// Event bindings
el.queryForm.addEventListener("submit", (event) => {
  event.preventDefault();
  runTextQuery();
});

el.questionInput.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    event.preventDefault();
    runTextQuery();
  }
});

document.querySelectorAll(".preset-btn").forEach((button) => {
  button.addEventListener("click", () => {
    const key = button.dataset.preset;
    if (key && PRESET_QUERIES[key]) {
      el.questionInput.value = PRESET_QUERIES[key];
      runTextQuery();
    }
  });
});

el.voiceForm.addEventListener("submit", runVoiceQuery);
el.ingestForm.addEventListener("submit", runIngest);
el.refreshDocsBtn.addEventListener("click", () => {
  fetchDocuments();
  fetchHealth();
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

el.chunksAccordion.addEventListener(
  "toggle",
  () => {
    const items = Array.from(el.chunksAccordion.querySelectorAll(":scope > details"));
    if (!items.length) return;
    const allOpen = items.every((d) => d.open);
    el.toggleAllChunksBtn.setAttribute("aria-expanded", String(allOpen));
    el.toggleAllChunksBtn.textContent = allOpen ? "Contraer todos" : "Expandir todos";
  },
  { capture: true }
);

el.copyEscalationBtn.addEventListener("click", async () => {
  const text = el.escalationDraftText.textContent || "";
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    el.copyFeedback.textContent = "Borrador copiado al portapapeles.";
  } catch {
    el.copyFeedback.textContent = "No se pudo copiar automáticamente; selecciona el texto manualmente.";
  }
});

// Initial load
fetchHealth();
fetchDocuments();
