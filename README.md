# g1-orchestration

Diploma thesis code: an LLM-based agentic framework that orchestrates
perception / planning / manipulation tools for chess-piece tasks on a
stationary Unitree G1 (Dex1 gripper). The LLM never sends joint commands.

## Layout

| Folder | Contents |
|---|---|
| `world/` | Logical world state (`board_state.py`: chess rules via python-chess, move validator, move -> pick-and-place steps) |
| `tools/` | Tool layer given to the LLM (objects, segment, annotate, check_collision, preview, move_to, gripper) |
| `agent/` | Conditions A (scripted), B (LLM open-loop), C (LLM closed-loop) |
| `sim/` | MuJoCo backend (G1 model, board, pieces, cameras) |
| `real/` | Real-robot backend (unitree_sdk2_python) |
| `experiments/` | Trial runner and loggers (trials.csv, calls.jsonl) |
| `configs/` | Scenario and model configs |
| `docs/` | `hardware.md` and other notes |
| `tests/` | pytest tests |

## Setup (Ubuntu 22.04, Python 3.10+)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Future scope
- Opponent move validation for a full game: see `docs/opponent-move-validation.md`
  (`BoardState.infer_opponent_move`).
