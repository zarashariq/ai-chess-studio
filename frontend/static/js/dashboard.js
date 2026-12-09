/**
 * Stats Dashboard UI: W/L/D KPIs, rating, difficulty breakdown, and match history.
 */
window.DashboardUI = (() => {
  async function loadAndRender(onAnalyzeMatch) {
    const root = document.getElementById("dashboardView");
    if (!root) return;
    root.innerHTML = `<div class="text-center py-5 text-secondary"><div class="spinner-border spinner-border-sm me-2"></div>Loading statistics...</div>`;

    try {
      const { stats } = await window.ChessAPI.dashboard();
      render(root, stats, onAnalyzeMatch);
    } catch (err) {
      root.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
    }
  }

  function render(root, stats, onAnalyzeMatch) {
    const diffRows = ["beginner", "intermediate", "advanced", "expert"]
      .map((key) => {
        const b = stats.by_difficulty?.[key] || { wins: 0, losses: 0, draws: 0 };
        const total = b.wins + b.losses + b.draws;
        return `
          <tr>
            <td class="text-capitalize fw-semibold">${key}</td>
            <td class="text-success fw-bold">${b.wins}</td>
            <td class="text-danger fw-bold">${b.losses}</td>
            <td class="text-warning fw-bold">${b.draws}</td>
            <td class="text-secondary">${total}</td>
          </tr>`;
      })
      .join("");

    const matchesHtml = (stats.recent_matches || []).length
      ? stats.recent_matches
          .map((m) => {
            const badgeClass =
              m.outcome_for_user === "win"
                ? "bg-success"
                : m.outcome_for_user === "loss"
                ? "bg-danger"
                : m.outcome_for_user === "draw"
                ? "bg-warning text-dark"
                : "bg-secondary";
            const outcomeLabel = m.outcome_for_user ? m.outcome_for_user.toUpperCase() : m.result;
            const dateStr = new Date(m.created_at).toLocaleString();
            return `
              <tr>
                <td><span class="badge bg-dark border border-secondary text-capitalize">${escapeHtml(m.mode.replace("_", " "))}</span></td>
                <td class="small">${escapeHtml(m.white_name)} <span class="text-secondary">vs</span> ${escapeHtml(m.black_name)}</td>
                <td><span class="badge ${badgeClass}">${escapeHtml(outcomeLabel)}</span> <span class="mono-font small text-secondary ms-1">${escapeHtml(m.result)}</span></td>
                <td class="small text-capitalize text-secondary">${escapeHtml((m.termination || "").replaceAll("_", " "))}</td>
                <td class="mono-font small">${m.moves_count}</td>
                <td class="small text-secondary">${escapeHtml(dateStr)}</td>
                <td class="text-end">
                  <button class="btn btn-sm btn-outline-info btn-analyze-saved" data-uuid="${escapeHtml(m.game_uuid)}">
                    <i class="bi bi-graph-up-arrow me-1"></i>Analyze
                  </button>
                </td>
              </tr>`;
          })
          .join("")
      : `<tr><td colspan="7" class="text-center text-secondary py-4">No completed matches yet. Play a game vs Stockfish or 2P Local to populate your history!</td></tr>`;

    root.innerHTML = `
      <div class="row g-2 mb-3">
        <div class="col-6 col-md-4 col-lg-2">
          <div class="kpi-card">
            <div class="small text-secondary">Rating</div>
            <div class="kpi-value text-info mono-font">${stats.rating}</div>
          </div>
        </div>
        <div class="col-6 col-md-4 col-lg-2">
          <div class="kpi-card">
            <div class="small text-secondary">Wins</div>
            <div class="kpi-value text-success mono-font">${stats.wins}</div>
          </div>
        </div>
        <div class="col-6 col-md-4 col-lg-2">
          <div class="kpi-card">
            <div class="small text-secondary">Losses</div>
            <div class="kpi-value text-danger mono-font">${stats.losses}</div>
          </div>
        </div>
        <div class="col-6 col-md-4 col-lg-2">
          <div class="kpi-card">
            <div class="small text-secondary">Draws</div>
            <div class="kpi-value text-warning mono-font">${stats.draws}</div>
          </div>
        </div>
        <div class="col-6 col-md-4 col-lg-2">
          <div class="kpi-card">
            <div class="small text-secondary">Win Rate</div>
            <div class="kpi-value text-light mono-font">${stats.win_rate}%</div>
          </div>
        </div>
        <div class="col-6 col-md-4 col-lg-2">
          <div class="kpi-card">
            <div class="small text-secondary">Puzzles / Openings</div>
            <div class="kpi-value text-light mono-font">${stats.puzzles_solved} <span class="fs-6 text-secondary">/ ${stats.openings_completed}</span></div>
          </div>
        </div>
      </div>

      <div class="row g-4">
        <div class="col-lg-4">
          <div class="glass-card h-100">
            <div class="card-header-bar">
              <span><i class="bi bi-cpu me-2 text-emerald"></i>Record vs AI Difficulty</span>
            </div>
            <div class="p-3">
              <table class="table table-dark table-sm align-middle mb-0" style="--bs-table-bg:transparent;">
                <thead>
                  <tr class="text-secondary small">
                    <th>Level</th><th>W</th><th>L</th><th>D</th><th>Total</th>
                  </tr>
                </thead>
                <tbody>${diffRows}</tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="col-lg-8">
          <div class="glass-card h-100">
            <div class="card-header-bar">
              <span><i class="bi bi-clock-history me-2 text-info"></i>Match History</span>
              <span class="small text-secondary">Total Recorded: ${stats.total_games}</span>
            </div>
            <div class="table-responsive p-2" style="max-height:calc(100vh - 280px);overflow-y:auto;">
              <table class="table table-dark table-hover align-middle mb-0" style="--bs-table-bg:transparent;">
                <thead>
                  <tr class="text-secondary small">
                    <th>Mode</th>
                    <th>Players</th>
                    <th>Outcome</th>
                    <th>Reason</th>
                    <th>Plies</th>
                    <th>Date</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>${matchesHtml}</tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    `;

    root.querySelectorAll(".btn-analyze-saved").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (onAnalyzeMatch) onAnalyzeMatch(btn.dataset.uuid);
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

  return { loadAndRender };
})();
