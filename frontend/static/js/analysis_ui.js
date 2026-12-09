/**
 * Post-game AI Analysis & Coach UI: evaluation bar, SVG eval chart, accuracy metrics,
 * move-by-move breakdown, and personalized coaching suggestions.
 */
window.AnalysisUI = (() => {
  function updateEvalBar(winProbWhite, displayScore) {
    const fill = document.getElementById("evalBarWhite");
    const topLabel = document.getElementById("evalLabelTop");
    const bottomLabel = document.getElementById("evalLabelBottom");
    if (!fill) return;

    const pct = Math.max(4, Math.min(96, Number(winProbWhite ?? 50)));
    fill.style.height = `${pct}%`;

    if (pct >= 50) {
      bottomLabel.textContent = displayScore || "0.00";
      bottomLabel.classList.remove("d-none");
      topLabel.classList.add("d-none");
    } else {
      topLabel.textContent = displayScore || "0.00";
      topLabel.classList.remove("d-none");
      bottomLabel.classList.add("d-none");
    }
  }

  function renderEvalChart(moves) {
    if (!moves || !moves.length) {
      return '<div class="text-secondary small">No moves to plot.</div>';
    }
    const width = 560;
    const height = 110;
    const midY = height / 2;
    const points = moves.map((m, idx) => {
      const x = moves.length === 1 ? width / 2 : (idx / (moves.length - 1)) * width;
      const wp = Number(m.win_prob_white ?? 50);
      const y = height - (wp / 100) * height;
      return { x: x.toFixed(1), y: y.toFixed(1), cls: m.classification };
    });

    const polyline = points.map((p) => `${p.x},${p.y}`).join(" ");
    const areaPath = `M 0,${midY} L ${points.map((p) => `${p.x},${p.y}`).join(" L ")} L ${width},${midY} Z`;

    const dots = points
      .filter((p) => p.cls === "blunder" || p.cls === "mistake" || p.cls === "excellent")
      .map((p) => {
        const color = p.cls === "blunder" ? "#ef4444" : p.cls === "mistake" ? "#f97316" : "#10b981";
        return `<circle cx="${p.x}" cy="${p.y}" r="3.5" fill="${color}" stroke="#0b0f17" stroke-width="1"/>`;
      })
      .join("");

    return `
      <svg viewBox="0 0 ${width} ${height}" class="w-100" style="height:110px;background:#0f1623;border-radius:10px;border:1px solid rgba(148,163,184,0.14)">
        <line x1="0" y1="${midY}" x2="${width}" y2="${midY}" stroke="rgba(148,163,184,0.28)" stroke-dasharray="4 4"/>
        <path d="${areaPath}" fill="rgba(248,250,252,0.14)"/>
        <polyline fill="none" stroke="#10b981" stroke-width="2" points="${polyline}"/>
        ${dots}
      </svg>
    `;
  }

  function renderReport(report, onSelectPly) {
    const container = document.getElementById("analysisReportBody");
    if (!container) return;

    const w = report.summary?.white || {};
    const b = report.summary?.black || {};
    const phases = report.phases || {};

    const suggestionsHtml = (report.improvement_suggestions || [])
      .map(
        (tip) => `
          <li class="list-group-item bg-transparent text-light border-secondary border-opacity-25 px-0 py-2 small">
            <i class="bi bi-lightbulb-fill text-warning me-2"></i>${escapeHtml(tip)}
          </li>`
      )
      .join("");

    const movesHtml = (report.moves || [])
      .map((m) => {
        const prefix = m.color === "white" ? `${m.move_number}.` : `${m.move_number}...`;
        const better =
          m.best_move_san && m.best_move_uci !== m.uci
            ? `<span class="text-info ms-2 small">Best: <strong>${escapeHtml(m.best_move_san)}</strong></span>`
            : "";
        return `
          <div class="p-2 rounded mb-2 analysis-ply-item" data-ply="${m.ply}"
               style="background:rgba(15,23,42,0.55);border:1px solid rgba(148,163,184,0.12);cursor:pointer;">
            <div class="d-flex justify-content-between align-items-center mb-1">
              <div>
                <span class="mono-font fw-bold me-2">${prefix} ${escapeHtml(m.san)}</span>
                <span class="badge-cls badge-cls-${m.classification}">${m.classification}</span>
                ${better}
              </div>
              <span class="mono-font small text-secondary">${escapeHtml(m.display_score)}</span>
            </div>
            <div class="small text-secondary">${escapeHtml(m.explanation)}</div>
          </div>`;
      })
      .join("");

    container.innerHTML = `
      <div class="row g-3 mb-3">
        <div class="col-md-6">
          <div class="p-3 rounded" style="background:#0f1623;border:1px solid rgba(148,163,184,0.14)">
            <div class="d-flex justify-content-between align-items-center mb-2">
              <span class="fw-semibold">White Accuracy</span>
              <span class="fs-4 fw-bold text-light">${w.accuracy ?? 0}%</span>
            </div>
            <div class="d-flex flex-wrap gap-2 small">
              <span class="badge-cls badge-cls-excellent">Excellent: ${w.excellent ?? 0}</span>
              <span class="badge-cls badge-cls-good">Good: ${w.good ?? 0}</span>
              <span class="badge-cls badge-cls-inaccuracy">Inacc: ${w.inaccuracy ?? 0}</span>
              <span class="badge-cls badge-cls-mistake">Mistake: ${w.mistake ?? 0}</span>
              <span class="badge-cls badge-cls-blunder">Blunder: ${w.blunder ?? 0}</span>
            </div>
          </div>
        </div>
        <div class="col-md-6">
          <div class="p-3 rounded" style="background:#0f1623;border:1px solid rgba(148,163,184,0.14)">
            <div class="d-flex justify-content-between align-items-center mb-2">
              <span class="fw-semibold">Black Accuracy</span>
              <span class="fs-4 fw-bold text-light">${b.accuracy ?? 0}%</span>
            </div>
            <div class="d-flex flex-wrap gap-2 small">
              <span class="badge-cls badge-cls-excellent">Excellent: ${b.excellent ?? 0}</span>
              <span class="badge-cls badge-cls-good">Good: ${b.good ?? 0}</span>
              <span class="badge-cls badge-cls-inaccuracy">Inacc: ${b.inaccuracy ?? 0}</span>
              <span class="badge-cls badge-cls-mistake">Mistake: ${b.mistake ?? 0}</span>
              <span class="badge-cls badge-cls-blunder">Blunder: ${b.blunder ?? 0}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="mb-3">
        <div class="small text-secondary fw-semibold mb-1">Evaluation Swing Across Game</div>
        ${renderEvalChart(report.moves || [])}
      </div>

      <div class="row g-2 mb-3 text-center">
        <div class="col-4">
          <div class="p-2 rounded" style="background:#0f1623;border:1px solid rgba(148,163,184,0.12)">
            <div class="small text-secondary">Opening ACPL</div>
            <div class="fw-bold mono-font">${phases.opening ?? "—"}</div>
          </div>
        </div>
        <div class="col-4">
          <div class="p-2 rounded" style="background:#0f1623;border:1px solid rgba(148,163,184,0.12)">
            <div class="small text-secondary">Middlegame ACPL</div>
            <div class="fw-bold mono-font">${phases.middlegame ?? "—"}</div>
          </div>
        </div>
        <div class="col-4">
          <div class="p-2 rounded" style="background:#0f1623;border:1px solid rgba(148,163,184,0.12)">
            <div class="small text-secondary">Endgame ACPL</div>
            <div class="fw-bold mono-font">${phases.endgame ?? "—"}</div>
          </div>
        </div>
      </div>

      <div class="mb-3 p-3 rounded" style="background:#0f1623;border:1px solid rgba(245,158,11,0.28)">
        <div class="fw-semibold text-warning mb-1"><i class="bi bi-stars me-1"></i>Personalized AI Coaching Suggestions</div>
        <ul class="list-group list-group-flush">${suggestionsHtml}</ul>
      </div>

      <div>
        <div class="small text-secondary fw-semibold mb-2">Move-by-Move Breakdown (click any move to preview board)</div>
        <div style="max-height:290px;overflow-y:auto;">${movesHtml}</div>
      </div>
    `;

    container.querySelectorAll(".analysis-ply-item").forEach((el) => {
      el.addEventListener("click", () => {
        const ply = parseInt(el.dataset.ply, 10);
        if (onSelectPly) onSelectPly(ply);
      });
    });
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  return { updateEvalBar, renderReport };
})();
