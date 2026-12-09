/**
 * Main AI Chess Studio application controller.
 */
(() => {
  const state = {
    mode: "vs_ai", // vs_ai | local_2p | practice | openings | puzzles | dashboard
    activePlayMode: "vs_ai",
    game: null,
    user: null,
    aiThinking: false,
    previewPly: null, // null = live position
    lastAnalysis: null,

    // Settings
    difficulty: "intermediate",
    playerColor: "white",
    timeControl: "300+0", // "0" | "180+2" | "300+0" | "600+0"
    livePracticeEval: true,

    // Timers (seconds)
    whiteClock: 300,
    blackClock: 300,
    incrementSec: 0,
    clockEnabled: true,
    timerInterval: null,

    // Learning & Puzzles
    openings: [],
    currentOpening: null,
    openingStep: 0,

    puzzles: [],
    currentPuzzleIdx: 0,
    puzzleStep: 0,
    puzzleStreak: 0,
    puzzleHintsUsed: 0,
  };

  let boardUI = null;
  let analysisModal = null;
  let authModal = null;

  document.addEventListener("DOMContentLoaded", async () => {
    const boardContainer = document.getElementById("chessboardHost");
    boardUI = new window.ChessBoardUI(boardContainer, handleBoardMove);

    analysisModal = new bootstrap.Modal(document.getElementById("analysisModal"));
    authModal = new bootstrap.Modal(document.getElementById("authModal"));

    bindControls();
    await loadHealthAndAuth();
    await loadCurriculum();
    await startMode("vs_ai");
  });

  async function loadHealthAndAuth() {
    try {
      const health = await window.ChessAPI.health();
      const badge = document.getElementById("engineStatusBadge");
      if (health.engine?.available) {
        badge.className = "badge rounded-pill bg-success bg-opacity-25 text-success border border-success border-opacity-50";
        badge.innerHTML = `<i class="bi bi-cpu-fill me-1"></i>${health.engine.engine_name}`;
      } else {
        badge.className = "badge rounded-pill bg-warning bg-opacity-25 text-warning";
        badge.textContent = "Fallback AI";
      }
    } catch {
      // ignore
    }

    try {
      const me = await window.ChessAPI.me();
      setAuthUser(me.authenticated ? me.user : null);
    } catch {
      setAuthUser(null);
    }
  }

  function setAuthUser(user) {
    state.user = user;
    const btn = document.getElementById("authNavBtn");
    const logoutBtn = document.getElementById("logoutBtn");
    if (user) {
      btn.innerHTML = `<i class="bi bi-person-check-fill me-1 text-success"></i>${escapeHtml(user.username)} <span class="badge bg-secondary ms-1">${user.rating}</span>`;
      logoutBtn.classList.remove("d-none");
    } else {
      btn.innerHTML = `<i class="bi bi-person-circle me-1"></i>Sign In`;
      logoutBtn.classList.add("d-none");
    }
  }

  async function loadCurriculum() {
    try {
      const [opRes, puzRes] = await Promise.all([
        window.ChessAPI.getOpenings(),
        window.ChessAPI.getPuzzles(),
      ]);
      state.openings = opRes.openings || [];
      state.puzzles = puzRes.puzzles || [];
      populateOpeningSelect();
    } catch (err) {
      console.error("Failed to load curriculum", err);
    }
  }

  function populateOpeningSelect() {
    const sel = document.getElementById("openingSelect");
    if (!sel) return;
    sel.innerHTML = state.openings
      .map(
        (op) =>
          `<option value="${op.id}">${op.eco} — ${escapeHtml(op.name)} (${op.side.toUpperCase()})</option>`
      )
      .join("");
  }

  function bindControls() {
    // Mode pills
    document.querySelectorAll(".mode-pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        const target = pill.dataset.mode;
        switchTab(target);
      });
    });

    // Difficulty buttons
    document.querySelectorAll("[data-difficulty]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.difficulty = btn.dataset.difficulty;
        document.querySelectorAll("[data-difficulty]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
      });
    });

    // Color choice buttons
    document.querySelectorAll("[data-color]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.playerColor = btn.dataset.color;
        document.querySelectorAll("[data-color]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
      });
    });

    // Time control
    document.getElementById("timeControlSelect").addEventListener("change", (e) => {
      state.timeControl = e.target.value;
    });

    // Start match button
    document.getElementById("startMatchBtn").addEventListener("click", () => startMode(state.activePlayMode));
    document.getElementById("start2pBtn").addEventListener("click", () => startMode("local_2p"));

    // Board toolbar buttons
    document.getElementById("btnNewGame").addEventListener("click", () => startMode(state.activePlayMode));
    document.getElementById("btnUndo").addEventListener("click", handleUndo);
    document.getElementById("btnRedo").addEventListener("click", handleRedo);
    document.getElementById("btnHint").addEventListener("click", handleHint);
    document.getElementById("btnFlip").addEventListener("click", () => {
      boardUI.flip();
      renderPlayerStrips();
    });
    document.getElementById("btnDraw").addEventListener("click", handleDraw);
    document.getElementById("btnResign").addEventListener("click", handleResign);
    document.getElementById("btnAnalyzeGame").addEventListener("click", () => openGameAnalysis());

    // Practice controls
    document.getElementById("btnLoadFen").addEventListener("click", async () => {
      const fen = document.getElementById("fenInput").value.trim();
      if (!fen || !state.game) return;
      try {
        const res = await window.ChessAPI.loadFen(state.game.game_uuid, fen);
        applyGameState(res.game);
        setCoachMessage("Custom FEN loaded. Explore any line!");
      } catch (err) {
        alert(err.message);
      }
    });
    document.getElementById("btnResetPractice").addEventListener("click", () => startMode("practice"));
    document.getElementById("practiceLiveEvalToggle").addEventListener("change", (e) => {
      state.livePracticeEval = e.target.checked;
      if (state.livePracticeEval && state.game) {
        refreshLiveEvaluation();
      }
    });

    // Openings controls
    document.getElementById("openingSelect").addEventListener("change", () => startMode("openings"));
    document.getElementById("btnRestartOpening").addEventListener("click", () => startMode("openings"));

    // Puzzles controls
    document.getElementById("btnNextPuzzle").addEventListener("click", () => {
      if (state.puzzles.length) {
        state.currentPuzzleIdx = (state.currentPuzzleIdx + 1) % state.puzzles.length;
        startMode("puzzles");
      }
    });
    document.getElementById("btnRetryPuzzle").addEventListener("click", () => startMode("puzzles"));
    document.getElementById("btnPuzzleSolution").addEventListener("click", showPuzzleSolution);

    // Navbar utilities
    document.getElementById("boardThemeSelect").addEventListener("change", (e) => {
      document.body.classList.remove("theme-walnut", "theme-emerald");
      if (e.target.value !== "slate") {
        document.body.classList.add(`theme-${e.target.value}`);
      }
    });
    document.getElementById("soundToggleBtn").addEventListener("click", (e) => {
      const next = !window.ChessSounds.isEnabled();
      window.ChessSounds.setEnabled(next);
      e.currentTarget.innerHTML = next
        ? '<i class="bi bi-volume-up-fill"></i>'
        : '<i class="bi bi-volume-mute-fill text-danger"></i>';
    });

    // Auth modal & actions
    document.getElementById("authNavBtn").addEventListener("click", () => authModal.show());
    document.getElementById("loginForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errEl = document.getElementById("authErrorBox");
      errEl.classList.add("d-none");
      try {
        const res = await window.ChessAPI.login({
          username: document.getElementById("loginUsername").value,
          password: document.getElementById("loginPassword").value,
        });
        setAuthUser(res.user);
        authModal.hide();
        if (state.mode === "dashboard") {
          window.DashboardUI.loadAndRender((uuid) => openGameAnalysis(uuid));
        }
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("d-none");
      }
    });

    document.getElementById("registerForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errEl = document.getElementById("authErrorBox");
      errEl.classList.add("d-none");
      try {
        const res = await window.ChessAPI.register({
          username: document.getElementById("regUsername").value,
          email: document.getElementById("regEmail").value,
          password: document.getElementById("regPassword").value,
        });
        setAuthUser(res.user);
        authModal.hide();
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("d-none");
      }
    });

    document.getElementById("logoutBtn").addEventListener("click", async () => {
      await window.ChessAPI.logout();
      setAuthUser(null);
      if (state.mode === "dashboard") {
        window.DashboardUI.loadAndRender((uuid) => openGameAnalysis(uuid));
      }
    });

    document.getElementById("btnReturnLive").addEventListener("click", () => {
      state.previewPly = null;
      syncBoardToState();
    });
  }

  async function switchTab(targetMode) {
    state.mode = targetMode;
    document.querySelectorAll(".mode-pill").forEach((p) => {
      p.classList.toggle("active", p.dataset.mode === targetMode);
    });

    const playWorkspace = document.getElementById("playWorkspace");
    const dashboardView = document.getElementById("dashboardView");

    if (targetMode === "dashboard") {
      stopTimer();
      playWorkspace.classList.add("d-none");
      dashboardView.classList.remove("d-none");
      await window.DashboardUI.loadAndRender((uuid) => openGameAnalysis(uuid));
      return;
    }

    dashboardView.classList.add("d-none");
    playWorkspace.classList.remove("d-none");
    await startMode(targetMode);
  }

  async function startMode(mode) {
    stopTimer();
    state.activePlayMode = mode;
    state.mode = mode;
    state.previewPly = null;
    state.lastAnalysis = null;
    state.aiThinking = false;
    setAiThinking(false);
    setCoachMessage("Make a move or click Hint anytime for Stockfish guidance.");

    // Show/hide mode-specific cards
    ["vs_ai", "local_2p", "practice", "openings", "puzzles"].forEach((m) => {
      const card = document.getElementById(`panel_${m}`);
      if (card) card.classList.toggle("d-none", m !== mode);
    });

    // Show/hide eval bar (visible in practice, or whenever user wants)
    const evalShell = document.getElementById("evalBarShell");
    evalShell.classList.toggle("d-none", mode !== "practice" && mode !== "vs_ai");
    window.AnalysisUI.updateEvalBar(50, "0.00");

    if (mode === "vs_ai") {
      initClocks(state.timeControl);
      const res = await window.ChessAPI.newGame({
        mode: "vs_ai",
        difficulty: state.difficulty,
        player_color: state.playerColor,
      });
      boardUI.setOrientation(state.playerColor);
      applyGameState(res.game);
      startTimerIfNeeded();

      if (state.playerColor === "black") {
        await triggerAiTurn();
      }
    } else if (mode === "local_2p") {
      initClocks(state.timeControl);
      const res = await window.ChessAPI.newGame({
        mode: "local_2p",
        player_color: "white",
      });
      boardUI.setOrientation("white");
      applyGameState(res.game);
      startTimerIfNeeded();
    } else if (mode === "practice") {
      initClocks("0");
      const res = await window.ChessAPI.newGame({
        mode: "practice",
        player_color: "white",
      });
      boardUI.setOrientation("white");
      applyGameState(res.game);
      document.getElementById("fenInput").value = res.game.fen;
      if (state.livePracticeEval) refreshLiveEvaluation();
    } else if (mode === "openings") {
      initClocks("0");
      const sel = document.getElementById("openingSelect");
      const opId = sel.value || (state.openings[0] && state.openings[0].id);
      const opening = state.openings.find((o) => o.id === opId) || state.openings[0];
      state.currentOpening = opening;
      state.openingStep = 0;
      renderOpeningDetails(opening);

      const res = await window.ChessAPI.newGame({
        mode: "openings",
        player_color: opening.side,
        opening_id: opening.id,
        white_name: opening.side === "white" ? "You (Learner)" : "Opening Coach",
        black_name: opening.side === "black" ? "You (Learner)" : "Opening Coach",
      });
      boardUI.setOrientation(opening.side);
      applyGameState(res.game);

      // If learning as Black, coach plays White's first move automatically
      if (opening.side === "black" && opening.line.length > 0) {
        await playOpeningBookReply();
      } else if (opening.line.length > 0) {
        setCoachMessage(`Your move! Play ${opening.line[0].san} — ${opening.line[0].note}`);
      }
    } else if (mode === "puzzles") {
      initClocks("0");
      const puzzle = state.puzzles[state.currentPuzzleIdx] || state.puzzles[0];
      state.puzzleStep = 0;
      state.puzzleHintsUsed = 0;
      renderPuzzleDetails(puzzle);

      const res = await window.ChessAPI.newGame({
        mode: "puzzles",
        fen: puzzle.fen,
        player_color: puzzle.side_to_move,
        puzzle_id: puzzle.id,
        white_name: puzzle.side_to_move === "white" ? "You (Solver)" : "Tactical Target",
        black_name: puzzle.side_to_move === "black" ? "You (Solver)" : "Tactical Target",
      });
      boardUI.setOrientation(puzzle.side_to_move);
      applyGameState(res.game);
      setCoachMessage(`Find the winning tactic for ${puzzle.side_to_move.toUpperCase()}!`);
    }
  }

  function initClocks(tcString) {
    if (!tcString || tcString === "0") {
      state.clockEnabled = false;
      state.whiteClock = 0;
      state.blackClock = 0;
      state.incrementSec = 0;
    } else {
      const [base, inc] = tcString.split("+").map((n) => parseInt(n, 10));
      state.clockEnabled = true;
      state.whiteClock = base;
      state.blackClock = base;
      state.incrementSec = inc || 0;
    }
    renderClocks();
  }

  function startTimerIfNeeded() {
    stopTimer();
    if (!state.clockEnabled || !state.game || state.game.is_game_over) return;
    state.timerInterval = setInterval(async () => {
      if (!state.game || state.game.is_game_over) {
        stopTimer();
        return;
      }
      const turn = state.game.turn;
      if (turn === "white") {
        state.whiteClock = Math.max(0, state.whiteClock - 1);
        if (state.whiteClock === 0) {
          stopTimer();
          const res = await window.ChessAPI.timeout(state.game.game_uuid, "white");
          applyGameState(res.game);
          window.ChessSounds.playGameOver();
        }
      } else {
        state.blackClock = Math.max(0, state.blackClock - 1);
        if (state.blackClock === 0) {
          stopTimer();
          const res = await window.ChessAPI.timeout(state.game.game_uuid, "black");
          applyGameState(res.game);
          window.ChessSounds.playGameOver();
        }
      }
      renderClocks();
    }, 1000);
  }

  function stopTimer() {
    if (state.timerInterval) {
      clearInterval(state.timerInterval);
      state.timerInterval = null;
    }
  }

  function formatTime(secs) {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function renderClocks() {
    const topClock = document.getElementById("topClock");
    const bottomClock = document.getElementById("bottomClock");
    if (!state.clockEnabled) {
      topClock.textContent = "∞";
      bottomClock.textContent = "∞";
      topClock.className = "clock-box";
      bottomClock.className = "clock-box";
      return;
    }
    const bottomSide = boardUI.orientation;
    const topSide = bottomSide === "white" ? "black" : "white";
    const topSecs = topSide === "white" ? state.whiteClock : state.blackClock;
    const botSecs = bottomSide === "white" ? state.whiteClock : state.blackClock;

    topClock.textContent = formatTime(topSecs);
    bottomClock.textContent = formatTime(botSecs);

    const activeTurn = state.game && !state.game.is_game_over ? state.game.turn : null;
    topClock.className = `clock-box ${activeTurn === topSide ? "running" : ""} ${topSecs <= 20 ? "low-time" : ""}`;
    bottomClock.className = `clock-box ${activeTurn === bottomSide ? "running" : ""} ${botSecs <= 20 ? "low-time" : ""}`;
  }

  async function handleBoardMove(uci) {
    if (!state.game || state.aiThinking || state.previewPly !== null) return;

    const prevTurn = state.game.turn;
    try {
      const res = await window.ChessAPI.playMove(state.game.game_uuid, uci);
      playMoveSound(res.move, res.game);
      if (state.clockEnabled && state.incrementSec > 0) {
        if (prevTurn === "white") state.whiteClock += state.incrementSec;
        else state.blackClock += state.incrementSec;
      }

      applyGameState(res.game, { from: res.move.from_square, to: res.move.to_square });

      if (state.activePlayMode === "openings") {
        await handleOpeningMoveCheck(res.move);
        return;
      }
      if (state.activePlayMode === "puzzles") {
        await handlePuzzleMoveCheck(res.move, res.game);
        return;
      }
      if (state.activePlayMode === "practice") {
        document.getElementById("fenInput").value = res.game.fen;
        if (state.livePracticeEval) refreshLiveEvaluation();
        return;
      }
      if (state.activePlayMode === "vs_ai" && !res.game.is_game_over) {
        await triggerAiTurn();
      }
    } catch (err) {
      window.ChessSounds.playError();
      setCoachMessage(err.message);
    }
  }

  async function triggerAiTurn() {
    if (!state.game || state.game.is_game_over) return;
    state.aiThinking = true;
    setAiThinking(true);
    syncBoardToState(); // lock board while AI thinks

    try {
      const aiTurnSide = state.game.turn;
      const res = await window.ChessAPI.aiMove(state.game.game_uuid, state.difficulty);
      if (state.clockEnabled && state.incrementSec > 0) {
        if (aiTurnSide === "white") state.whiteClock += state.incrementSec;
        else state.blackClock += state.incrementSec;
      }
      playMoveSound(res.move, res.game);
      state.aiThinking = false;
      setAiThinking(false);
      applyGameState(res.game, { from: res.move.from_square, to: res.move.to_square });

      if (res.ai_move && typeof res.ai_move.win_prob_white === "number") {
        window.AnalysisUI.updateEvalBar(res.ai_move.win_prob_white, res.ai_move.display_score);
      }
    } catch (err) {
      state.aiThinking = false;
      setAiThinking(false);
      setCoachMessage(`AI error: ${err.message}`);
      syncBoardToState();
    }
  }

  async function handleOpeningMoveCheck(move) {
    const opening = state.currentOpening;
    if (!opening) return;
    const expected = opening.line[state.openingStep];
    if (!expected) return;

    if (move.uci === expected.uci) {
      state.openingStep += 1;
      setCoachMessage(`Great! ${expected.san} — ${expected.note}`);

      if (state.openingStep >= opening.line.length) {
        setCoachMessage(`Opening complete! You mastered the ${opening.name}. Try continuing in Practice or Play AI!`);
        window.ChessSounds.playGameOver();
        await window.ChessAPI.saveOpeningProgress(opening.id, true);
        return;
      }

      // Opponent's book reply
      setTimeout(async () => {
        await playOpeningBookReply();
      }, 380);
    } else {
      window.ChessSounds.playError();
      setCoachMessage(`Not the main book move here (you played ${move.san}). Try ${expected.san}: ${expected.note}`);
      const undoRes = await window.ChessAPI.undo(state.game.game_uuid, 1);
      applyGameState(undoRes.game);
    }
  }

  async function playOpeningBookReply() {
    const opening = state.currentOpening;
    if (!opening || state.openingStep >= opening.line.length) return;
    const bookMove = opening.line[state.openingStep];
    const res = await window.ChessAPI.playMove(state.game.game_uuid, bookMove.uci);
    state.openingStep += 1;
    playMoveSound(res.move, res.game);
    applyGameState(res.game, { from: res.move.from_square, to: res.move.to_square });

    if (state.openingStep >= opening.line.length) {
      setCoachMessage(`Opening line complete! ${bookMove.san} — ${bookMove.note}`);
      await window.ChessAPI.saveOpeningProgress(opening.id, true);
    } else {
      const next = opening.line[state.openingStep];
      setCoachMessage(`Coach played ${bookMove.san}. Your turn — ${bookMove.note}`);
    }
  }

  async function handlePuzzleMoveCheck(move, gameState) {
    const puzzle = state.puzzles[state.currentPuzzleIdx];
    if (!puzzle) return;
    const expectedUci = puzzle.solution[state.puzzleStep];

    if (move.uci === expectedUci || gameState.is_checkmate) {
      state.puzzleStep += 1;
      if (state.puzzleStep >= puzzle.solution.length || gameState.is_checkmate) {
        state.puzzleStreak += 1;
        document.getElementById("puzzleStreakBadge").textContent = `Streak: ${state.puzzleStreak}`;
        setCoachMessage(`Solved! ${puzzle.explanation}`);
        window.ChessSounds.playGameOver();
        await window.ChessAPI.savePuzzleAttempt(puzzle.id, true, state.puzzleHintsUsed);
        return;
      }

      // Play opponent's forced puzzle response
      const replyUci = puzzle.solution[state.puzzleStep];
      setTimeout(async () => {
        const res = await window.ChessAPI.playMove(state.game.game_uuid, replyUci);
        state.puzzleStep += 1;
        playMoveSound(res.move, res.game);
        applyGameState(res.game, { from: res.move.from_square, to: res.move.to_square });
        setCoachMessage("Keep going! Find the next winning move.");
      }, 360);
    } else {
      window.ChessSounds.playError();
      state.puzzleStreak = 0;
      document.getElementById("puzzleStreakBadge").textContent = `Streak: 0`;
      setCoachMessage(`Incorrect (${move.san}). Look closely at forcing checks, captures, and threats!`);
      await window.ChessAPI.savePuzzleAttempt(puzzle.id, false, state.puzzleHintsUsed);
      const undoRes = await window.ChessAPI.undo(state.game.game_uuid, 1);
      applyGameState(undoRes.game);
    }
  }

  async function showPuzzleSolution() {
    const puzzle = state.puzzles[state.currentPuzzleIdx];
    if (!puzzle || !state.game) return;
    setCoachMessage(`Solution: ${puzzle.explanation}`);
    for (let i = state.puzzleStep; i < puzzle.solution.length; i++) {
      const uci = puzzle.solution[i];
      await new Promise((r) => setTimeout(r, 450));
      const res = await window.ChessAPI.playMove(state.game.game_uuid, uci);
      state.puzzleStep += 1;
      playMoveSound(res.move, res.game);
      applyGameState(res.game, { from: res.move.from_square, to: res.move.to_square });
    }
  }

  async function handleUndo() {
    if (!state.game || state.aiThinking) return;
    state.previewPly = null;
    let steps = 1;
    if (state.activePlayMode === "vs_ai") {
      // Undo both AI's reply and player's last move if it's player's turn
      const movesLen = state.game.move_history.length;
      if (state.game.turn === state.playerColor && movesLen >= 2) {
        steps = 2;
      }
    }
    const res = await window.ChessAPI.undo(state.game.game_uuid, steps);
    applyGameState(res.game);
    if (state.activePlayMode === "practice" && state.livePracticeEval) {
      refreshLiveEvaluation();
    }
  }

  async function handleRedo() {
    if (!state.game || state.aiThinking) return;
    state.previewPly = null;
    const steps = state.activePlayMode === "vs_ai" ? 2 : 1;
    const res = await window.ChessAPI.redo(state.game.game_uuid, steps);
    applyGameState(res.game);
    if (state.activePlayMode === "practice" && state.livePracticeEval) {
      refreshLiveEvaluation();
    }
  }

  async function handleHint() {
    if (!state.game || state.aiThinking || state.game.is_game_over) return;

    if (state.activePlayMode === "openings" && state.currentOpening) {
      const step = state.currentOpening.line[state.openingStep];
      if (step) {
        boardUI.setHint({ from_square: step.uci.slice(0, 2), to_square: step.uci.slice(2, 4) });
        setCoachMessage(`Book Hint: Play ${step.san} — ${step.note}`);
        return;
      }
    }

    if (state.activePlayMode === "puzzles") {
      const puzzle = state.puzzles[state.currentPuzzleIdx];
      state.puzzleHintsUsed += 1;
      const expected = puzzle.solution[state.puzzleStep];
      if (expected) {
        boardUI.setHint({ from_square: expected.slice(0, 2), to_square: expected.slice(2, 4) });
      }
      setCoachMessage(`Puzzle Hint: ${puzzle.hint}`);
      return;
    }

    try {
      setCoachMessage("Calculating best move with Stockfish...");
      const res = await window.ChessAPI.hint(state.game.game_uuid);
      const hint = res.hint;
      boardUI.setHint(hint);
      setCoachMessage(`${hint.reason} (Eval: ${hint.display_score}, Line: ${hint.pv_san.join(" ")})`);
    } catch (err) {
      setCoachMessage(err.message);
    }
  }

  async function handleDraw() {
    if (!state.game || state.game.is_game_over) return;
    const res = await window.ChessAPI.draw(state.game.game_uuid);
    applyGameState(res.game);
    window.ChessSounds.playGameOver();
  }

  async function handleResign() {
    if (!state.game || state.game.is_game_over) return;
    const side = state.activePlayMode === "local_2p" ? state.game.turn : state.playerColor;
    const res = await window.ChessAPI.resign(state.game.game_uuid, side);
    applyGameState(res.game);
    window.ChessSounds.playGameOver();
  }

  async function refreshLiveEvaluation() {
    if (!state.game) return;
    try {
      const res = await window.ChessAPI.evalPosition({
        fen: state.game.fen,
        depth: 12,
        multipv: 3,
      });
      const ev = res.evaluation;
      window.AnalysisUI.updateEvalBar(ev.win_prob_white, ev.display_score);
      if (ev.top_lines && ev.top_lines.length) {
        const linesText = ev.top_lines
          .map((l, idx) => `#${idx + 1} (${l.display_score}): ${l.pv_san.slice(0, 4).join(" ")}`)
          .join(" | ");
        setCoachMessage(`Engine Lines: ${linesText}`);
      }
    } catch {
      // ignore
    }
  }

  async function openGameAnalysis(savedUuid = null) {
    const body = document.getElementById("analysisReportBody");
    body.innerHTML = `<div class="text-center py-5 text-secondary"><div class="spinner-border text-info mb-3"></div><div>Stockfish is analyzing every move, detecting blunders, and preparing coaching tips...</div></div>`;
    analysisModal.show();

    try {
      const payload = savedUuid
        ? { game_uuid: savedUuid }
        : {
            game_uuid: state.game?.game_uuid,
            moves_uci: state.game?.moves_uci,
            start_fen: state.game?.start_fen,
            player_color: state.game?.player_color,
          };
      const res = await window.ChessAPI.analyzeGame(payload);
      state.lastAnalysis = res.analysis;
      window.AnalysisUI.renderReport(res.analysis, (ply) => {
        analysisModal.hide();
        if (!savedUuid && state.game && state.mode !== "dashboard") {
          state.previewPly = ply;
          syncBoardToState();
        }
      });
      renderMoveHistory(); // update classification dots
    } catch (err) {
      body.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
    }
  }

  function applyGameState(gameState, animateMove = null) {
    state.game = gameState;
    state.previewPly = null;

    if (gameState.is_game_over) {
      stopTimer();
    } else if (state.clockEnabled && !state.timerInterval) {
      startTimerIfNeeded();
    }

    syncBoardToState(animateMove);
    renderPlayerStrips();
    renderMoveHistory();
    renderStatusBanner();
    renderToolbarStates();
    renderClocks();
  }

  function syncBoardToState(animateMove = null) {
    const g = state.game;
    if (!g) return;

    const previewReturnBtn = document.getElementById("btnReturnLive");

    if (state.previewPly !== null && state.previewPly > 0 && state.previewPly <= g.move_history.length) {
      const plyObj = g.move_history[state.previewPly - 1];
      previewReturnBtn.classList.remove("d-none");
      boardUI.setState({
        fen: plyObj.fen_after,
        legalMoves: {},
        lastMove: { from: plyObj.from_square, to: plyObj.to_square },
        checkSquare: null,
        interactive: false,
      });
      return;
    }

    previewReturnBtn.classList.add("d-none");
    let interactive = !g.is_game_over && !state.aiThinking;
    let allowedSide = g.turn;

    if (state.activePlayMode === "vs_ai") {
      if (g.turn !== state.playerColor) {
        interactive = false;
      }
      allowedSide = state.playerColor;
    } else if (state.activePlayMode === "openings" && state.currentOpening) {
      allowedSide = state.currentOpening.side;
      if (g.turn !== allowedSide) interactive = false;
    } else if (state.activePlayMode === "puzzles") {
      const puz = state.puzzles[state.currentPuzzleIdx];
      if (puz) {
        allowedSide = puz.side_to_move;
        if (g.turn !== allowedSide) interactive = false;
      }
    }

    boardUI.setState({
      fen: g.fen,
      legalMoves: g.legal_moves,
      lastMove: g.last_move,
      checkSquare: g.check_square,
      interactive,
      allowedSide,
      animateMove,
    });
  }

  function renderPlayerStrips() {
    const g = state.game;
    if (!g) return;
    const bottomSide = boardUI.orientation;
    const topSide = bottomSide === "white" ? "black" : "white";

    const renderSide = (prefix, side) => {
      const strip = document.getElementById(`${prefix}PlayerStrip`);
      const avatar = document.getElementById(`${prefix}Avatar`);
      const nameEl = document.getElementById(`${prefix}PlayerName`);
      const capEl = document.getElementById(`${prefix}Captured`);

      const isActive = !g.is_game_over && g.turn === side;
      strip.classList.toggle("active-turn", isActive);
      avatar.className = `player-avatar ${side}-side`;
      avatar.innerHTML = side === "white" ? "♔" : "♚";
      nameEl.textContent = side === "white" ? g.white_name : g.black_name;

      const capturedList = side === "white" ? g.captured.by_white : g.captured.by_black;
      const adv = side === "white" ? g.captured.white_advantage : -g.captured.white_advantage;
      capEl.innerHTML =
        capturedList.map((sym) => window.ChessPieces.getSvg(sym)).join("") +
        (adv > 0 ? `<span class="material-badge">+${adv}</span>` : "");
    };

    renderSide("top", topSide);
    renderSide("bottom", bottomSide);
  }

  function renderMoveHistory() {
    const host = document.getElementById("moveHistoryBody");
    const g = state.game;
    if (!g || !g.move_history.length) {
      host.innerHTML = `<div class="text-secondary small text-center py-2">No moves played yet.</div>`;
      return;
    }

    const analysisMoves = state.lastAnalysis?.moves || [];
    const clsByPly = new Map(analysisMoves.map((m) => [m.ply, m.classification]));

    const rows = [];
    for (let i = 0; i < g.move_history.length; i += 2) {
      const wMove = g.move_history[i];
      const bMove = g.move_history[i + 1];

      const renderCell = (mv) => {
        if (!mv) return `<div></div>`;
        const isCurrent =
          state.previewPly !== null ? state.previewPly === mv.ply : mv.ply === g.move_history.length;
        const cls = clsByPly.get(mv.ply);
        const dot = cls ? `<span class="cls-dot cls-${cls}" title="${cls}"></span>` : "";
        return `
          <div class="move-cell mono-font ${isCurrent ? "active-ply" : ""}" data-ply="${mv.ply}">
            <span>${escapeHtml(mv.san)}</span>
            ${dot}
          </div>`;
      };

      rows.push(`
        <div class="move-row">
          <div class="move-num">${wMove.move_number}.</div>
          ${renderCell(wMove)}
          ${renderCell(bMove)}
        </div>
      `);
    }

    host.innerHTML = rows.join("");
    host.scrollTop = host.scrollHeight;

    host.querySelectorAll(".move-cell[data-ply]").forEach((cell) => {
      cell.addEventListener("click", () => {
        const ply = parseInt(cell.dataset.ply, 10);
        state.previewPly = ply === g.move_history.length ? null : ply;
        syncBoardToState();
        renderMoveHistory();
      });
    });
  }

  function renderStatusBanner() {
    const banner = document.getElementById("gameStatusBanner");
    const g = state.game;
    if (!g) return;

    if (g.is_game_over) {
      const reason = (g.termination || "finished").replaceAll("_", " ");
      let title = `Game Over (${g.result})`;
      let alertClass = "alert-secondary";

      if (g.winner) {
        const winnerName = g.winner === "white" ? g.white_name : g.black_name;
        title = `${winnerName} wins by ${reason}!`;
        alertClass =
          state.activePlayMode === "vs_ai" && g.winner !== state.playerColor
            ? "alert-danger"
            : "alert-success";
      } else {
        title = `Draw (${reason}) — ${g.result}`;
        alertClass = "alert-warning";
      }

      banner.className = `alert ${alertClass} py-1 px-3 mb-2 d-flex justify-content-between align-items-center`;
      banner.innerHTML = `
        <div class="small fw-semibold">${escapeHtml(title)}</div>
        <button class="btn btn-sm btn-dark ms-2 py-0 px-2" id="bannerAnalyzeBtn"><i class="bi bi-stars me-1"></i>AI Review</button>
      `;
      banner.querySelector("#bannerAnalyzeBtn").addEventListener("click", () => openGameAnalysis());
      return;
    }

    if (g.in_check) {
      banner.className = "alert alert-danger py-1 px-3 mb-2 small fw-semibold";
      banner.innerHTML = `<i class="bi bi-exclamation-triangle-fill me-2"></i>Check! ${g.turn.toUpperCase()} must respond.`;
    } else {
      banner.className = "alert alert-dark border border-secondary border-opacity-25 py-1 px-3 mb-2 small text-light";
      banner.innerHTML = `<i class="bi bi-circle-fill me-2 ${g.turn === "white" ? "text-light" : "text-secondary"}"></i><strong>${g.turn.toUpperCase()}</strong> to move (Move ${g.fullmove_number})`;
    }
  }

  function renderToolbarStates() {
    const g = state.game;
    if (!g) return;
    document.getElementById("btnUndo").disabled = !g.can_undo || state.aiThinking;
    document.getElementById("btnRedo").disabled = !g.can_redo || state.aiThinking;
    document.getElementById("btnHint").disabled = g.is_game_over || state.aiThinking;
    document.getElementById("btnResign").disabled = g.is_game_over || state.activePlayMode === "practice" || state.activePlayMode === "puzzles" || state.activePlayMode === "openings";
    document.getElementById("btnDraw").disabled = g.is_game_over || state.activePlayMode === "practice" || state.activePlayMode === "puzzles" || state.activePlayMode === "openings";
    document.getElementById("btnAnalyzeGame").disabled = g.move_history.length === 0;
  }

  function renderOpeningDetails(op) {
    const box = document.getElementById("openingInfoBox");
    if (!op || !box) return;
    box.innerHTML = `
      <div class="fw-semibold text-light mb-1">${escapeHtml(op.name)} <span class="badge bg-info text-dark ms-1">${op.eco}</span></div>
      <div class="small text-secondary mb-2">${escapeHtml(op.description)}</div>
      <ul class="small text-secondary ps-3 mb-0">
        ${op.key_ideas.map((k) => `<li>${escapeHtml(k)}</li>`).join("")}
      </ul>
    `;
  }

  function renderPuzzleDetails(puz) {
    const box = document.getElementById("puzzleInfoBox");
    if (!puz || !box) return;
    box.innerHTML = `
      <div class="d-flex justify-content-between align-items-center mb-1">
        <span class="fw-semibold text-light">${escapeHtml(puz.title)}</span>
        <span class="badge bg-warning text-dark">Rating ${puz.rating}</span>
      </div>
      <div class="small text-secondary">
        Theme: <span class="text-info">${escapeHtml(puz.theme)}</span> ·
        Difficulty: <span class="text-light">${escapeHtml(puz.difficulty)}</span> ·
        Puzzle ${state.currentPuzzleIdx + 1}/${state.puzzles.length}
      </div>
    `;
  }

  function setAiThinking(thinking) {
    const pill = document.getElementById("aiThinkingPill");
    if (pill) pill.classList.toggle("d-none", !thinking);
  }

  function setCoachMessage(msg) {
    const el = document.getElementById("coachMessageBox");
    if (el) el.textContent = msg;
  }

  function playMoveSound(move, gameState) {
    if (gameState.is_game_over) {
      window.ChessSounds.playGameOver();
    } else if (move.is_check) {
      window.ChessSounds.playCheck();
    } else if (move.is_castling) {
      window.ChessSounds.playCastle();
    } else if (move.is_capture) {
      window.ChessSounds.playCapture();
    } else {
      window.ChessSounds.playMove();
    }
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }
})();
