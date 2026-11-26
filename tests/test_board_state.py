import pytest

from world.board_state import CAPTURED, GRAVEYARD, BoardState


def test_start_position_has_32_pieces_and_20_moves():
    b = BoardState()
    assert len(b.list_pieces()) == 32
    assert len(b.legal_moves()) == 20
    assert b.side_to_move() == "white"


def test_get_piece_at():
    b = BoardState()
    assert b.get_piece_at("e1")["piece"] == "K"
    assert b.get_piece_at("e4")["piece"] is None
    assert b.get_piece_at("z9")["ok"] is False


def test_legal_simple_move():
    r = BoardState().validate_move("e2", "e4")
    assert r["legal"] and not r["is_capture"] and r["uci"] == "e2e4"


@pytest.mark.parametrize("frm,to,reason_part", [
    ("e2", "e5", "rules"),
    ("e4", "e5", "no piece"),
    ("e7", "e5", "black"),
])
def test_illegal_moves_have_reason(frm, to, reason_part):
    r = BoardState().validate_move(frm, to)
    assert r["legal"] is False
    assert reason_part in r["reason"]


def test_pinned_piece_reports_check():
    # White bishop on e2 is pinned by black rook on e8 against king on e1.
    b = BoardState.from_pieces({"e1": "K", "e2": "B", "e8": "r", "a8": "k"})
    r = b.validate_move("e2", "d3")
    assert not r["legal"] and "check" in r["reason"]


def test_validate_does_not_change_board():
    b = BoardState()
    fen = b.fen()
    b.validate_move("e2", "e4")
    b.plan_physical_steps("e2", "e4")
    assert b.fen() == fen


def test_capture_removes_victim_first():
    b = BoardState.from_pieces({"e1": "K", "a8": "k", "d4": "P", "e5": "p"})
    r = b.plan_physical_steps("d4", "e5")
    assert r["is_capture"]
    assert [s["purpose"] for s in r["steps"]] == ["remove_captured", "move"]
    assert r["steps"][0] == {"from": "e5", "to": CAPTURED, "piece": "p",
                             "piece_name": "black pawn", "purpose": "remove_captured"}


def test_en_passant_removes_pawn_behind():
    b = BoardState.from_fen("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    r = b.plan_physical_steps("e5", "d6")
    assert r["captured_square"] == "d5"
    assert r["steps"][0]["from"] == "d5"


def test_castling_moves_rook_too():
    b = BoardState.from_fen("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
    steps = b.plan_physical_steps("e1", "g1")["steps"]
    assert [(s["from"], s["to"]) for s in steps] == [("e1", "g1"), ("h1", "f1")]


def test_promotion_defaults_to_queen():
    b = BoardState.from_pieces({"e1": "K", "a8": "k", "g7": "P"})
    r = b.plan_physical_steps("g7", "g8")
    assert r["uci"] == "g7g8q"
    assert r["proxy"]["logical"] == "Q"  # no captured queen -> proxy


def test_apply_move_updates_board_and_turn():
    b = BoardState()
    r = b.apply_move("e2", "e4")
    assert r["legal"] and b.get_piece_at("e4")["piece"] == "P"
    assert b.side_to_move() == "black"
    assert b.apply_move("d2", "d4")["legal"] is False  # not white's turn


def test_compare_with_observation_detects_errors():
    b = BoardState.from_pieces({"e1": "K", "e8": "k", "e4": "P"})
    assert b.compare_with_observation({"e1": "K", "e8": "k", "e4": "P"})["matches"]
    r = b.compare_with_observation({"e1": "K", "e8": "k", "e5": "P"})
    assert not r["matches"]
    assert r["missing"] == ["e4"] and r["unexpected"] == ["e5"]
    r = b.compare_with_observation({"e1": "K", "e8": "k", "e4": "N"})
    assert r["wrong_piece"] == {"e4": {"expected": "P", "observed": "N"}}


# ---- opponent move check ----
def _after(b, uci):
    import chess
    bb = b.board.copy(); bb.push(chess.Move.from_uci(uci))
    return {chess.square_name(s): p.symbol() for s, p in bb.piece_map().items()}


def test_infer_opponent_legal_move_and_castling():
    b = BoardState.from_fen("4k2r/8/8/8/8/8/8/4K3 b k - 0 1")
    assert b.infer_opponent_move(b.list_pieces())["status"] == "no_change"
    r = b.infer_opponent_move(_after(b, "e8g8"))
    assert r["status"] == "legal_move" and r["uci"] == "e8g8"


def test_infer_opponent_problems():
    b = BoardState()  # white to move
    obs = b.list_pieces()
    illegal = dict(obs); illegal.pop("e2"); illegal["e5"] = "P"
    assert b.infer_opponent_move(illegal)["suspected"] == "illegal_move"
    wrong = dict(obs); wrong.pop("e7"); wrong["e5"] = "p"
    assert b.infer_opponent_move(wrong)["suspected"] == "wrong_side_moved"
    removed = dict(obs); removed.pop("d8")
    assert b.infer_opponent_move(removed)["suspected"] == "piece_removed"
    added = dict(obs); added["e4"] = "Q"
    assert b.infer_opponent_move(added)["suspected"] == "piece_added"
    swapped = dict(obs); swapped["b1"], swapped["c1"] = "B", "N"
    assert b.infer_opponent_move(swapped)["suspected"] == "piece_swapped_or_misread"


# ---- promotion: matching captured piece first, else proxy (no reserve zone) ----
from world.board_state import CAPTURED, PROXY


def test_promotion_reuses_captured_queen():
    b = BoardState.from_pieces({"e1": "K", "a8": "k", "g7": "P"})
    b.captured.append("Q")
    steps = b.plan_physical_steps("g7", "g8")["steps"]
    assert [(s["from"], s["to"], s["piece"]) for s in steps] == [("g7", CAPTURED, "P"), (CAPTURED, "g8", "Q")]
    r = b.apply_move("g7", "g8")
    assert r["promotion_source"] == CAPTURED
    assert b.inventory() == {"captured": ["P"], "proxies": []}


def test_capture_promotion_removes_victim_first():
    b = BoardState.from_pieces({"e1": "K", "a8": "k", "g7": "P", "h8": "r"})
    b.captured.append("Q")
    steps = b.plan_physical_steps("g7", "h8")["steps"]
    assert [s["purpose"] for s in steps] == ["remove_captured", "promote_remove", "promote_place"]


def test_proxy_promotion_when_no_captured_queen():
    b = BoardState.from_pieces({"e1": "K", "a8": "k", "g7": "P"})
    r = b.plan_physical_steps("g7", "g8")
    assert [s["purpose"] for s in r["steps"]] == ["promote_proxy"]
    assert r["proxy"]["physical"] == "P" and r["proxy"]["logical"] == "Q"
    a = b.apply_move("g7", "g8")
    assert a["promotion_source"] == PROXY
    assert b.get_piece_at("g8")["piece"] == "Q"          # logical: queen
    assert b.physical_pieces()["g8"] == "P"              # physical: pawn
    assert b.describe_proxies() == ["g8: physical=white pawn, logical=white queen"]
    assert b.compare_with_observation({"e1": "K", "a8": "k", "g8": "P"})["matches"]


def test_proxy_moves_with_piece_and_is_captured_as_pawn():
    b = BoardState.from_pieces({"e1": "K", "a8": "k", "g7": "P", "h2": "r"})
    assert b.apply_move("g7", "g8")["legal"]      # proxy queen on g8 (check!)
    assert b.apply_move("a8", "a7")["legal"]      # black king steps away
    assert b.apply_move("g8", "g2")["legal"]      # proxy queen moves like a queen
    assert b.proxies == {"g2": "P"}
    assert b.plan_physical_steps("h2", "g2")["steps"][0]["piece"] == "P"
    b.apply_move("h2", "g2")                      # black rook captures the proxy queen
    assert b.proxies == {} and b.captured[-1] == "P"


def test_color_only_perception():
    b = BoardState()
    obs = {sq: ("X" if s.isupper() else "x") for sq, s in b.list_pieces().items()}
    assert b.compare_with_observation(obs, color_only=True)["matches"]


def test_opponent_promotion_is_recognised():
    b = BoardState.from_pieces({"e1": "K", "a8": "k", "b2": "p"}, white_to_move=False)
    b.captured.append("q")
    r = b.infer_opponent_move({"e1": "K", "a8": "k", "b1": "q"})
    assert r["status"] == "legal_move" and r["uci"] == "b2b1q" and r["proxy"] is False
    b.apply_move("b2", "b1", "q", physical_promotion_piece="q")
    assert b.captured == ["p"]


def test_opponent_proxy_promotion_needs_confirmation():
    b = BoardState.from_pieces({"e1": "K", "a8": "k", "b2": "p"}, white_to_move=False)
    r = b.infer_opponent_move({"e1": "K", "a8": "k", "b1": "p"})
    assert r["status"] == "legal_move" and r["uci"] == "b2b1q"
    assert r["proxy"] and r["confirm_promotion"]
    b.apply_move("b2", "b1", "q", physical_promotion_piece="p")
    assert b.proxies == {"b1": "p"}
