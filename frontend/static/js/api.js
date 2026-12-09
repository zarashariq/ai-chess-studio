/**
 * REST API client for the Flask chess backend.
 */
window.ChessAPI = (() => {
  async function request(url, options = {}) {
    const res = await fetch(url, {
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });
    const payload = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(payload.error || `Request failed (${res.status})`);
    }
    return payload;
  }

  return {
    health: () => request("/api/health"),

    // Auth
    me: () => request("/api/auth/me"),
    register: (data) => request("/api/auth/register", { method: "POST", body: JSON.stringify(data) }),
    login: (data) => request("/api/auth/login", { method: "POST", body: JSON.stringify(data) }),
    logout: () => request("/api/auth/logout", { method: "POST" }),

    // Game
    newGame: (data) => request("/api/game/new", { method: "POST", body: JSON.stringify(data) }),
    getGame: (id) => request(`/api/game/${id}`),
    playMove: (id, uci) => request(`/api/game/${id}/move`, { method: "POST", body: JSON.stringify({ uci }) }),
    aiMove: (id, difficulty) => request(`/api/game/${id}/ai-move`, { method: "POST", body: JSON.stringify({ difficulty }) }),
    hint: (id) => request(`/api/game/${id}/hint`, { method: "POST" }),
    undo: (id, steps = 1) => request(`/api/game/${id}/undo`, { method: "POST", body: JSON.stringify({ steps }) }),
    redo: (id, steps = 1) => request(`/api/game/${id}/redo`, { method: "POST", body: JSON.stringify({ steps }) }),
    restart: (id, fen = null) => request(`/api/game/${id}/restart`, { method: "POST", body: JSON.stringify({ fen }) }),
    loadFen: (id, fen) => request(`/api/game/${id}/load-fen`, { method: "POST", body: JSON.stringify({ fen }) }),
    resign: (id, side) => request(`/api/game/${id}/resign`, { method: "POST", body: JSON.stringify({ side }) }),
    timeout: (id, side) => request(`/api/game/${id}/timeout`, { method: "POST", body: JSON.stringify({ side }) }),
    draw: (id) => request(`/api/game/${id}/draw`, { method: "POST" }),

    // Analysis
    evalPosition: (data) => request("/api/analysis/position", { method: "POST", body: JSON.stringify(data) }),
    analyzeGame: (data) => request("/api/analysis/game", { method: "POST", body: JSON.stringify(data) }),

    // Learning
    getOpenings: () => request("/api/learning/openings"),
    saveOpeningProgress: (id, completed) =>
      request(`/api/learning/openings/${id}/progress`, { method: "POST", body: JSON.stringify({ completed }) }),
    getPuzzles: () => request("/api/learning/puzzles"),
    savePuzzleAttempt: (id, solved, hintsUsed) =>
      request(`/api/learning/puzzles/${id}/attempt`, {
        method: "POST",
        body: JSON.stringify({ solved, hints_used: hintsUsed }),
      }),

    // Dashboard & Stats
    dashboard: () => request("/api/stats/dashboard"),
    matches: () => request("/api/stats/matches"),
    matchDetail: (uuid) => request(`/api/stats/matches/${uuid}`),
  };
})();
