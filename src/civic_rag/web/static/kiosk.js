// Citizen Kiosk client — calm, zero-jargon municipal resident UI (strict textContent rendering)

const el = {
  form: document.getElementById("kiosk-form"),
  input: document.getElementById("kiosk-question-input"),
  submitBtn: document.getElementById("kiosk-submit-btn"),
  thread: document.getElementById("chat-thread"),
  status: document.getElementById("kiosk-status"),
  clearBtn: document.getElementById("clear-thread-btn"),
  voiceWrap: document.getElementById("kiosk-voice-wrap"),
  audioInput: document.getElementById("kiosk-audio-input"),
  audioName: document.getElementById("kiosk-audio-name"),
  voiceSendBtn: document.getElementById("kiosk-voice-send-btn"),
};

function createTextEl(tag, text, className = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = text;
  return node;
}

function showStatus(message, kind = "info") {
  el.status.textContent = message;
  el.status.dataset.kind = kind;
  el.status.hidden = false;
}

function hideStatus() {
  el.status.hidden = true;
}

async function detectVoiceSupport() {
  try {
    const resp = await fetch("/api/health");
    if (!resp.ok) return;
    const data = await resp.json();
    if (data.asr && data.asr.ok) {
      el.voiceWrap.hidden = false;
    }
  } catch {
    // Keep voice controls cleanly hidden on kiosk if unavailable
  }
}

function stripInlineSourcesFooter(answer) {
  // Keep citizen answer clean since verified official references are rendered as readable badges below
  return answer.replace(/\n\nFuentes:\s*\[.*$/s, "").trim();
}

function buildEscalationWidget(data) {
  const esc = data.escalation_draft;
  const box = document.createElement("div");
  box.className = "kiosk-escalation";

  box.appendChild(
    createTextEl("p", "Esta consulta necesita confirmación de un funcionario", "kiosk-escalation-title")
  );
  box.appendChild(
    createTextEl(
      "p",
      `Departamento asignado: ${esc.suggested_department}. Puedes enviarla directamente a la oficina municipal para recibir respuesta oficial.`,
      "muted small"
    )
  );

  if (!data.query_id) {
    box.appendChild(
      createTextEl("p", "Acude al Registro General o a la Sede Electrónica con esta consulta.", "small")
    );
    return box;
  }

  const form = document.createElement("form");
  form.className = "kiosk-escalation-form";

  const row = document.createElement("div");
  row.className = "kiosk-escalation-fields";

  const nameWrap = document.createElement("div");
  nameWrap.className = "field-group";
  const nameId = `esc-name-${data.query_id}`;
  const nameLabel = createTextEl("label", "Nombre (opcional)");
  nameLabel.htmlFor = nameId;
  const nameInput = document.createElement("input");
  nameInput.type = "text";
  nameInput.id = nameId;
  nameInput.placeholder = "Ej.: María López (demo)";
  nameWrap.append(nameLabel, nameInput);

  const contactWrap = document.createElement("div");
  contactWrap.className = "field-group";
  const contactId = `esc-contact-${data.query_id}`;
  const contactLabel = createTextEl("label", "Email o teléfono de contacto (opcional)");
  contactLabel.htmlFor = contactId;
  const contactInput = document.createElement("input");
  contactInput.type = "text";
  contactInput.id = contactId;
  contactInput.placeholder = "Ej.: ciudadana@ejemplo.es (demo)";
  contactWrap.append(contactLabel, contactInput);

  row.append(nameWrap, contactWrap);
  form.appendChild(row);

  const actions = document.createElement("div");
  actions.className = "kiosk-escalation-actions";
  const submitBtn = createTextEl("button", "Solicitar atención de un funcionario", "btn btn-primary");
  submitBtn.type = "submit";
  actions.appendChild(submitBtn);
  form.appendChild(actions);

  const feedback = createTextEl("div", "", "kiosk-ticket-result");
  feedback.setAttribute("role", "status");
  feedback.setAttribute("aria-live", "polite");
  feedback.hidden = true;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submitBtn.disabled = true;
    submitBtn.textContent = "Registrando solicitud…";
    try {
      const resp = await fetch(`/api/history/${data.query_id}/escalate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          citizen_name: nameInput.value.trim() || null,
          citizen_contact: contactInput.value.trim() || null,
        }),
      });
      const updated = await resp.json();
      if (!resp.ok) {
        throw new Error(updated.detail || `Error HTTP ${resp.status}`);
      }
      form.hidden = true;
      feedback.hidden = false;
      feedback.className = "kiosk-ticket-confirmed";
      feedback.textContent = "";

      feedback.appendChild(
        createTextEl("p", `✓ Solicitud registrada con referencia ${updated.ticket_code}`, "kiosk-ticket-code")
      );
      feedback.appendChild(
        createTextEl(
          "p",
          `Tu consulta ha pasado a la cola de revisión de ${esc.suggested_department}. Un funcionario municipal la revisará y responderá oficialmente.`,
          "small"
        )
      );
    } catch (err) {
      submitBtn.disabled = false;
      submitBtn.textContent = "Solicitar atención de un funcionario";
      feedback.hidden = false;
      feedback.className = "kiosk-ticket-error small";
      feedback.textContent = `No se pudo registrar la derivación: ${err.message}`;
    }
  });

  box.append(form, feedback);
  return box;
}

function appendTurn(questionText, data, transcriptMeta = null) {
  el.clearBtn.hidden = false;

  const userLi = document.createElement("li");
  userLi.className = "chat-turn chat-turn-user";
  const userBubble = document.createElement("div");
  userBubble.className = "chat-bubble-user";
  if (transcriptMeta) {
    userBubble.appendChild(createTextEl("span", "Consulta por voz transcrita", "kiosk-voice-tag"));
  }
  userBubble.appendChild(createTextEl("p", questionText));
  userLi.appendChild(userBubble);
  el.thread.appendChild(userLi);

  const botLi = document.createElement("li");
  botLi.className = "chat-turn chat-turn-assistant";
  const card = document.createElement("article");
  card.className = "card chat-bubble-assistant";

  const header = document.createElement("div");
  header.className = "kiosk-answer-header";
  if (data.grounded && !data.abstained) {
    header.appendChild(
      createTextEl("span", "✓ Información oficial vigente", "status-badge")
    );
    header.firstChild.dataset.state = "grounded";
  } else {
    header.appendChild(
      createTextEl("span", "Requiere atención de un funcionario", "status-badge")
    );
    header.firstChild.dataset.state = "abstained";
  }
  card.appendChild(header);

  const answerText = stripInlineSourcesFooter(data.answer || "");
  card.appendChild(createTextEl("div", answerText, "kiosk-answer-text"));

  if (data.citations && data.citations.length > 0) {
    const refBlock = document.createElement("div");
    refBlock.className = "kiosk-references";
    refBlock.appendChild(createTextEl("p", "Basado en normativa oficial vigente:", "kiosk-ref-label"));
    const ul = document.createElement("ul");
    ul.className = "kiosk-ref-list";
    for (const cite of data.citations) {
      ul.appendChild(
        createTextEl(
          "li",
          `${cite.title} · ${cite.section} (pág. ${cite.page})`,
          "kiosk-ref-chip"
        )
      );
    }
    refBlock.appendChild(ul);
    card.appendChild(refBlock);
  }

  if (data.escalation_draft) {
    card.appendChild(buildEscalationWidget(data));
  }

  botLi.appendChild(card);
  el.thread.appendChild(botLi);
  botLi.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function sendCitizenQuestion(questionText) {
  const cleaned = questionText.trim();
  if (cleaned.length < 2) {
    showStatus("Por favor, escribe una pregunta de al menos 2 caracteres.", "error");
    el.input.focus();
    return;
  }

  el.submitBtn.disabled = true;
  showStatus("Consultando la normativa municipal vigente…", "info");

  try {
    const resp = await fetch("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: cleaned,
        top_k: 5,
        mode: "hybrid",
        only_active: true,
        rerank: true,
        channel: "citizen_kiosk",
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.detail || `Error HTTP ${resp.status}`);
    }
    hideStatus();
    el.input.value = "";
    appendTurn(cleaned, data);
  } catch (err) {
    showStatus(`El asistente no está disponible en este momento: ${err.message}`, "error");
  } finally {
    el.submitBtn.disabled = false;
  }
}

async function sendCitizenVoice() {
  const file = el.audioInput.files?.[0];
  if (!file) return;

  el.voiceSendBtn.disabled = true;
  el.submitBtn.disabled = true;
  showStatus("Transcribiendo tu consulta de voz y revisando la normativa vigente…", "info");

  try {
    const formData = new FormData();
    formData.append("audio", file);
    formData.append("top_k", "5");
    formData.append("mode", "hybrid");
    formData.append("only_active", "true");
    formData.append("rerank", "true");

    const resp = await fetch("/api/query/voice", { method: "POST", body: formData });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.detail || `Error HTTP ${resp.status}`);
    }
    hideStatus();
    el.audioInput.value = "";
    el.audioName.textContent = "";
    el.voiceSendBtn.hidden = true;
    appendTurn(data.transcription.text, data.rag, data.transcription);
  } catch (err) {
    showStatus(`No se pudo procesar el audio: ${err.message}`, "error");
  } finally {
    el.voiceSendBtn.disabled = false;
    el.submitBtn.disabled = false;
  }
}

el.form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendCitizenQuestion(el.input.value);
});

el.input.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    event.preventDefault();
    sendCitizenQuestion(el.input.value);
  }
});

document.querySelectorAll(".kiosk-preset").forEach((button) => {
  button.addEventListener("click", () => {
    const q = button.dataset.question;
    if (q) {
      sendCitizenQuestion(q);
    }
  });
});

el.clearBtn.addEventListener("click", () => {
  while (el.thread.firstChild) {
    el.thread.removeChild(el.thread.firstChild);
  }
  el.clearBtn.hidden = true;
  hideStatus();
  el.input.focus();
});

el.audioInput.addEventListener("change", () => {
  const file = el.audioInput.files?.[0];
  el.audioName.textContent = file ? file.name : "";
  el.voiceSendBtn.hidden = !file;
});

el.voiceSendBtn.addEventListener("click", sendCitizenVoice);

detectVoiceSupport();
