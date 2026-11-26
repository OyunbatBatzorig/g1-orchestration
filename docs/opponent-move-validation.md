# Opponent move validation (design note, full-game scope)

Status: **TODO / future scope.** Not part of the core thesis (A/B/C, 180 trials),
but needed for the long-term goal: a full chess game vs the G1.
A first version exists: `BoardState.infer_opponent_move()` (+ 2 tests).

## Idea
In a full game the robot must also check the HUMAN's move, not only its own.

1. Before the human's turn, the robot knows the board (`BoardState`).
2. After the human signals "done" (button / chess clock / hand out of view for N frames),
   perception returns `{square: symbol}`.
3. `infer_opponent_move(observed)` tries every legal move; if exactly one produces the
   observed board, the move is accepted and applied with `apply_move`.
4. Otherwise status = `unexplained` and a first-guess `suspected` reason is given.
   The robot asks the human to fix the board (or, later, the LLM explains the problem).

## Cases to classify
| # | Case | How it looks in the diff | Handling |
|---|---|---|---|
| 1 | Illegal move (incl. leaving own king in check) | 1 square emptied, 1 filled, but no legal move matches | `illegal_move` → ask to take back |
| 2 | Piece removed without capture | more squares emptied than filled | `piece_removed` |
| 3 | Piece added | more filled than emptied | `piece_added` |
| 4 | Pieces swapped / relocated | same squares occupied, different pieces | `piece_swapped_or_misread` |
| 5 | Accidental displacement (piece knocked, off-centre) | piece between squares / low confidence | perception tolerance; ask to re-centre, not cheating |
| 6 | Perception error (robot misread) | any of the above but low confidence | re-observe 3x (stable reading) before judging |
| 7 | Move not finished | hand in view, or changes still happening | wait until stable; do not judge mid-move |
| 8 | Special moves | castling: 2 pieces move; en passant: captured pawn not on target square; promotion: piece type changes | handled automatically because we match against all legal moves |
| 9 | Wrong side moved / two moves in a row | own pieces moved, or diff explained only by 2 moves | `wrong_side_moved` / `multiple_changes` |

## Open questions
- How does the human signal "my move is done"? (chess clock button is simplest)
- Promotion piece: python-chess knows the piece type, but perception must distinguish
  queen vs knight etc. reliably.
- Cases 5–7 depend on perception confidence scores (week 8 pipeline).

## Promotion: captured zone + proxy pieces (decided 2026-11-24)
**No reserve zone, no spare pieces to print.** Only one off-board zone:
- **CAPTURED**: captured pieces and promoted pawns go here (fixed slots, also in the MuJoCo scene).

Robot's own promotion (`plan_physical_steps`):
1. (capture-promotion only) remove the opponent piece → CAPTURED
2. If a matching piece is in CAPTURED (e.g. a queen captured earlier):
   pawn → CAPTURED, then that piece CAPTURED → promotion square.
3. Otherwise **proxy**: the pawn simply moves to the promotion square and stays.
   Software re-labels it (python-chess says queen). Zero extra motion, fastest.
   Logged as e.g. `g8: physical=white pawn, logical=white queen` (`describe_proxies()`).

Consequences:
- **python-chess (`BoardState`) is the source of truth for piece types.**
- **Perception only needs occupancy + colour per square** (`color_only=True` in
  `compare_with_observation` / `infer_opponent_move`). A shape classifier would be
  confused by proxies, so we do not need one.
- `proxies` ({square: physical symbol}) moves with the piece; when a proxy is captured
  the *physical* piece (a pawn) goes to CAPTURED.
- Show proxies to the human (log / UI annotation). Optional real-world convention:
  an upside-down rook = queen.
- Opponent promotion: if the human leaves a pawn on the last rank, `infer_opponent_move`
  accepts it as a promotion with `proxy=True, confirm_promotion=True` (queen assumed;
  ask the human which piece they meant). `apply_move(..., physical_promotion_piece="p")` records the proxy.

Tests: 23 total pass (captured-queen reuse, capture-promotion order, robot proxy,
proxy moving and being captured, colour-only perception, opponent promotion with and without proxy).

## Game rule: where captured pieces go (2026-11-25)
The human puts the robot's pieces that they capture into the fixed CAPTURED slots beside
the board (robot-reachable), not in front of themselves. Example: the human captured the
robot's knight; later the robot promotes to a knight and fetches it from that slot. If the
piece is not found there, the proxy fallback applies.

## MuJoCo scene plan (week 2)
Board + 32 pieces + one CAPTURED zone (≥16 slots per side), within the G1 arm's
reach and in camera view. No reserve zone.
