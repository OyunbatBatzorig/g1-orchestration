"""Chess board state for the G1 tool-orchestration project.

This module is the *single source of truth* for the logical chess position.
It wraps ``python-chess`` so that we never re-implement chess rules ourselves.

Design rules (from the week-01 research brief, "ChatGPT for Robotics"):
- Every public function has a clear name and a docstring, because these
  functions will later be exposed to the LLM as tools.
- Each function does one thing.
- Results are plain dicts with ``ok`` / ``reason`` fields so the LLM can read
  them and replan.
- Move legality is checked here (the *validator*), never trusted from the LLM.

Squares use algebraic names: "a1" .. "h8". Pieces use python-chess symbols:
uppercase = white (P N B R Q K), lowercase = black (p n b r q k).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import chess

PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}

# No reserve zone and no spare pieces: promotion reuses a captured piece or uses a proxy.
# Off-board zones next to the board (fixed slots, also modelled in the MuJoCo scene):
# - CAPTURED: where removed pieces go (captured pieces, promoted pawns).
# - HUMAN: no piece available; the robot must ask the human to hand one over.
CAPTURED = "captured"
HUMAN = "human"
# PROXY: no spare piece is used; the pawn stays on the promotion square and is
# only RE-LABELLED (e.g. physical pawn, logical queen). Zero extra motion.
PROXY = "proxy"
GRAVEYARD = CAPTURED  # backward-compatible alias



@dataclass
class PhysicalStep:
    """One pick-and-place action the robot must perform.

    ``from_square`` / ``to_square`` are square names or CAPTURED.
    """

    from_square: str
    to_square: str
    piece: str  # python-chess symbol, e.g. "P" or "n"
    purpose: str  # "remove_captured", "move", "castle_rook", "promote_remove", "promote_place", "ask_human"

    def as_dict(self) -> dict:
        return {
            "from": self.from_square,
            "to": self.to_square,
            "piece": self.piece,
            "piece_name": piece_name(self.piece),
            "purpose": self.purpose,
        }


def piece_name(symbol: str) -> str:
    """Return a human-readable name like 'white pawn' for a symbol like 'P'."""
    p = chess.Piece.from_symbol(symbol)
    color = "white" if p.color == chess.WHITE else "black"
    return f"{color} {PIECE_NAMES[p.piece_type]}"


def _parse_square(name: str) -> int:
    try:
        return chess.parse_square(name.strip().lower())
    except (ValueError, AttributeError):
        raise ValueError(f"invalid square name: {name!r} (expected a1..h8)")


@dataclass
class BoardState:
    """Logical chess position plus helpers to turn moves into robot actions."""

    board: chess.Board = field(default_factory=chess.Board)
    captured: list[str] = field(default_factory=list)  # PHYSICAL symbols in the captured zone
    # Proxy pieces: {square: physical symbol} where the physical piece differs from
    # the logical one (e.g. {"e8": "P"} while python-chess says a queen is on e8).
    proxies: dict[str, str] = field(default_factory=dict)

    def inventory(self) -> dict:
        """Return off-board pieces and proxies: {captured, proxies}."""
        return {"captured": list(self.captured),
                "proxies": self.describe_proxies()}

    def describe_proxies(self) -> list[str]:
        """Human-readable proxy list, e.g. ['e8: physical=white pawn, logical=white queen']."""
        out = []
        for sq, phys in sorted(self.proxies.items()):
            logical = self.board.piece_at(_parse_square(sq)).symbol()
            out.append(f"{sq}: physical={piece_name(phys)}, logical={piece_name(logical)}")
        return out

    def _promotion_source(self, symbol: str) -> str:
        """Where the promotion piece comes from: a matching piece in CAPTURED, else PROXY."""
        return CAPTURED if symbol in self.captured else PROXY

    def physical_pieces(self) -> dict[str, str]:
        """What physically stands on the board: logical pieces with proxies applied."""
        out = self.list_pieces()
        out.update(self.proxies)
        return out

    def _physical_after(self, move: chess.Move, proxy_pawn: bool = False) -> dict[str, str]:
        """Physical board after ``move`` (board not changed)."""
        prox = dict(self.proxies)
        f, t = chess.square_name(move.from_square), chess.square_name(move.to_square)
        cap_sq = self._captured_square(move)
        if cap_sq is not None:
            prox.pop(chess.square_name(cap_sq), None)
        if f in prox:
            prox[t] = prox.pop(f)
        self.board.push(move)
        phys = {chess.square_name(s): p.symbol() for s, p in self.board.piece_map().items()}
        self.board.pop()
        if move.promotion and proxy_pawn:
            prox[t] = "P" if self.board.turn == chess.WHITE else "p"
        phys.update(prox)
        return phys

    # ----- construction / export -----------------------------------------
    @classmethod
    def from_fen(cls, fen: str) -> "BoardState":
        """Create a board from a FEN string (standard chess position notation)."""
        return cls(chess.Board(fen))

    @classmethod
    def from_pieces(cls, pieces: dict[str, str], white_to_move: bool = True) -> "BoardState":
        """Create a board from {square: symbol}, e.g. {"e2": "P", "e8": "k"}.

        Castling and en-passant rights are cleared, which is what we want for
        hand-made test scenarios.
        """
        b = chess.Board(None)
        for sq, sym in pieces.items():
            b.set_piece_at(_parse_square(sq), chess.Piece.from_symbol(sym))
        b.turn = chess.WHITE if white_to_move else chess.BLACK
        b.clear_stack()
        return cls(b)

    def fen(self) -> str:
        """Return the current position as a FEN string."""
        return self.board.fen()

    def side_to_move(self) -> str:
        """Return 'white' or 'black'."""
        return "white" if self.board.turn == chess.WHITE else "black"

    # ----- queries --------------------------------------------------------
    def get_piece_at(self, square: str) -> dict:
        """Return what stands on a square: {ok, square, piece, piece_name} (piece is None if empty)."""
        try:
            sq = _parse_square(square)
        except ValueError as e:
            return {"ok": False, "reason": str(e)}
        p = self.board.piece_at(sq)
        return {
            "ok": True,
            "square": chess.square_name(sq),
            "piece": p.symbol() if p else None,
            "piece_name": piece_name(p.symbol()) if p else None,
        }

    def list_pieces(self, color: str | None = None) -> dict[str, str]:
        """Return all pieces as {square: symbol}. ``color`` may be 'white', 'black' or None."""
        out = {}
        for sq, p in self.board.piece_map().items():
            if color == "white" and p.color != chess.WHITE:
                continue
            if color == "black" and p.color != chess.BLACK:
                continue
            out[chess.square_name(sq)] = p.symbol()
        return dict(sorted(out.items()))

    def legal_moves(self) -> list[str]:
        """Return all legal moves in UCI notation (e.g. 'e2e4', 'e7e8q')."""
        return sorted(m.uci() for m in self.board.legal_moves)

    # ----- validator ------------------------------------------------------
    def _to_move(self, from_square: str, to_square: str, promotion: str | None) -> chess.Move:
        f, t = _parse_square(from_square), _parse_square(to_square)
        promo = None
        if promotion:
            promo = chess.Piece.from_symbol(promotion.lower()).piece_type
        else:
            p = self.board.piece_at(f)
            # Auto-promote to queen when a pawn reaches the last rank.
            if p and p.piece_type == chess.PAWN and chess.square_rank(t) in (0, 7):
                promo = chess.QUEEN
        return chess.Move(f, t, promotion=promo)

    def validate_move(self, from_square: str, to_square: str, promotion: str | None = None) -> dict:
        """Check a move against the chess rules WITHOUT changing the board.

        Returns {ok, legal, reason, uci, is_capture, captured_piece, captured_square}.
        ``reason`` explains a rejection in plain words so the LLM can replan.
        """
        try:
            move = self._to_move(from_square, to_square, promotion)
        except ValueError as e:
            return {"ok": False, "legal": False, "reason": str(e)}

        mover = self.board.piece_at(move.from_square)
        base = {"ok": True, "uci": move.uci()}
        if mover is None:
            return {**base, "legal": False, "reason": f"no piece on {from_square}"}
        if mover.color != self.board.turn:
            return {**base, "legal": False,
                    "reason": f"{piece_name(mover.symbol())} on {from_square} cannot move: it is {self.side_to_move()}'s turn"}
        if move not in self.board.legal_moves:
            reason = "move breaks chess rules"
            if self.board.is_pseudo_legal(move):
                reason = "move would leave own king in check"
            return {**base, "legal": False, "reason": reason}

        cap_sq = self._captured_square(move)
        cap = self.board.piece_at(cap_sq) if cap_sq is not None else None
        return {
            **base,
            "legal": True,
            "reason": "legal",
            "is_capture": cap is not None,
            "captured_piece": cap.symbol() if cap else None,
            "captured_square": chess.square_name(cap_sq) if cap else None,
        }

    def _captured_square(self, move: chess.Move) -> int | None:
        if self.board.is_en_passant(move):
            # The captured pawn sits behind the target square.
            return chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
        if self.board.is_capture(move):
            return move.to_square
        return None

    # ----- move -> robot actions -----------------------------------------
    def plan_physical_steps(self, from_square: str, to_square: str, promotion: str | None = None) -> dict:
        """Translate a legal move into ordered pick-and-place steps for the robot.

        Order matters: a captured piece is removed to the graveyard BEFORE our
        piece is placed. Castling becomes king move + rook move. En passant
        removes the pawn behind the target square. Promotion removes the pawn
        and places the new piece, taken from the CAPTURED zone. If there is
        no matching captured piece, the pawn simply moves to the
        promotion square and stays there as a PROXY (re-labelled in software,
        e.g. physical pawn = logical queen). ``proxy`` in the result describes it.

        Returns {ok, legal, reason, steps: [ {from, to, piece, piece_name, purpose}, ... ]}.
        """
        check = self.validate_move(from_square, to_square, promotion)
        if not check.get("legal"):
            return {**check, "steps": []}
        move = chess.Move.from_uci(check["uci"])
        f, t = chess.square_name(move.from_square), chess.square_name(move.to_square)
        mover = self.proxies.get(f, self.board.piece_at(move.from_square).symbol())  # physical
        steps: list[PhysicalStep] = []
        proxy = None

        if check["is_capture"]:
            victim = self.proxies.get(check["captured_square"], check["captured_piece"])
            steps.append(PhysicalStep(check["captured_square"], CAPTURED, victim, "remove_captured"))

        if move.promotion:
            new_sym = chess.Piece(move.promotion, self.board.turn).symbol()
            src = self._promotion_source(new_sym)
            if src == PROXY:
                steps.append(PhysicalStep(f, t, mover, "promote_proxy"))
                proxy = {"square": t, "physical": mover, "logical": new_sym,
                         "label": f"{t}: physical={piece_name(mover)}, logical={piece_name(new_sym)}"}
            else:
                steps.append(PhysicalStep(f, CAPTURED, mover, "promote_remove"))
                steps.append(PhysicalStep(src, t, new_sym, "promote_place"))
        else:
            steps.append(PhysicalStep(f, t, mover, "move"))

        if self.board.is_castling(move):
            rank = chess.square_rank(move.from_square)
            kingside = chess.square_file(move.to_square) == 6
            rf, rt = (7, 5) if kingside else (0, 3)
            rook = self.board.piece_at(chess.square(rf, rank)).symbol()
            steps.append(PhysicalStep(chess.square_name(chess.square(rf, rank)),
                                      chess.square_name(chess.square(rt, rank)), rook, "castle_rook"))

        return {**check, "proxy": proxy, "steps": [s.as_dict() for s in steps]}

    def apply_move(self, from_square: str, to_square: str, promotion: str | None = None,
                   physical_promotion_piece: str | None = None) -> dict:
        """Validate and apply a move; also update off-board inventory and proxies.

        Works for both sides. For a promotion:
        - robot move: leave ``physical_promotion_piece`` None; the source is
          chosen like in ``plan_physical_steps`` (CAPTURED, else PROXY).
        - human move: pass what the camera sees on the promotion square. A pawn
          there means the human used a proxy (no inventory change).
        Returns the validation dict plus ``fen``, ``inventory`` and ``promotion_source``.
        """
        check = self.validate_move(from_square, to_square, promotion)
        if check.get("legal"):
            move = chess.Move.from_uci(check["uci"])
            f, t = chess.square_name(move.from_square), chess.square_name(move.to_square)
            mover = self.proxies.pop(f, self.board.piece_at(move.from_square).symbol())  # physical
            if check["is_capture"]:
                cs = check["captured_square"]
                self.captured.append(self.proxies.pop(cs, check["captured_piece"]))
            if move.promotion:
                new_sym = chess.Piece(move.promotion, self.board.turn).symbol()
                phys = physical_promotion_piece
                if phys is not None and phys.lower() == "p":
                    src = PROXY
                else:
                    src = self._promotion_source(new_sym)
                if src == PROXY:
                    self.proxies[t] = mover
                else:
                    self.captured.remove(new_sym)
                    self.captured.append(mover)
                check["promotion_source"] = src
            elif mover != self.board.piece_at(move.from_square).symbol():
                self.proxies[t] = mover  # a proxy piece moved on
            self.board.push(move)
            check["fen"] = self.fen()
            check["inventory"] = self.inventory()
        return check

    # ----- verify (closed loop) ------------------------------------------
    @staticmethod
    def _same(a: str, b: str, color_only: bool) -> bool:
        return a.isupper() == b.isupper() if color_only else a == b

    def compare_with_observation(self, observed: dict[str, str], color_only: bool = False) -> dict:
        """Compare the expected board with what perception saw.

        ``observed`` is {square: symbol} from the camera. Returns
        {ok, matches, missing, unexpected, wrong_piece}, where:
        - missing: squares that should have a piece but look empty
        - unexpected: squares that look occupied but should be empty
        - wrong_piece: {square: {expected, observed}}
        This is what condition C uses to detect failures and replan.

        The comparison uses the PHYSICAL board (proxies applied). With
        ``color_only=True`` perception only needs occupancy + colour per square
        (any uppercase = white, lowercase = black); piece types come from
        python-chess. This is the recommended mode because proxies would
        confuse a shape classifier.
        """
        expected = self.physical_pieces()
        obs = {k.lower(): v for k, v in observed.items()}
        missing = sorted(s for s in expected if s not in obs)
        unexpected = sorted(s for s in obs if s not in expected)
        wrong = {s: {"expected": expected[s], "observed": obs[s]}
                 for s in expected if s in obs and not self._same(obs[s], expected[s], color_only)}
        return {
            "ok": True,
            "matches": not (missing or unexpected or wrong),
            "missing": missing,
            "unexpected": unexpected,
            "wrong_piece": wrong,
        }

    # ----- opponent move check (full-game scope) -------------------------
    def infer_opponent_move(self, observed: dict[str, str], color_only: bool = False) -> dict:
        """Find which legal move turns the current board into ``observed``.

        Use after the human's turn: ``observed`` is {square: symbol} from the
        camera. We try every legal move and keep the one whose result matches
        the observation exactly. This automatically handles castling, en
        passant and promotion. The board is NOT changed.

        A promotion where the pawn physically stays a pawn (proxy) is accepted;
        then ``proxy`` = True and ``confirm_promotion`` = True (ask the human
        which piece they meant; queen is assumed).

        Returns {ok, status, uci?, proxy?, confirm_promotion?, diff}, where status is:
        - "no_change": nothing moved (human has not moved yet)
        - "legal_move": a legal move explains the change (``uci``)
        - "unexplained": no legal move explains it; ``diff`` lists what changed
          and ``suspected`` gives a first guess (see docs/opponent-move-validation.md)
        """
        obs = {k.lower(): v for k, v in observed.items()}
        diff = self.compare_with_observation(obs, color_only)
        if diff["matches"]:
            return {"ok": True, "status": "no_change", "diff": diff}

        def same_board(a: dict, b: dict) -> bool:
            return a.keys() == b.keys() and all(self._same(a[k], b[k], color_only) for k in a)

        matches = []  # (move, proxy)
        for move in self.board.legal_moves:
            for proxy in ((False, True) if move.promotion else (False,)):
                if same_board(self._physical_after(move, proxy), obs):
                    matches.append((move, proxy))
        if matches:
            # Several matches only differ in the promotion piece -> prefer queen, ask to confirm.
            matches.sort(key=lambda m: (m[0].promotion != chess.QUEEN, m[1]))
            move, proxy = matches[0]
            ambiguous = len({m[0].uci() for m in matches}) > 1
            out = {"ok": True, "status": "legal_move", "uci": move.uci(), "diff": diff}
            if move.promotion:
                out["proxy"] = proxy
                out["confirm_promotion"] = proxy or ambiguous
            return out
        return {"ok": True, "status": "unexplained", "suspected": self._guess_problem(diff, obs), "diff": diff}

    def _guess_problem(self, diff: dict, obs: dict[str, str]) -> str:
        expected = self.physical_pieces()
        n_missing, n_extra = len(diff["missing"]), len(diff["unexpected"])
        moved_colors = {expected[s].isupper() for s in diff["missing"]}
        mover_is_white = self.board.turn == chess.WHITE
        if diff["wrong_piece"] and not (n_missing or n_extra):
            return "piece_swapped_or_misread"
        if n_missing == 1 and n_extra == 1:
            if moved_colors and moved_colors != {mover_is_white}:
                return "wrong_side_moved"
            return "illegal_move"
        if n_missing > n_extra:
            return "piece_removed"
        if n_extra > n_missing:
            return "piece_added"
        return "multiple_changes"
