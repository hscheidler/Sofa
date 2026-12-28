(function () {
  "use strict";

  const tokenMeta = document.querySelector('meta[name="csrf-token"]');
  const token = tokenMeta ? tokenMeta.content : "";

  async function postJson(path, payload) {
    const response = await fetch(path, {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-Sofa-Control-Token": token},
      body: JSON.stringify(payload || {})
    });
    let data = {};
    try { data = await response.json(); } catch (err) { data = {}; }
    if (!response.ok) {
      throw new Error(data.error || ("Request failed (" + response.status + ")"));
    }
    return data;
  }

  /* ---------------- Chart.js charts with local goal lines and event markers ---------------- */
  const sofaOverlays = {
    id: "sofaOverlays",
    afterDatasetsDraw(chart) {
      const cfg = chart.$sofaOverlay || {};
      const area = chart.chartArea;
      if (!area) return;
      const ctx = chart.ctx;
      ctx.save();
      (cfg.goalLines || []).forEach((goal) => {
        const scale = chart.scales[goal.axis || "y"];
        if (!scale) return;
        const y = scale.getPixelForValue(goal.value);
        if (!Number.isFinite(y) || y < area.top || y > area.bottom) return;
        ctx.beginPath();
        ctx.setLineDash([6, 4]);
        ctx.strokeStyle = goal.color || "#fbbf24";
        ctx.lineWidth = 1.5;
        ctx.moveTo(area.left, y);
        ctx.lineTo(area.right, y);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = goal.color || "#fbbf24";
        ctx.font = "11px system-ui, sans-serif";
        ctx.fillText(goal.label || String(goal.value), area.left + 5, Math.max(area.top + 12, y - 4));
      });
      const labels = chart.data.labels || [];
      (cfg.events || []).forEach((ev) => {
        const index = labels.indexOf(ev.date || ev.label);
        if (index < 0 || !chart.scales.x) return;
        const x = chart.scales.x.getPixelForValue(index);
        if (!Number.isFinite(x)) return;
        ctx.beginPath();
        ctx.setLineDash([3, 3]);
        ctx.strokeStyle = ev.color || "rgba(251, 113, 133, .75)";
        ctx.lineWidth = 1;
        ctx.moveTo(x, area.top);
        ctx.lineTo(x, area.bottom);
        ctx.stroke();
        ctx.setLineDash([]);
        const text = ev.label || ev.kind || "event";
        const width = ctx.measureText(text).width;
        ctx.fillStyle = ev.color || "#fb7185";
        ctx.font = "10px system-ui, sans-serif";
        ctx.fillText(text, Math.min(x + 3, area.right - width - 2), area.top + 12);
      });
      ctx.restore();
    }
  };

  let chartLibraryPromise = null;

  function ensureChartLibrary() {
    if (typeof window.Chart !== "undefined") return Promise.resolve(window.Chart);
    if (chartLibraryPromise) return chartLibraryPromise;
    chartLibraryPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/assets/chart.umd.min.js?retry=" + Date.now();
      script.async = true;
      let settled = false;
      const finish = (ok) => {
        if (settled) return;
        settled = true;
        if (ok && typeof window.Chart !== "undefined") {
          resolve(window.Chart);
        } else {
          chartLibraryPromise = null;
          reject(new Error("Chart.js asset unavailable"));
        }
      };
      script.addEventListener("load", () => finish(typeof window.Chart !== "undefined"), {once: true});
      script.addEventListener("error", () => finish(false), {once: true});
      document.head.appendChild(script);
      window.setTimeout(() => finish(typeof window.Chart !== "undefined"), 4000);
    });
    return chartLibraryPromise;
  }

  function showChartFallback(canvases) {
    canvases.forEach((canvas) => {
      const stage = canvas.parentElement;
      if (stage) stage.innerHTML = '<div class="empty-state">Chart.js asset unavailable; the data table below carries the values.</div>';
    });
  }

  function drawCharts(canvases, Chart) {
    Chart.defaults.color = "#91a0b8";
    Chart.defaults.borderColor = "rgba(148, 163, 184, .14)";
    Chart.defaults.font.family = "Inter, ui-sans-serif, system-ui, sans-serif";
    Chart.defaults.font.size = 11;
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
    Chart.defaults.plugins.legend.labels.padding = 14;
    Chart.defaults.plugins.tooltip.backgroundColor = "rgba(8, 13, 26, .94)";
    Chart.defaults.plugins.tooltip.borderColor = "rgba(148, 163, 184, .28)";
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.elements.line.tension = 0.32;
    Chart.defaults.elements.line.borderWidth = 2.2;
    Chart.defaults.elements.point.radius = 2.4;
    Chart.defaults.elements.point.hoverRadius = 5;
    Chart.defaults.elements.bar.borderRadius = 6;
    Chart.defaults.elements.bar.borderSkipped = false;

    canvases.forEach((canvas) => {
      if (canvas.sofaChart) return;
      const id = canvas.dataset.chart;
      const script = document.getElementById("chart-data-" + id);
      if (!script) return;
      let config;
      try { config = JSON.parse(script.textContent || "{}"); } catch (err) { return; }
      const overlay = config.overlays || {};
      delete config.overlays;
      config.plugins = [sofaOverlays];
      config.options = Object.assign({
        responsive: true,
        maintainAspectRatio: false,
        interaction: {mode: "index", intersect: false},
        scales: config.type === "doughnut" || config.type === "pie" ? undefined : {
          x: {grid: {display: false}, ticks: {maxRotation: 0, autoSkip: true, maxTicksLimit: 10}},
          y: {grid: {color: "rgba(148, 163, 184, .10)"}, beginAtZero: true}
        }
      }, config.options || {});
      const chart = new Chart(canvas, config);
      chart.$sofaOverlay = overlay;
      chart.update("none");
      canvas.sofaChart = chart;
    });

    document.querySelectorAll("select.chart-type").forEach((select) => {
      if (select.dataset.chartBound === "true") return;
      select.dataset.chartBound = "true";
      select.addEventListener("change", () => {
        const canvas = document.querySelector('canvas[data-chart="' + select.dataset.chartTarget + '"]');
        if (!canvas || !canvas.sofaChart) return;
        const chart = canvas.sofaChart;
        chart.config.type = select.value;
        if (select.value === "doughnut" || select.value === "pie") {
          chart.options.scales = undefined;
          chart.options.cutout = select.value === "doughnut" ? "62%" : undefined;
        } else {
          chart.options.scales = {
            x: {grid: {display: false}},
            y: {grid: {color: "rgba(148, 163, 184, .10)"}, beginAtZero: true}
          };
          chart.options.cutout = undefined;
        }
        chart.update();
      });
    });
  }

  function initCharts() {
    const canvases = Array.from(document.querySelectorAll("canvas[data-chart]"));
    if (!canvases.length) return;
    const render = () => {
      if (typeof window.Chart === "undefined") return;
      const pending = Array.from(document.querySelectorAll("canvas[data-chart]"))
        .filter((canvas) => !canvas.sofaChart && canvas.isConnected);
      if (pending.length) drawCharts(pending, window.Chart);
    };
    if (typeof window.Chart !== "undefined") {
      render();
      return;
    }
    ensureChartLibrary()
      .catch(() => new Promise((resolve) => window.setTimeout(resolve, 600)).then(ensureChartLibrary))
      .then(render)
      .catch(() => showChartFallback(canvases.filter((canvas) => canvas.isConnected)));
  }

  /* ---------------- Sidebar agent ---------------- */
  function initAgent() {
    const panel = document.getElementById("agent-panel");
    if (!panel) return;
    const messages = document.getElementById("agent-messages");
    const form = document.getElementById("agent-form");
    const input = document.getElementById("agent-input");
    const sendButton = document.getElementById("agent-send");
    const working = document.getElementById("agent-working");
    const contextLine = document.getElementById("agent-context");
    const statusLine = document.getElementById("agent-status");
    const resetButton = document.getElementById("agent-reset");
    const seenMessages = new Set();
    const seenProposals = {};
    const timezone = currentTimezone();
    let currentModel = "Assistant";
    let currentSession = null;
    let busy = false;

    function setStatus(text) {
      if (statusLine) statusLine.textContent = text;
    }
    function setModel(model) {
      if (model) currentModel = model;
      setStatus(currentModel);
    }
    function setBusy(value) {
      busy = Boolean(value);
      panel.classList.toggle("busy", busy);
      panel.setAttribute("aria-busy", busy ? "true" : "false");
      if (working) working.hidden = !busy;
      if (sendButton) {
        sendButton.disabled = busy;
        sendButton.setAttribute("aria-busy", busy ? "true" : "false");
        sendButton.textContent = busy ? "Working…" : "Send";
      }
    }

    function scrollMessages() {
      if (messages) messages.scrollTop = messages.scrollHeight;
    }

    function clearConversation() {
      seenMessages.clear();
      Object.keys(seenProposals).forEach((key) => delete seenProposals[key]);
      if (!messages) return;
      messages.innerHTML = "";
      const empty = document.createElement("div");
      empty.className = "agent-empty";
      empty.textContent = "Started a fresh session. Ask about the current page, findings, budgets or next steps.";
      messages.appendChild(empty);
    }

    function appendMessage(message) {
      if (!messages || !message) return;
      if (message.id && seenMessages.has(message.id)) return;
      if (message.id) seenMessages.add(message.id);
      const empty = messages.querySelector(".agent-empty");
      if (empty) empty.remove();
      const bubble = document.createElement("div");
      bubble.className = "agent-msg " + (message.role === "user" ? "user" : "") + (message.error ? " error" : "");
      bubble.textContent = message.text || "";
      messages.appendChild(bubble);
      scrollMessages();
    }

    function appendProposal(proposal) {
      if (!messages || !proposal || !proposal.id) return;
      const existing = seenProposals[proposal.id];
      if (existing) {
        existing.querySelector(".proposal-status").textContent = proposal.status;
        existing.dataset.status = proposal.status;
        const actions = existing.querySelector(".actions");
        if (actions && proposal.status !== "pending") actions.innerHTML = "";
        const detail = existing.querySelector(".proposal-detail");
        if (detail && proposal.result) {
          detail.textContent = proposal.result.ok ? "Confirmed and delegated." : ("Failed: " + (proposal.result.error || "error"));
        }
        return;
      }
      const card = document.createElement("div");
      card.className = "agent-proposal";
      card.dataset.status = proposal.status;
      const head = document.createElement("div");
      const strong = document.createElement("strong");
      strong.textContent = proposal.action;
      head.appendChild(strong);
      const status = document.createElement("span");
      status.className = "badge pending proposal-status";
      status.style.marginLeft = ".4rem";
      status.textContent = proposal.status;
      head.appendChild(status);
      card.appendChild(head);
      const summary = document.createElement("div");
      summary.textContent = proposal.summary || "";
      card.appendChild(summary);
      const detail = document.createElement("div");
      detail.className = "proposal-detail muted";
      detail.textContent = "Awaiting explicit operator confirmation.";
      card.appendChild(detail);
      if (proposal.status === "pending") {
        const actions = document.createElement("div");
        actions.className = "actions";
        const confirm = document.createElement("button");
        confirm.type = "button";
        confirm.className = "small primary";
        confirm.textContent = "Confirm";
        confirm.addEventListener("click", () => confirmProposal(proposal.id, true));
        const reject = document.createElement("button");
        reject.type = "button";
        reject.className = "small ghost";
        reject.textContent = "Reject";
        reject.addEventListener("click", () => confirmProposal(proposal.id, false));
        actions.appendChild(confirm);
        actions.appendChild(reject);
        card.appendChild(actions);
      }
      seenProposals[proposal.id] = card;
      const empty = messages.querySelector(".agent-empty");
      if (empty) empty.remove();
      messages.appendChild(card);
      scrollMessages();
    }

    async function confirmProposal(id, confirm) {
      try {
        const data = await postJson("/api/agent/confirm", {id: id, confirm: confirm});
        if (data.proposal) appendProposal(data.proposal);
        setModel(currentModel);
      } catch (err) {
        appendMessage({role: "assistant", text: err.message || "Confirmation failed", error: true});
      }
    }

    function renderState(state) {
      if (!state) return;
      if (state.session) {
        if (currentSession && state.session !== currentSession) clearConversation();
        currentSession = state.session;
      }
      if (state.model) setModel(state.model);
      (state.messages || []).forEach(appendMessage);
      (state.proposals || []).forEach(appendProposal);
      if (state.context) renderContext(state.context);
      if (typeof state.busy === "boolean") setBusy(state.busy);
      panel.classList.toggle("offline", state.running === false);
    }

    function renderReset(state) {
      clearConversation();
      setBusy(Boolean(state && typeof state.busy === "boolean" ? state.busy : false));
      if (state) {
        if (state.session) currentSession = state.session;
        if (state.model) setModel(state.model);
        panel.classList.toggle("offline", state.running === false);
        if (state.context) renderContext(state.context);
      }
    }

    function renderContext(context) {
      if (!contextLine) return;
      const bits = [];
      if (context.tab) bits.push(context.tab);
      if (context.title) bits.push(context.title);
      if (context.filters) {
        Object.keys(context.filters).sort().forEach((key) => {
          if (context.filters[key]) bits.push(key + "=" + context.filters[key]);
        });
      }
      contextLine.textContent = bits.length ? "Context: " + bits.join(" · ") : "Context synced";
    }

    async function syncContext() {
      const params = new URLSearchParams(window.location.search);
      const filters = {};
      ["status", "queue", "step", "type", "priority", "page", "page_size"].forEach((key) => {
        const value = params.get(key);
        if (value) filters[key] = value;
      });
      const headings = Array.from(document.querySelectorAll("main h2, main h3"))
        .slice(0, 8).map((node) => (node.textContent || "").trim()).filter(Boolean);
      const payload = {
        tab: document.body.dataset.tab || "",
        path: window.location.pathname,
        title: document.title,
        filters: filters,
        visible: headings,
        timezone: timezone
      };
      try {
        const data = await postJson("/api/agent/context", payload);
        renderContext(data.context || payload);
      } catch (err) {
        /* context sync is best-effort; the page stays usable without the sidebar */
      }
    }

    async function pollState() {
      try {
        const response = await fetch("/api/agent/state");
        if (!response.ok) return;
        renderState(await response.json());
      } catch (err) { /* retry later */ }
    }

    function connectEvents() {
      if (typeof window.EventSource === "undefined") return;
      const source = new EventSource("/api/agent/events");
      source.onopen = () => {
        panel.classList.remove("offline");
        setModel(currentModel);
      };
      source.onerror = () => {
        panel.classList.add("offline");
      };
      ["message", "proposal", "context", "status", "reset"].forEach((kind) => {
        source.addEventListener(kind, (event) => {
          let data = null;
          try { data = JSON.parse(event.data); } catch (err) { data = null; }
          if (!data) return;
          if (kind === "message") appendMessage(data);
          else if (kind === "proposal") {
            seenProposals[data.id] = seenProposals[data.id] || null;
            appendProposal(data);
          } else if (kind === "context") renderContext(data);
          else if (kind === "reset") renderReset(data);
          else if (kind === "status") {
            if (data.model) setModel(data.model);
            if (typeof data.busy === "boolean") setBusy(data.busy);
            panel.classList.toggle("offline", data.running === false);
          }
        });
      });
      source.addEventListener("closed", () => {
        panel.classList.add("offline");
        source.close();
      });
    }

    if (form && input) {
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (busy) return;
        const text = input.value.trim();
        if (!text) return;
        input.value = "";
        setBusy(true);
        try {
          const data = await postJson("/api/agent/message", {text: text});
          if (data.message) appendMessage(data.message);
          setModel(currentModel);
          if (data.pending === false) setBusy(false);
          window.setTimeout(pollState, 600);
        } catch (err) {
          setBusy(false);
          if (!input.value.trim()) input.value = text;
          appendMessage({role: "assistant", text: err.message || "Sidebar request failed", error: true});
          window.setTimeout(pollState, 0);
        }
      });
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
          event.preventDefault();
          if (!busy) form.dispatchEvent(new Event("submit", {cancelable: true, bubbles: true}));
        }
      });
    }
    if (resetButton) {
      resetButton.addEventListener("click", async () => {
        if (!window.confirm("Start a fresh Sofa Assistant session and clear this conversation?")) return;
        resetButton.disabled = true;
        try {
          const data = await postJson("/api/agent/reset", {});
          renderReset(data.state || data);
          await syncContext();
        } catch (err) {
          appendMessage({role: "assistant", text: err.message || "Session reset failed", error: true});
        } finally {
          resetButton.disabled = false;
        }
      });
    }
    setBusy(false);

    pollState();
    syncContext();
    connectEvents();
    document.querySelectorAll("form.filters select, form.filters input").forEach((el) => {
      el.addEventListener("change", () => window.setTimeout(syncContext, 100));
    });
    document.querySelectorAll("form.workflow-filter select").forEach((el) => {
      el.addEventListener("change", () => el.form.submit());
    });
  }

  function currentTimezone() {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
    } catch (err) {
      return "UTC";
    }
  }

  function parseTimestamp(raw) {
    if (!raw) return null;
    let text = String(raw).trim();
    if (/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(text)) {
      text = text.replace(" ", "T") + "Z";
    }
    const parsed = new Date(text);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }

  function initLocalTime() {
    const timezone = currentTimezone();
    const current = document.cookie.split(";").map((part) => part.trim()).find(
      (part) => part.startsWith("sofa_timezone="));
    document.cookie = "sofa_timezone=" + encodeURIComponent(timezone) + "; path=/; SameSite=Lax";
    if (decodeURIComponent((current || "").split("=")[1] || "") !== timezone &&
        !window.sessionStorage.getItem("sofa_timezone_reloaded")) {
      try { window.sessionStorage.setItem("sofa_timezone_reloaded", "1"); } catch (err) { /* ignore */ }
      window.location.reload();
      return timezone;
    }
    const formatter = new Intl.DateTimeFormat(undefined, {
      year: "numeric", month: "short", day: "2-digit",
      hour: "2-digit", minute: "2-digit", second: "2-digit"
    });
    document.querySelectorAll("time[data-timestamp]").forEach((node) => {
      const parsed = parseTimestamp(node.getAttribute("data-timestamp"));
      if (!parsed) return;
      node.textContent = formatter.format(parsed);
      node.title = timezone;
    });
    document.querySelectorAll("[data-title-timestamp]").forEach((node) => {
      const parsed = parseTimestamp(node.getAttribute("data-title-timestamp"));
      if (parsed) node.title = formatter.format(parsed) + " (" + timezone + ")";
    });
    return timezone;
  }

  function initPageSizeControls() {
    document.querySelectorAll("form.page-size-form select[name='page_size']").forEach((select) => {
      select.addEventListener("change", () => {
        if (select.form) select.form.submit();
      });
    });
  }

  function initBudgetEditors() {
    document.querySelectorAll("[data-budget-form]").forEach((form) => {
      const cell = form.closest("[data-budget-cell]");
      const display = cell ? cell.querySelector("[data-budget-display]") : null;
      const input = form.querySelector('input[name="budget"]');
      const cancel = form.querySelector("[data-budget-cancel]");
      const ok = form.querySelector("[data-budget-ok]");
      const error = form.querySelector("[data-budget-error]");
      if (!cell || !display || !input) return;
      const original = cell.dataset.budgetValue || input.value;
      const showError = (text) => { if (error) error.textContent = text || ""; };
      const open = () => {
        form.hidden = false;
        display.hidden = true;
        input.value = original;
        showError("");
        input.focus();
        input.select();
      };
      const close = () => {
        form.hidden = true;
        display.hidden = false;
        input.value = original;
        showError("");
      };
      display.addEventListener("click", open);
      if (cancel) cancel.addEventListener("click", close);
      input.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          close();
        }
      });
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const value = String(input.value || "").trim();
        const amount = Number(value);
        if (!value || !Number.isFinite(amount) || amount <= 0) {
          showError("Enter a positive USD amount.");
          return;
        }
        showError("");
        if (ok) ok.disabled = true;
        try {
          await postJson("/api/control", {action: "set-budget", budget: value});
          window.location.reload();
        } catch (err) {
          showError(err.message || "Budget update failed");
          if (ok) ok.disabled = false;
        }
      });
    });
  }

  function initPoolEditors() {
    document.querySelectorAll("[data-pool-form]").forEach((form) => {
      const cell = form.closest("[data-pool-cell]");
      const display = cell ? cell.querySelector("[data-pool-display]") : null;
      const input = form.querySelector('input[name="parallel_tasks"]');
      const cancel = form.querySelector("[data-pool-cancel]");
      const ok = form.querySelector("[data-pool-ok]");
      const error = form.querySelector("[data-pool-error]");
      if (!cell || !display || !input) return;
      const original = cell.dataset.poolValue || input.value;
      const showError = (text) => { if (error) error.textContent = text || ""; };
      const open = () => {
        form.hidden = false;
        display.hidden = true;
        input.value = original;
        showError("");
        input.focus();
        input.select();
      };
      const close = () => {
        form.hidden = true;
        display.hidden = false;
        input.value = original;
        showError("");
      };
      display.addEventListener("click", open);
      if (cancel) cancel.addEventListener("click", close);
      input.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          close();
        }
      });
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const value = String(input.value || "").trim();
        const count = Number(value);
        const maximum = Number(input.getAttribute("max") || "");
        if (!value || !Number.isInteger(count) || count < 1 || (Number.isFinite(maximum) && count > maximum)) {
          showError(Number.isFinite(maximum)
            ? "Enter a whole number from 1 to " + maximum + "."
            : "Enter a positive whole number.");
          return;
        }
        showError("");
        if (ok) ok.disabled = true;
        try {
          const pool = form.querySelector('input[name="pool"]');
          await postJson("/api/control", {action: "set-pool-parallel-tasks",
                                          pool: pool ? pool.value : "", parallel_tasks: value});
          window.location.reload();
        } catch (err) {
          showError(err.message || "Parallel tasks update failed");
          if (ok) ok.disabled = false;
        }
      });
    });
  }

  function initReleaseNotes() {
    const dialog = document.getElementById("release-notes-popup");
    const trigger = document.querySelector("[data-release-notes-generate]");
    const select = document.querySelector("[data-release-notes-time]");
    const content = dialog ? dialog.querySelector("[data-release-notes-content]") : null;
    const status = document.querySelector("[data-release-notes-status]");
    if (!dialog || !trigger || !select || !content) return;
    const closeButton = dialog.querySelector("[data-release-notes-close]");
    if (closeButton) closeButton.addEventListener("click", () => dialog.close());
    trigger.addEventListener("click", async () => {
      if (status) status.textContent = "Generating…";
      trigger.disabled = true;
      try {
        const response = await fetch("/api/release-notes?timeframe=" + encodeURIComponent(select.value),
                                     {headers: {"Accept": "text/html"}});
        const body = await response.text();
        if (!response.ok) throw new Error(body || ("Request failed (" + response.status + ")"));
        content.innerHTML = body;
        if (status) status.textContent = "";
        if (typeof dialog.showModal === "function") dialog.showModal();
        else dialog.setAttribute("open", "");
      } catch (err) {
        if (status) status.textContent = err.message || "Release notes generation failed";
      } finally {
        trigger.disabled = false;
      }
    });
  }

  function initItemPopup() {
    const dialog = document.getElementById("item-popup");
    if (!dialog) return;
    const fields = dialog.querySelector("[data-item-fields]");
    const title = dialog.querySelector("[data-item-title]");
    const summary = dialog.querySelector("[data-item-summary]");
    const description = dialog.querySelector("[data-item-description]");
    const notes = dialog.querySelector("[data-item-notes]");
    const guidance = dialog.querySelector("[data-item-guidance]");
    const links = dialog.querySelector("[data-item-links]");
    const history = dialog.querySelector("[data-item-history]");
    const metadata = dialog.querySelector("[data-item-metadata]");
    const status = dialog.querySelector("[data-item-status]");
    const reopen = dialog.querySelector("[data-item-reopen]");
    const prioritySelect = dialog.querySelector("[data-item-priority-form] select");
    const guidanceForm = dialog.querySelector("[data-item-guidance-form]");
    const priorityForm = dialog.querySelector("[data-item-priority-form]");
    const retroForm = dialog.querySelector("[data-item-retro-form]");
    let currentId = "";
    const say = (text, tone) => {
      if (!status) return;
      status.textContent = text || "";
      status.className = "item-popup-status" + (tone ? " " + tone : "");
    };
    const fillList = (node, entries, label) => {
      if (!node) return;
      node.replaceChildren();
      if (!entries || !entries.length) {
        const li = document.createElement("li");
        li.className = "muted";
        li.textContent = label || "None";
        node.appendChild(li);
        return;
      }
      entries.forEach((entry) => {
        const li = document.createElement("li");
        li.textContent = typeof entry === "string" ? entry : JSON.stringify(entry);
        node.appendChild(li);
      });
    };
    const setField = (label, value) => {
      if (!fields) return;
      const row = document.createElement("div");
      const dt = document.createElement("dt");
      dt.textContent = label;
      const dd = document.createElement("dd");
      dd.textContent = value || "—";
      row.appendChild(dt);
      row.appendChild(dd);
      fields.appendChild(row);
    };
    const renderItem = (item) => {
      currentId = item.id || "";
      if (title) title.textContent = item.title || item.id || "Item details";
      if (summary) summary.textContent = [
        item.id, item.status, item.type, item.priority_label,
        item.next_step ? ("next: " + item.next_step) : "", item.assignee ? ("assignee: " + item.assignee) : ""
      ].filter(Boolean).join(" · ");
      if (fields) {
        fields.replaceChildren();
        setField("ID", item.id);
        setField("Status", item.status);
        setField("Type", item.type);
        setField("Priority", item.priority_label);
        setField("Assignee", item.assignee);
        setField("Queue", item.queue);
        setField("Next step", item.next_step);
        setField("Parent", item.parent);
        setField("Duplicate of", item.duplicate_of);
        setField("Created", item.created_at);
        setField("Updated", item.updated_at);
        setField("Closed", item.closed_at);
        setField("Close reason", item.close_reason);
        setField("Labels", (item.labels || []).join(", "));
      }
      if (description) description.textContent = item.description || "No description.";
      fillList(notes, item.notes || [], "No previous-step comments.");
      fillList(guidance, (item.guidance || []).map((entry) => {
        const who = entry.actor ? "[" + entry.actor + "] " : "";
        const when = entry.at ? entry.at + " " : "";
        return when + who + (entry.text || "");
      }), "No operator guidance yet.");
      fillList(links, (item.links || []).map((link) => {
        const titlePart = link.title ? " — " + link.title : "";
        const statePart = link.status ? " (" + link.status + ")" : "";
        return link.type + ": " + link.target + titlePart + statePart;
      }), "No linked items.");
      if (history) {
        history.replaceChildren();
        if (!item.history || !item.history.length) {
          const empty = document.createElement("div");
          empty.className = "muted";
          empty.textContent = "No recorded history.";
          history.appendChild(empty);
        } else {
          const table = document.createElement("table");
          const thead = document.createElement("thead");
          thead.innerHTML = "<tr><th>time</th><th>event</th><th>actor</th><th>details</th></tr>";
          table.appendChild(thead);
          const tbody = document.createElement("tbody");
          item.history.forEach((event) => {
            const tr = document.createElement("tr");
            const details = Object.assign({}, event);
            delete details.at; delete details.event; delete details.actor;
            delete details.master_sha256; delete details.state_sha256;
            [event.at || "", event.event || "", event.actor || "", JSON.stringify(details)]
              .forEach((value) => {
                const td = document.createElement("td");
                td.textContent = typeof value === "string" ? value : String(value);
                tr.appendChild(td);
              });
            tbody.appendChild(tr);
          });
          table.appendChild(tbody);
          history.appendChild(table);
        }
      }
      if (metadata) metadata.textContent = JSON.stringify(item.metadata || {}, null, 2);
      if (prioritySelect) prioritySelect.value = String(item.priority || "2").split("-")[0];
      if (reopen) reopen.hidden = String(item.status || "") !== "closed";
      dialog.querySelectorAll("[data-item-id-input]").forEach((input) => { input.value = currentId; });
      say("", "");
    };
    const open = async (itemId) => {
      say("Loading…", "");
      if (!dialog.open) {
        if (typeof dialog.showModal === "function") dialog.showModal(); else dialog.setAttribute("open", "");
      }
      try {
        const response = await fetch("/api/item/" + encodeURIComponent(itemId), {headers: {"Accept": "application/json"}});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Could not load item");
        renderItem(data);
      } catch (err) {
        if (title) title.textContent = "Item details";
        if (description) description.textContent = "";
        say(err.message || "Could not load item", "error");
      }
    };
    document.querySelectorAll("tr[data-item-id]").forEach((row) => {
      const itemId = row.getAttribute("data-item-id") || "";
      if (!itemId) return;
      row.addEventListener("click", () => open(itemId));
      row.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          open(itemId);
        }
      });
    });
    dialog.querySelectorAll("[data-item-close]").forEach((button) => {
      button.addEventListener("click", () => dialog.close ? dialog.close() : dialog.removeAttribute("open"));
    });
    if (guidanceForm) {
      guidanceForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const text = String((guidanceForm.querySelector("textarea") || {}).value || "").trim();
        if (!text) { say("Write a comment or instruction first.", "error"); return; }
        try {
          await postJson("/api/control", {action: "guidance", item: currentId, text: text});
          window.location.reload();
        } catch (err) { say(err.message || "Guidance failed", "error"); }
      });
    }
    if (priorityForm) {
      priorityForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        try {
          await postJson("/api/control", {action: "set-priority", item: currentId,
                                          priority: prioritySelect ? prioritySelect.value : "2"});
          window.location.reload();
        } catch (err) { say(err.message || "Priority update failed", "error"); }
      });
    }
    if (reopen) {
      reopen.addEventListener("click", async () => {
        try {
          await postJson("/api/control", {action: "reopen", item: currentId, reason: "reopened from dashboard"});
          window.location.reload();
        } catch (err) { say(err.message || "Reopen failed", "error"); }
      });
    }
    if (retroForm) {
      retroForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const reason = String((retroForm.querySelector('input[name="reason"]') || {}).value || "").trim();
        const human = String((retroForm.querySelector('input[name="human"]') || {}).value || "").trim();
        if (!reason) { say("Write a retrospective request first.", "error"); return; }
        try {
          await postJson("/api/control", {action: "retrospective", item: currentId, reason: reason, human: human});
          window.location.reload();
        } catch (err) { say(err.message || "Retrospective request failed", "error"); }
      });
    }
  }

  function initNewIssueForm() {
    document.querySelectorAll("[data-new-issue-form]").forEach((form) => {
      const titleInput = form.querySelector('input[name="title"]');
      const descriptionInput = form.querySelector('textarea[name="description"]');
      const submit = form.querySelector('button[type="submit"]');
      const status = form.querySelector("[data-new-issue-status]");
      const showStatus = (text, tone) => {
        if (!status) return;
        status.textContent = text || "";
        status.className = "new-issue-status" + (tone ? " " + tone : "");
      };
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const title = String(titleInput ? titleInput.value : "").trim();
        const description = String(descriptionInput ? descriptionInput.value : "").trim();
        if (!title) {
          showStatus("Enter a title.", "error");
          if (titleInput) titleInput.focus();
          return;
        }
        if (!description) {
          showStatus("Enter a description.", "error");
          if (descriptionInput) descriptionInput.focus();
          return;
        }
        showStatus("Creating issue…", "");
        if (submit) submit.disabled = true;
        try {
          const data = await postJson("/api/control", {
            action: "create-issue", title: title, description: description
          });
          const state = data.state || {};
          const issueId = state.id || data.id || "";
          showStatus((state.reused ? "Existing issue updated: " : "Created issue: ") +
                     (issueId || "new issue"), "ok");
          if (titleInput) titleInput.value = "";
          if (descriptionInput) descriptionInput.value = "";
        } catch (err) {
          showStatus(err.message || "Issue creation failed", "error");
        } finally {
          if (submit) submit.disabled = false;
        }
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initLocalTime();
    initCharts();
    initAgent();
    initItemPopup();
    initReleaseNotes();
    initNewIssueForm();
    initBudgetEditors();
    initPoolEditors();
    initPageSizeControls();
  });
  window.addEventListener("pageshow", () => {
    if (typeof window.Chart !== "undefined") initCharts();
  });
})();
