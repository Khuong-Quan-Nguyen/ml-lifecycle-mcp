const els = {
  values: document.getElementById("values"),
  horizon: document.getElementById("horizon"),
  seasonal: document.getElementById("seasonal"),
  run: document.getElementById("run"),
  error: document.getElementById("error"),
  result: document.getElementById("result"),
  resultMethod: document.getElementById("result-method"),
  resultForecast: document.getElementById("result-forecast"),
  resultInterval: document.getElementById("result-interval"),
  chart: document.getElementById("chart"),
  chartEmpty: document.getElementById("chart-empty"),
  log: document.getElementById("log"),
  logEmpty: document.getElementById("log-empty"),
  connDot: document.getElementById("conn-dot"),
};

function parseValues(raw) {
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter((s) => s.length > 0)
    .map(Number);
}

function showError(message) {
  els.error.textContent = message;
  els.error.hidden = false;
}

function clearError() {
  els.error.hidden = true;
  els.error.textContent = "";
}

async function runForecast() {
  clearError();
  const values = parseValues(els.values.value);
  const horizon = parseInt(els.horizon.value, 10);
  const seasonalRaw = els.seasonal.value.trim();
  const seasonal_periods = seasonalRaw ? parseInt(seasonalRaw, 10) : null;

  if (values.some((v) => Number.isNaN(v)) || values.length === 0) {
    showError("series must be a comma-separated list of numbers");
    return;
  }
  if (!Number.isInteger(horizon) || horizon < 1) {
    showError("horizon must be a positive integer");
    return;
  }

  els.run.disabled = true;
  els.run.querySelector(".run-btn__label").textContent = "running…";

  try {
    const res = await fetch("/api/forecast", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ values, horizon, seasonal_periods }),
    });
    const data = await res.json();
    setConn(true);

    if (!res.ok) {
      showError(data.error || "forecast failed");
      return;
    }

    renderResult(values, data);
    drawChart(values, data);
    await refreshLog();
  } catch (err) {
    setConn(false);
    showError("could not reach the server — is it running?");
  } finally {
    els.run.disabled = false;
    els.run.querySelector(".run-btn__label").textContent = "run forecast";
  }
}

function setConn(ok) {
  els.connDot.classList.toggle("is-down", !ok);
}

function renderResult(values, data) {
  els.result.hidden = false;
  els.resultMethod.textContent = data.method;
  els.resultForecast.textContent = data.forecast.map((v) => v.toFixed(2)).join(", ");
  els.resultInterval.textContent =
    "[" +
    data.lower_80.map((v) => v.toFixed(1)).join(",") +
    "] – [" +
    data.upper_80.map((v) => v.toFixed(1)).join(",") +
    "]";
}

function drawChart(history, data) {
  els.chartEmpty.hidden = true;
  const canvas = els.chart;
  const ctx = canvas.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  const cssWidth = canvas.clientWidth || 900;
  const cssHeight = 260;
  canvas.width = cssWidth * dpr;
  canvas.height = cssHeight * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cssWidth, cssHeight);

  const all = [...history, ...data.upper_80, ...data.lower_80, ...data.forecast];
  const min = Math.min(...all);
  const max = Math.max(...all);
  const pad = (max - min) * 0.12 || 1;
  const yMin = min - pad;
  const yMax = max + pad;

  const marginLeft = 40;
  const marginRight = 12;
  const marginTop = 14;
  const marginBottom = 24;
  const plotW = cssWidth - marginLeft - marginRight;
  const plotH = cssHeight - marginTop - marginBottom;

  const totalPoints = history.length + data.forecast.length;
  const xFor = (i) => marginLeft + (i / (totalPoints - 1)) * plotW;
  const yFor = (v) => marginTop + (1 - (v - yMin) / (yMax - yMin)) * plotH;

  // gridlines + y labels
  ctx.strokeStyle = "#262e3d";
  ctx.fillStyle = "#576076";
  ctx.font = "11px IBM Plex Mono, ui-monospace, monospace";
  ctx.lineWidth = 1;
  const steps = 4;
  for (let s = 0; s <= steps; s++) {
    const v = yMin + ((yMax - yMin) * s) / steps;
    const y = yFor(v);
    ctx.beginPath();
    ctx.moveTo(marginLeft, y);
    ctx.lineTo(cssWidth - marginRight, y);
    ctx.stroke();
    ctx.fillText(v.toFixed(0), 4, y + 3);
  }

  // confidence band (forecast segment only)
  const fStartIdx = history.length - 1;
  ctx.beginPath();
  ctx.moveTo(xFor(fStartIdx), yFor(history[history.length - 1]));
  data.upper_80.forEach((v, i) => ctx.lineTo(xFor(fStartIdx + 1 + i), yFor(v)));
  for (let i = data.lower_80.length - 1; i >= 0; i--) {
    ctx.lineTo(xFor(fStartIdx + 1 + i), yFor(data.lower_80[i]));
  }
  ctx.closePath();
  ctx.fillStyle = "rgba(240, 168, 104, 0.16)";
  ctx.fill();

  // history line
  ctx.beginPath();
  history.forEach((v, i) => {
    const x = xFor(i);
    const y = yFor(v);
    i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  });
  ctx.strokeStyle = "#7c93c9";
  ctx.lineWidth = 2;
  ctx.stroke();

  // forecast line (connected to last history point)
  ctx.beginPath();
  ctx.moveTo(xFor(fStartIdx), yFor(history[history.length - 1]));
  data.forecast.forEach((v, i) => ctx.lineTo(xFor(fStartIdx + 1 + i), yFor(v)));
  ctx.strokeStyle = "#f0a868";
  ctx.lineWidth = 2;
  ctx.stroke();

  // "now" divider
  const nowX = xFor(fStartIdx);
  ctx.setLineDash([3, 4]);
  ctx.strokeStyle = "#576076";
  ctx.beginPath();
  ctx.moveTo(nowX, marginTop);
  ctx.lineTo(nowX, cssHeight - marginBottom);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = "#8792a6";
  ctx.fillText("→ forecast", nowX + 6, marginTop + 10);
}

function fmtTime(iso) {
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour12: false }) + "." + String(d.getMilliseconds()).padStart(3, "0");
}

async function refreshLog() {
  try {
    const res = await fetch("/api/audit?limit=15");
    if (!res.ok) return;
    const { entries } = await res.json();
    setConn(true);
    if (entries.length === 0) return;

    els.logEmpty.hidden = true;
    els.log.querySelectorAll(".log__row").forEach((n) => n.remove());

    for (const e of entries) {
      const row = document.createElement("div");
      row.className = "log__row";

      const detail =
        e.status === "error"
          ? e.error
          : e.output_summary
          ? Object.entries(e.output_summary)
              .map(([k, v]) => `${k}=${v}`)
              .join(" ")
          : "";

      row.innerHTML = `
        <span class="log__status ${e.status === "error" ? "is-error" : ""}"></span>
        <span class="log__time">${fmtTime(e.timestamp)}</span>
        <span class="log__tool">${e.tool}</span>
        <span class="log__duration">${e.duration_ms.toFixed(1)}ms</span>
        <span class="log__detail">${detail}</span>
      `;
      els.log.appendChild(row);
    }
  } catch (err) {
    setConn(false);
  }
}

els.run.addEventListener("click", runForecast);
els.values.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) runForecast();
});

refreshLog();
setInterval(refreshLog, 5000);
