# -*- coding: utf-8 -*-
"""Weekly data refresh, guarded model promotion, rollback and API reload."""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ENV = ROOT.parents[2] / ".env"
LOG_DIR = ROOT / "logs"
MODEL_DIR = ROOT / "models" / "hanoi_all"
PROCESSED_DIR = ROOT / "data" / "processed"
RUN_HISTORY = MODEL_DIR / "retrain_runs.jsonl"
DISTRICT_SLUGS = [
    "quan-ba-dinh", "quan-bac-tu-liem", "quan-cau-giay", "quan-dong-da",
    "quan-ha-dong", "quan-hai-ba-trung", "quan-hoan-kiem", "quan-hoang-mai",
    "quan-long-bien", "quan-nam-tu-liem", "quan-tay-ho", "quan-thanh-xuan",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def rel(path: str) -> str:
    return str(ROOT / path)


def load_project_env() -> None:
    """Load KEY=VALUE entries without overriding scheduler/container env."""
    if not PROJECT_ENV.exists():
        return
    for raw_line in PROJECT_ENV.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() and key.strip() not in os.environ:
            os.environ[key.strip()] = value.strip().strip('"\'')


def env_float(name: str, default: float) -> float:
    value = float(os.getenv(name, str(default)))
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    return value


def append_jsonl(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(payload, ensure_ascii=False) + "\n")


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def count_csv_rows(path: Path) -> int | None:
    if not path.exists():
        return None
    with path.open(encoding="utf-8-sig", errors="replace") as file:
        return max(sum(1 for _ in file) - 1, 0)


def run_step(name: str, command: list[str], log_file, status: dict) -> None:
    started = time.time()
    entry = {"name": name, "command": command, "started_at": now_iso(),
             "return_code": None, "duration_seconds": None}
    status["commands"].append(entry)
    line = f"\n=== {name} ===\n$ {' '.join(command)}\n"
    print(line, end="", flush=True)
    log_file.write(line)
    log_file.flush()
    process = subprocess.Popen(
        command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    assert process.stdout is not None
    for output_line in process.stdout:
        print(output_line, end="", flush=True)
        log_file.write(output_line)
    entry["return_code"] = process.wait()
    entry["duration_seconds"] = round(time.time() - started, 2)
    log_file.flush()
    if entry["return_code"] != 0:
        raise RuntimeError(f"Step failed: {name} (exit {entry['return_code']})")


def backup_directory(source: Path, destination: Path) -> bool:
    if not source.exists():
        return False
    shutil.copytree(source, destination)
    return True


def restore_directory(source: Path, destination: Path, existed: bool) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    if existed:
        shutil.copytree(source, destination)


def validate_model_artifact() -> None:
    import joblib
    model_path = MODEL_DIR / "model.joblib"
    if not model_path.is_file():
        raise RuntimeError("Candidate model.joblib was not created")
    if not callable(getattr(joblib.load(model_path), "predict", None)):
        raise RuntimeError("Candidate model does not expose predict()")


def evaluate_quality(incumbent: dict, candidate: dict) -> dict:
    reasons: list[str] = []
    new_metrics = candidate.get("metrics_temporal") or {}
    old_metrics = incumbent.get("metrics_temporal") or {}
    new_r2 = float(new_metrics.get("R2", float("nan")))
    new_mae = float(new_metrics.get("MAE", float("nan")))
    new_rmse = float(new_metrics.get("RMSE", float("nan")))
    new_samples = int(candidate.get("n_samples", 0))
    min_r2 = env_float("RETRAIN_MIN_TEMPORAL_R2", 0.45)
    max_r2_drop = env_float("RETRAIN_MAX_R2_DROP", 0.03)
    max_error_ratio = env_float("RETRAIN_MAX_ERROR_INCREASE_RATIO", 1.05)
    min_samples = int(os.getenv("RETRAIN_MIN_SAMPLES", "500"))
    min_sample_ratio = env_float("RETRAIN_MIN_SAMPLE_RATIO", 0.90)

    if candidate.get("model_type") != "LightGBM":
        reasons.append("selected model is not LightGBM")
    if not math.isfinite(new_r2) or new_r2 < min_r2:
        reasons.append(f"temporal R2 {new_r2!r} is below {min_r2}")
    if not math.isfinite(new_mae) or not math.isfinite(new_rmse):
        reasons.append("temporal MAE/RMSE is missing or invalid")
    if new_samples < min_samples:
        reasons.append(f"sample count {new_samples} is below {min_samples}")
    old_samples = int(incumbent.get("n_samples", 0))
    if old_samples and new_samples < old_samples * min_sample_ratio:
        reasons.append(f"sample count {new_samples} is below {min_sample_ratio:.0%} of incumbent {old_samples}")
    old_r2 = float(old_metrics.get("R2", float("nan")))
    if math.isfinite(old_r2) and new_r2 < old_r2 - max_r2_drop:
        reasons.append(f"temporal R2 dropped from {old_r2:.4f} to {new_r2:.4f}")
    for metric, new_value in (("MAE", new_mae), ("RMSE", new_rmse)):
        old_value = float(old_metrics.get(metric, float("nan")))
        if math.isfinite(old_value) and math.isfinite(new_value) and new_value > old_value * max_error_ratio:
            reasons.append(f"temporal {metric} increased from {old_value:.4f} to {new_value:.4f}")
    return {
        "accepted": not reasons, "reasons": reasons,
        "thresholds": {"min_temporal_r2": min_r2, "max_r2_drop": max_r2_drop,
                       "max_error_increase_ratio": max_error_ratio,
                       "min_samples": min_samples, "min_sample_ratio": min_sample_ratio},
    }


def reload_api() -> dict:
    url = os.getenv("RENTAL_API_RELOAD_URL", "http://localhost:8002/reload")
    token = os.getenv("AI_TRAINING_EXPORT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("AI_TRAINING_EXPORT_TOKEN is required for model reload")
    response = requests.post(url, headers={"X-AI-Reload-Token": token}, timeout=(5, 30))
    response.raise_for_status()
    payload = response.json()
    if payload.get("status") != "reloaded":
        raise RuntimeError(f"Unexpected reload response: {payload}")
    return payload


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-pages", type=int, default=20)
    parser.add_argument("--mogi-max-details", type=int, default=450)
    parser.add_argument("--webtro-page-size", type=int, default=500)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--districts", nargs="*", default=None)
    parser.add_argument("--skip-crawl", action="store_true")
    parser.add_argument("--skip-webtro", action="store_true")
    parser.add_argument("--skip-enrich", action="store_true")
    parser.add_argument("--skip-reload", action="store_true")
    parser.add_argument("--train-keras", action="store_true")
    return parser.parse_args()


def main() -> int:
    load_project_env()
    args = parse_args()
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"retrain_{run_id}.log"
    backup_root = LOG_DIR / f".rollback_{run_id}"
    model_backup, processed_backup = backup_root / "model", backup_root / "processed"
    incumbent = load_json(MODEL_DIR / "metadata.json")
    backed_up = accepted = False
    status = {"run_id": run_id, "started_at": now_iso(), "ended_at": None,
              "status": "running", "log_path": str(log_path), "commands": [],
              "dataset_rows": None, "metadata": {}, "quality_gate": None,
              "reload": None, "rollback": None, "error": None}

    try:
        with log_path.open("w", encoding="utf-8") as log_file:
            if not args.skip_crawl:
                if not args.skip_webtro:
                    run_step("export current Webtro listings",
                             [sys.executable, rel("crawlers/crawl_webtro.py"),
                              "--page-size", str(args.webtro_page_size)], log_file, status)
                for district in args.districts or DISTRICT_SLUGS:
                    run_step(f"crawl phongtro123 {district}",
                             [sys.executable, rel("crawlers/crawl_phongtro123.py"),
                              "--district", district, "--max-pages", str(args.max_pages)],
                             log_file, status)
                if args.mogi_max_details > 0:
                    run_step("crawl mogi", [sys.executable, rel("crawlers/crawl_mogi.py"),
                                             "--max-details", str(args.mogi_max_details)],
                             log_file, status)
            if not args.skip_enrich:
                run_step("enrich phongtro123 detail",
                         [sys.executable, rel("crawlers/enrich_detail.py"),
                          "--workers", str(args.workers)], log_file, status)

            backup_root.mkdir(parents=True, exist_ok=False)
            model_existed = backup_directory(MODEL_DIR, model_backup)
            processed_existed = backup_directory(PROCESSED_DIR, processed_backup)
            backed_up = True
            run_step("preprocess all raw data",
                     [sys.executable, rel("preprocessing/preprocess_all.py")], log_file, status)
            run_step("train comparison model",
                     [sys.executable, rel("training/train_compare.py"), "--data",
                      "data/processed/hanoi_all_clean.csv", "--name", "hanoi_all"],
                     log_file, status)
            if args.train_keras:
                run_step("train keras model", [sys.executable, rel("training/train_keras.py")],
                         log_file, status)

            validate_model_artifact()
            candidate = load_json(MODEL_DIR / "metadata.json")
            status["quality_gate"] = evaluate_quality(incumbent, candidate)
            if not status["quality_gate"]["accepted"]:
                raise RuntimeError("Candidate rejected by quality gate: " + "; ".join(status["quality_gate"]["reasons"]))
            accepted = True
            status["metadata"] = candidate
            status["dataset_rows"] = count_csv_rows(PROCESSED_DIR / "hanoi_all_clean.csv")
            status["reload"] = {"status": "skipped"} if args.skip_reload else reload_api()
        status["status"] = "success"
        return 0
    except Exception as exc:
        if backed_up and not accepted:
            try:
                restore_directory(model_backup, MODEL_DIR, model_existed)
                restore_directory(processed_backup, PROCESSED_DIR, processed_existed)
                status["rollback"] = {"status": "restored"}
            except Exception as rollback_exc:
                status["rollback"] = {"status": "failed", "error": str(rollback_exc)}
        status["status"] = "rejected" if status.get("quality_gate") else "failed"
        status["error"] = str(exc)
        print(f"\nFAILED: {exc}", file=sys.stderr)
        return 2 if status["status"] == "rejected" else 1
    finally:
        if backup_root.exists():
            shutil.rmtree(backup_root, ignore_errors=True)
        status["ended_at"] = now_iso()
        append_jsonl(RUN_HISTORY, status)
        print(f"\nRetrain status: {status['status']}")
        print(f"Log: {log_path}")
        print(f"History: {RUN_HISTORY}")


if __name__ == "__main__":
    raise SystemExit(main())
