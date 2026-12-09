/**
 * Interactive 8x8 Chessboard with click-to-move, drag-and-drop, legal highlights,
 * smooth move animations, check glow, hint highlights, and pawn promotion picker.
 */
window.ChessBoardUI = class ChessBoardUI {
  constructor(containerEl, onMoveCallback) {
    this.container = containerEl;
    this.onMove = onMoveCallback;
    this.orientation = "white";
    this.fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
    this.boardMap = {}; // square -> piece char
    this.legalMoves = {}; // fromSq -> [{to, uci, san, promotion, is_capture, ...}]
    this.selectedSquare = null;
    this.lastMove = null;
    this.checkSquare = null;
    this.hintSquares = null; // {from, to}
    this.interactive = true;
    this.allowedSide = null; // 'white' | 'black' | null (both)
    this.pendingPromotion = null;
    this.dragFromSquare = null;

    this._buildShell();
  }

  _buildShell() {
    this.container.innerHTML = `
      <div class="chessboard-grid" id="chessboardGrid"></div>
      <div class="promotion-overlay d-none" id="promotionOverlay">
        <div class="promotion-card">
          <div class="small text-secondary fw-semibold">Choose Promotion Piece</div>
          <div class="promotion-choices" id="promotionChoices"></div>
        </div>
      </div>
    `;
    this.gridEl = this.container.querySelector("#chessboardGrid");
    this.promoOverlay = this.container.querySelector("#promotionOverlay");
    this.promoChoices = this.container.querySelector("#promotionChoices");
  }

  static parseFen(fen) {
    const placement = fen.split(" ")[0];
    const ranks = placement.split("/");
    const map = {};
    const files = "abcdefgh";
    for (let r = 0; r < 8; r++) {
      let f = 0;
      for (const ch of ranks[r]) {
        if (ch >= "1" && ch <= "8") {
          f += parseInt(ch, 10);
        } else {
          const sq = files[f] + (8 - r);
          map[sq] = ch;
          f++;
        }
      }
    }
    return map;
  }

  static isWhitePiece(symbol) {
    return symbol && symbol === symbol.toUpperCase();
  }

  setState({
    fen,
    legalMoves = {},
    lastMove = null,
    checkSquare = null,
    hintSquares = null,
    interactive = true,
    allowedSide = null,
    animateMove = null,
  }) {
    const prevSquares = { ...this.boardMap };
    this.fen = fen;
    this.boardMap = ChessBoardUI.parseFen(fen);
    this.legalMoves = legalMoves || {};
    this.lastMove = lastMove;
    this.checkSquare = checkSquare;
    this.hintSquares = hintSquares;
    this.interactive = interactive;
    this.allowedSide = allowedSide;
    this.selectedSquare = null;
    this.hidePromotion();
    this.render(animateMove, prevSquares);
  }

  setOrientation(orientation) {
    this.orientation = orientation === "black" ? "black" : "white";
    this.render();
  }

  flip() {
    this.setOrientation(this.orientation === "white" ? "black" : "white");
  }

  setHint(hint) {
    this.hintSquares = hint ? { from: hint.from_square, to: hint.to_square } : null;
    this.render();
  }

  _squareOrder() {
    const files = ["a", "b", "c", "d", "e", "f", "g", "h"];
    const ranks = ["8", "7", "6", "5", "4", "3", "2", "1"];
    if (this.orientation === "black") {
      files.reverse();
      ranks.reverse();
    }
    const list = [];
    for (let r = 0; r < 8; r++) {
      for (let f = 0; f < 8; f++) {
        list.push({
          sq: files[f] + ranks[r],
          file: files[f],
          rank: ranks[r],
          rowIdx: r,
          colIdx: f,
          isLight: (files[f].charCodeAt(0) - 97 + parseInt(ranks[r], 10)) % 2 === 0,
        });
      }
    }
    return list;
  }

  _canPickPiece(sq) {
    if (!this.interactive) return false;
    const piece = this.boardMap[sq];
    if (!piece) return false;
    if (this.allowedSide === "white" && !ChessBoardUI.isWhitePiece(piece)) return false;
    if (this.allowedSide === "black" && ChessBoardUI.isWhitePiece(piece)) return false;
    return Boolean(this.legalMoves[sq] && this.legalMoves[sq].length > 0);
  }

  _legalTargetsFor(fromSq) {
    const list = this.legalMoves[fromSq] || [];
    const byTarget = new Map();
    for (const m of list) {
      if (!byTarget.has(m.to)) {
        byTarget.set(m.to, []);
      }
      byTarget.get(m.to).push(m);
    }
    return byTarget;
  }

  render(animateMove = null) {
    const squares = this._squareOrder();
    const legalTargets = this.selectedSquare ? this._legalTargetsFor(this.selectedSquare) : new Map();

    // Capture old square rect for smooth piece slide animation
    let animStartRect = null;
    if (animateMove && animateMove.from) {
      const oldFromEl = this.gridEl.querySelector(`[data-square="${animateMove.from}"]`);
      if (oldFromEl) animStartRect = oldFromEl.getBoundingClientRect();
    }

    const fragment = document.createDocumentFragment();
    for (const item of squares) {
      const sqEl = document.createElement("div");
      sqEl.className = `chess-square ${item.isLight ? "light" : "dark"}`;
      sqEl.dataset.square = item.sq;

      if (this.lastMove && (this.lastMove.from === item.sq || this.lastMove.to === item.sq)) {
        sqEl.classList.add("last-move");
      }
      if (this.selectedSquare === item.sq) {
        sqEl.classList.add("selected");
      }
      if (this.checkSquare === item.sq) {
        sqEl.classList.add("in-check");
      }
      if (this.hintSquares && (this.hintSquares.from === item.sq || this.hintSquares.to === item.sq)) {
        sqEl.classList.add("hint-square");
      }

      // Edge coordinates
      if (item.colIdx === 0) {
        const rankSpan = document.createElement("span");
        rankSpan.className = "coord-rank";
        rankSpan.textContent = item.rank;
        sqEl.appendChild(rankSpan);
      }
      if (item.rowIdx === 7) {
        const fileSpan = document.createElement("span");
        fileSpan.className = "coord-file";
        fileSpan.textContent = item.file;
        sqEl.appendChild(fileSpan);
      }

      // Piece
      const piece = this.boardMap[item.sq];
      if (piece) {
        const wrapper = document.createElement("div");
        wrapper.className = "piece-wrapper";
        wrapper.innerHTML = window.ChessPieces.getSvg(piece);

        if (this._canPickPiece(item.sq)) {
          wrapper.draggable = true;
          wrapper.addEventListener("dragstart", (e) => {
            this.dragFromSquare = item.sq;
            this.selectedSquare = item.sq;
            wrapper.classList.add("dragging");
            if (e.dataTransfer) {
              e.dataTransfer.effectAllowed = "move";
              e.dataTransfer.setData("text/plain", item.sq);
            }
            // Highlight legal destinations without blowing away the drag source DOM
            this._highlightTargetsOnly(item.sq);
          });
          wrapper.addEventListener("dragend", () => {
            wrapper.classList.remove("dragging");
            this.dragFromSquare = null;
          });
        }

        sqEl.appendChild(wrapper);
      }

      // Legal move indicator
      if (legalTargets.has(item.sq)) {
        const ind = document.createElement("div");
        ind.className = piece ? "legal-capture-ring" : "legal-dot";
        sqEl.appendChild(ind);
      }

      // Click & Drop handlers
      sqEl.addEventListener("click", () => this._handleSquareClick(item.sq));
      sqEl.addEventListener("dragover", (e) => {
        if (this.dragFromSquare) {
          e.preventDefault();
          sqEl.classList.add("drag-over");
        }
      });
      sqEl.addEventListener("dragleave", () => {
        sqEl.classList.remove("drag-over");
      });
      sqEl.addEventListener("drop", (e) => {
        e.preventDefault();
        sqEl.classList.remove("drag-over");
        const fromSq = this.dragFromSquare || (e.dataTransfer && e.dataTransfer.getData("text/plain"));
        this.dragFromSquare = null;
        if (fromSq && fromSq !== item.sq) {
          this._attemptMove(fromSq, item.sq);
        }
      });

      fragment.appendChild(sqEl);
    }

    this.gridEl.innerHTML = "";
    this.gridEl.appendChild(fragment);

    // Trigger smooth FLIP animation on moved piece
    if (animateMove && animateMove.to && animStartRect) {
      const newToEl = this.gridEl.querySelector(`[data-square="${animateMove.to}"]`);
      const pieceEl = newToEl && newToEl.querySelector(".piece-wrapper");
      if (newToEl && pieceEl) {
        const endRect = newToEl.getBoundingClientRect();
        const dx = animStartRect.left - endRect.left;
        const dy = animStartRect.top - endRect.top;
        pieceEl.style.transition = "none";
        pieceEl.style.transform = `translate(${dx}px, ${dy}px)`;
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            pieceEl.style.transition = "transform 0.18s cubic-bezier(0.22, 1, 0.36, 1)";
            pieceEl.style.transform = "translate(0, 0)";
          });
        });
      }
    }
  }

  _highlightTargetsOnly(fromSq) {
    const targets = this._legalTargetsFor(fromSq);
    this.gridEl.querySelectorAll(".chess-square").forEach((el) => {
      el.classList.remove("selected");
      el.querySelectorAll(".legal-dot, .legal-capture-ring").forEach((d) => d.remove());
      const sq = el.dataset.square;
      if (sq === fromSq) el.classList.add("selected");
      if (targets.has(sq)) {
        const dot = document.createElement("div");
        dot.className = this.boardMap[sq] ? "legal-capture-ring" : "legal-dot";
        el.appendChild(dot);
      }
    });
  }

  _handleSquareClick(sq) {
    if (!this.interactive) return;

    if (this.selectedSquare) {
      if (this.selectedSquare === sq) {
        this.selectedSquare = null;
        this.render();
        return;
      }
      const targets = this._legalTargetsFor(this.selectedSquare);
      if (targets.has(sq)) {
        this._attemptMove(this.selectedSquare, sq);
        return;
      }
    }

    if (this._canPickPiece(sq)) {
      this.selectedSquare = sq;
      this.render();
    } else if (this.selectedSquare) {
      this.selectedSquare = null;
      this.render();
    }
  }

  _attemptMove(fromSq, toSq) {
    const candidates = (this.legalMoves[fromSq] || []).filter((m) => m.to === toSq);
    if (candidates.length === 0) {
      this.selectedSquare = null;
      this.render();
      return;
    }

    // Check if pawn promotion choices exist
    const promoMoves = candidates.filter((m) => Boolean(m.promotion));
    if (promoMoves.length > 0) {
      const piece = this.boardMap[fromSq];
      const isWhite = ChessBoardUI.isWhitePiece(piece);
      this._showPromotionModal(isWhite, promoMoves);
      return;
    }

    this.selectedSquare = null;
    this.onMove(candidates[0].uci);
  }

  _showPromotionModal(isWhite, promoMoves) {
    const order = ["q", "r", "b", "n"];
    this.promoChoices.innerHTML = "";
    for (const p of order) {
      const match = promoMoves.find((m) => m.promotion === p);
      if (!match) continue;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "promotion-btn";
      btn.title = `Promote to ${p.toUpperCase()}`;
      const sym = isWhite ? p.toUpperCase() : p;
      btn.innerHTML = window.ChessPieces.getSvg(sym);
      btn.addEventListener("click", () => {
        this.hidePromotion();
        this.selectedSquare = null;
        this.onMove(match.uci);
      });
      this.promoChoices.appendChild(btn);
    }
    this.promoOverlay.classList.remove("d-none");
  }

  hidePromotion() {
    this.promoOverlay.classList.add("d-none");
  }
};
