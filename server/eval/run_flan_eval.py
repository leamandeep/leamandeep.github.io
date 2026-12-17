"""Flan-T5-base INT8 fact eval against reference Flan-large FP32 baselines.

Uses this server's own meta/prompt/FlanReader (CPU dynamic INT8, no caption),
scores the same 12 fact questions as the reference ``eval/tiny_eval.py``
(int facts exact, float facts within 0.5 m, zero-prerequisite facts skipped),
and writes JSON next to this script (never into the reference repo).

Run (reference venv has torch/transformers/laspy on this host):
  D:/lidar-vlm/.venv/Scripts/python.exe server/eval/run_flan_eval.py \
      --laz D:/lidar-vlm/outputs/segmented.laz --baseline D:/lidar-vlm/eval/results_trees.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.chat import FlanReader  # noqa: E402
from app.meta import extract_tile_meta  # noqa: E402
from app.prompt import build_prompt  # noqa: E402

FACT_QUESTIONS = [
    ("How many points are in this tile?", "point_count", "int", None),
    ("How many SAM mask segments are in this tile?", "segment_count", "int", None),
    ("How many vegetation canopy patches are there?", "vegetation_patch_count", "int", None),
    ("How many buildings are there?", "building_object_count", "int", None),
    ("What is the minimum ground elevation in metres?", "dtm_min", "float", None),
    ("What is the median ground elevation in metres?", "dtm_median", "float", None),
    ("What is the maximum ground elevation in metres?", "dtm_max", "float", None),
    ("What is the highest surface elevation in metres?", "dsm_max", "float", None),
    ("What is the maximum canopy height in metres?", "chm_max", "float", None),
    ("What is the median canopy height in metres?", "chm_median", "float", None),
    ("What is the average building height above ground in metres?", "building_height_mean", "float", "building_point_count"),
    ("What is the maximum building height above ground in metres?", "building_height_max", "float", "building_point_count"),
]


def parse_number(text: str | None) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", text or "")
    return float(m.group()) if m else None


def close(pred, truth, kind) -> bool:
    if pred is None:
        return False
    if kind == "int":
        return abs(pred - truth) < 0.5
    return abs(pred - truth) <= 0.5


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--laz", required=True)
    p.add_argument("--baseline", default=None, help="reference results_*.json to compare against")
    p.add_argument("--out", default=str(Path(__file__).with_name("results_int8.json")))
    args = p.parse_args()

    laz = Path(args.laz)
    meta = extract_tile_meta(laz)
    t0 = time.time()
    reader = FlanReader.load(device="cpu")
    load_s = time.time() - t0
    print(f"flan loaded (INT8, cpu) in {load_s:.1f}s; tile {meta.point_count} pts, {meta.segment_count} segments", flush=True)

    rows, correct, total = [], 0, 0
    for question, name, kind, requires in FACT_QUESTIONS:
        truth = getattr(meta, name)
        truth = truth if isinstance(truth, int) else float(truth)
        if (kind == "int" and truth == 0) or (requires and not getattr(meta, requires)):
            rows.append({"question": question, "fact": name, "truth": truth, "answer": None,
                         "predicted": None, "scored": False, "correct": None,
                         "note": "not applicable on this tile; skipped"})
            continue
        answer = reader.answer(build_prompt(meta, question), caption=None)
        pred = parse_number(answer)
        ok = close(pred, truth, kind)
        total += 1
        correct += int(ok)
        rows.append({"question": question, "fact": name, "truth": truth, "answer": answer,
                     "predicted": pred, "scored": True, "correct": ok, "note": ""})
        print(f"[{'OK' if ok else 'XX'}] {name}: {answer} | truth {truth}", flush=True)

    result = {
        "laz": str(laz), "model": "google/flan-t5-base (dynamic INT8, CPU)", "caption": None,
        "load_seconds": round(load_s, 1),
        "numeric": {"scored": total, "correct": correct,
                    "accuracy": round(correct / total, 4) if total else None, "rows": rows},
    }
    if args.baseline:
        base = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        result["baseline"] = {"path": str(args.baseline), "models": base.get("models"),
                              "numeric": {k: base["numeric"][k] for k in ("scored", "correct", "accuracy")}}
        result["accuracy_delta"] = round(result["numeric"]["accuracy"] - base["numeric"]["accuracy"], 4)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"numeric accuracy: {correct}/{total} ; delta vs baseline: {result.get('accuracy_delta')}")
    print(f"written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
