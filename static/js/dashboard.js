/* ── Dashboard JS ── */

const API = {
  status:   "/api/status",
  history:  "/api/history",
  check:    "/api/check",
  settings: "/api/settings",
};

let autoInterval  = 60;   // seconds (fetched from server)
let countdown     = 60;
let countdownTimer = null;

// ── Helpers ──────────────────────────────────────────────────────────────────

function statusClass(ok) {
  return ok ? "badge-ok" : "badge-fail";
}

function statusLabel(ok) {
  return ok ? "UP" : "DOWN";
}

function fmtMs(ms) {
  return ms != null ? `${ms} ms` : "—";
}

function fmtLoss(pct) {
  return pct != null ? `${pct}%` : "—";
}

function fmtTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function pill(ok, label) {
  const cls = ok ? "badge-ok" : "badge-fail";
  return `<span class="status-pill ${cls}">${label ?? (ok ? "UP" : "DOWN")}</span>`;
}

// ── Render top cards ─────────────────────────────────────────────────────────

function renderSummaryCards(data) {
  const overall = data.overall ?? "down";
  const badge   = document.getElementById("overall-badge");
  badge.className = `badge px-3 py-2 fs-6 ${overall}`;
  badge.textContent = overall.toUpperCase();

  // Internet
  const iOk = data.internet?.status === "ok";
  setCard("card-internet", "status-internet", iOk);

  // WAN
  const wOk = data.wan?.status === "ok";
  setCard("card-wan", "status-wan", wOk);

  // DNS
  const dnsOk = data.internet?.dns?.some(d => d.success) ?? false;
  setCard("card-dns", "status-dns", dnsOk);

  // HTTP
  const httpOk = data.internet?.http?.some(h => h.success) ?? false;
  setCard("card-http", "status-http", httpOk);

  // Last updated
  document.getElementById("last-updated").textContent =
    "Last updated: " + fmtTime(data.timestamp);
}

function setCard(cardId, textId, ok) {
  const card = document.getElementById(cardId);
  const text = document.getElementById(textId);
  card.className = `card status-card h-100 status-${ok ? "ok" : "down"}`;
  text.textContent = ok ? "UP" : "DOWN";
}

// ── Render detail tables ──────────────────────────────────────────────────────

function renderPingTable(rows) {
  const tbody = document.querySelector("#table-ping tbody");
  tbody.innerHTML = "";
  (rows ?? []).forEach(r => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${r.name}</td>
      <td class="text-muted">${r.host}</td>
      <td>${fmtMs(r.avg_ms)}</td>
      <td>${fmtLoss(r.packet_loss_pct)}</td>
      <td>${pill(r.success)}</td>
    `;
    tbody.appendChild(tr);
  });
}

function renderHttpTable(rows) {
  const tbody = document.querySelector("#table-http tbody");
  tbody.innerHTML = "";
  (rows ?? []).forEach(r => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${r.name}</td>
      <td class="text-muted small" style="max-width:160px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${r.url}</td>
      <td>${fmtMs(r.latency_ms)}</td>
      <td>${r.status_code ?? "—"}</td>
      <td>${pill(r.success)}</td>
    `;
    tbody.appendChild(tr);
  });
}

function renderDnsTable(rows) {
  const tbody = document.querySelector("#table-dns tbody");
  tbody.innerHTML = "";
  (rows ?? []).forEach(r => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${r.name}</td>
      <td class="text-muted">${r.ip ?? "—"}</td>
      <td>${fmtMs(r.latency_ms)}</td>
      <td>${pill(r.success)}</td>
    `;
    tbody.appendChild(tr);
  });
}

function renderWanDetail(wan) {
  const box = document.getElementById("wan-detail");
  if (!wan) { box.innerHTML = '<p class="text-muted mb-0">No data yet.</p>'; return; }
  const gw = wan.gateway ?? {};
  const ok = wan.status === "ok";
  box.innerHTML = `
    <div class="wan-row mb-2">
      <div class="wan-item">
        <label>Gateway IP</label>
        <span>${gw.gateway_ip ?? "—"}</span>
      </div>
      <div class="wan-item">
        <label>Status</label>
        <span>${pill(ok, ok ? "REACHABLE" : "UNREACHABLE")}</span>
      </div>
      <div class="wan-item">
        <label>Avg RTT</label>
        <span>${fmtMs(gw.avg_ms)}</span>
      </div>
      <div class="wan-item">
        <label>Packet Loss</label>
        <span>${fmtLoss(gw.packet_loss_pct)}</span>
      </div>
    </div>
    ${gw.error ? `<p class="text-danger small mb-0"><i class="bi bi-exclamation-circle me-1"></i>${gw.error}</p>` : ""}
  `;
}

// ── Render history ────────────────────────────────────────────────────────────

function renderHistory(rows) {
  const tbody = document.querySelector("#table-history tbody");
  tbody.innerHTML = "";
  (rows ?? []).forEach(r => {
    const iOk = r.internet?.status === "ok";
    const wOk = r.wan?.status === "ok";
    const dOk = r.internet?.dns?.some(d => d.success) ?? false;
    const hOk = r.internet?.http?.some(h => h.success) ?? false;
    const overall = r.overall ?? "down";
    const overallClass = overall === "ok" ? "badge-ok" : overall === "degraded" ? "badge-warn" : "badge-fail";
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="text-muted">${fmtTime(r.timestamp)}</td>
      <td><span class="status-pill ${overallClass}">${overall.toUpperCase()}</span></td>
      <td>${pill(iOk)}</td>
      <td>${pill(wOk)}</td>
      <td>${pill(dOk)}</td>
      <td>${pill(hOk)}</td>
    `;
    tbody.appendChild(tr);
  });
}

// ── API calls ─────────────────────────────────────────────────────────────────

async function fetchStatus() {
  try {
    const res = await fetch(API.status);
    if (res.status === 202) return; // No data yet
    const data = await res.json();
    renderSummaryCards(data);
    renderPingTable(data.internet?.ping);
    renderHttpTable(data.internet?.http);
    renderDnsTable(data.internet?.dns);
    renderWanDetail(data.wan);
  } catch (e) {
    console.error("fetchStatus:", e);
  }
}

async function fetchHistory() {
  try {
    const res = await fetch(API.history + "?limit=20");
    const data = await res.json();
    renderHistory(data);
  } catch (e) {
    console.error("fetchHistory:", e);
  }
}

async function triggerCheck() {
  const btn = document.getElementById("btn-check");
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Checking…';
  document.getElementById("spinner-overlay").classList.remove("d-none");

  try {
    await fetch(API.check, { method: "POST" });
    // Poll until new result arrives (up to 30s)
    for (let i = 0; i < 30; i++) {
      await sleep(1000);
      await fetchStatus();
      await fetchHistory();
    }
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<i class="bi bi-play-circle me-1"></i>Check Now';
    document.getElementById("spinner-overlay").classList.add("d-none");
  }
}

async function saveInterval() {
  const val = parseInt(document.getElementById("input-interval").value, 10);
  if (isNaN(val) || val < 10) {
    alert("Minimum interval is 10 seconds.");
    return;
  }
  try {
    const res = await fetch(API.settings, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ interval_seconds: val }),
    });
    const data = await res.json();
    if (data.error) { alert(data.error); return; }
    autoInterval = val;
    countdown = val;
    alert(`Auto-check interval set to ${val}s`);
  } catch (e) {
    alert("Failed to update settings.");
  }
}

async function loadSettings() {
  try {
    const res = await fetch(API.settings);
    const data = await res.json();
    autoInterval = data.interval_seconds ?? 60;
    document.getElementById("input-interval").value = autoInterval;
    countdown = autoInterval;
  } catch (e) {
    console.error("loadSettings:", e);
  }
}

// ── Countdown timer ───────────────────────────────────────────────────────────

function startCountdown() {
  if (countdownTimer) clearInterval(countdownTimer);
  countdown = autoInterval;
  countdownTimer = setInterval(async () => {
    countdown--;
    document.getElementById("countdown").textContent = `${countdown}s`;
    if (countdown <= 0) {
      countdown = autoInterval;
      await fetchStatus();
      await fetchHistory();
    }
  }, 1000);
}

// ── Utils ─────────────────────────────────────────────────────────────────────

function sleep(ms) {
  return new Promise(r => setTimeout(r, ms));
}

// ── Init ──────────────────────────────────────────────────────────────────────

document.getElementById("btn-check").addEventListener("click", async () => {
  await triggerCheck();
  countdown = autoInterval; // reset countdown after manual check
});

document.getElementById("btn-save-interval").addEventListener("click", saveInterval);

(async () => {
  await loadSettings();
  await fetchStatus();
  await fetchHistory();
  startCountdown();
})();
