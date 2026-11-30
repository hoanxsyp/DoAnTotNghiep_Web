#!/usr/bin/env python3
"""Tải / upload 2 model PhoBERT (intent + NER) của chatbot qua Hugging Face Hub.

Cấu hình (repo, revision, thư mục đích) nằm ở scripts/models.conf.
Hướng dẫn đầy đủ: MODELS_GUIDE.md (thư mục chatbot/).

    python scripts/hf_models.py download            # dev: tải model về đúng chỗ
    python scripts/hf_models.py status              # xem model local có khớp models.conf không
    python scripts/hf_models.py upload [--private]  # chủ model: đẩy model mới + cập nhật revision

Chạy từ thư mục nào cũng được — mọi đường dẫn tính theo vị trí file này.
Cần: pip install -U huggingface_hub
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
CHATBOT_DIR = SCRIPT_DIR.parent
CONF_PATH = SCRIPT_DIR / "models.conf"
MARKER = ".hf_revision"  # ghi hash đã tải vào trong thư mục model
MODELS = ("INTENT", "NER")
UPLOAD_IGNORE = ["training_args.bin", MARKER, ".cache/*", ".cache/**"]

# Console Windows đôi khi không phải UTF-8 → in tiếng Việt bị lỗi.
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except Exception:
        pass


def die(msg: str) -> None:
    print(f"[LỖI] {msg}", file=sys.stderr)
    sys.exit(1)


def load_conf() -> dict[str, str]:
    if not CONF_PATH.exists():
        die(f"Không thấy {CONF_PATH}")
    conf: dict[str, str] = {}
    for line in CONF_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            conf[k.strip()] = v.strip()
    return conf


def model_cfg(conf: dict[str, str], name: str) -> tuple[str, str, Path]:
    try:
        repo = conf[f"HF_{name}_REPO"]
        rev = conf[f"HF_{name}_REVISION"] or "main"
        local = CHATBOT_DIR / conf[f"HF_{name}_DIR"]
    except KeyError as e:
        die(f"models.conf thiếu khoá {e}")
    if repo.startswith("CHANGE_ME/"):
        die(f"HF_{name}_REPO trong {CONF_PATH} chưa được cấu hình (vẫn là '{repo}').")
    return repo, rev, local


def read_marker(local: Path) -> str | None:
    p = local / MARKER
    return p.read_text(encoding="utf-8").strip() if p.exists() else None


def hub():
    try:
        import huggingface_hub
    except ImportError:
        die("Chưa cài huggingface_hub → chạy: pip install -U huggingface_hub")
    return huggingface_hub


def cmd_download(args) -> None:
    hf = hub()
    conf = load_conf()
    for name in MODELS:
        repo, rev, local = model_cfg(conf, name)
        have = read_marker(local)
        pinned = rev != "main"
        if pinned and have == rev and (local / "model.safetensors").exists() and not args.force:
            print(f"[{name}] đã đúng bản {rev[:10]} → bỏ qua")
            continue
        print(f"[{name}] tải {repo}@{rev[:10] if pinned else rev} → {local}")
        local.mkdir(parents=True, exist_ok=True)
        try:
            hf.snapshot_download(repo_id=repo, revision=rev, local_dir=str(local))
            sha = hf.HfApi().model_info(repo, revision=rev).sha
        except Exception as e:  # repo sai / private chưa login / mất mạng
            die(
                f"Tải {repo} thất bại: {e}\n"
                "  - Kiểm tra tên repo/revision trong scripts/models.conf\n"
                "  - Repo private → cần `hf auth login` (hoặc biến HF_TOKEN) bằng tài khoản có quyền"
            )
        (local / MARKER).write_text(sha + "\n", encoding="utf-8")
        print(f"[{name}] xong (revision {sha[:10]})")
    print("\nHoàn tất. Nếu container chatbot-nlu đang chạy: docker compose restart chatbot-nlu")


def cmd_status(args) -> None:
    conf = load_conf()
    stale = False
    for name in MODELS:
        repo, rev, local = model_cfg(conf, name)
        have = read_marker(local)
        exists = (local / "model.safetensors").exists()
        if not exists:
            state, stale = "CHƯA CÓ model → chạy download", True
        elif have is None:
            state = "có model (tự train/copy tay, không rõ revision)"
        elif rev == "main":
            state = f"có bản {have[:10]} (models.conf dùng 'main' — không kiểm tra được độ mới)"
        elif have == rev:
            state = "ĐÚNG bản trong models.conf"
        else:
            state, stale = f"CŨ ({have[:10]} ≠ {rev[:10]}) → chạy download", True
        print(f"[{name}] {repo}\n    {local}\n    {state}")
    sys.exit(1 if stale else 0)


def cmd_upload(args) -> None:
    hf = hub()
    conf = load_conf()
    api = hf.HfApi()
    text = CONF_PATH.read_text(encoding="utf-8")
    targets = [args.only.upper()] if args.only else list(MODELS)
    for name in targets:
        repo, _, local = model_cfg(conf, name)
        if not (local / "model.safetensors").exists():
            die(f"Không thấy {local / 'model.safetensors'}")
        api.create_repo(repo, repo_type="model", private=args.private, exist_ok=True)
        print(f"[{name}] upload {local} → {repo} (vài phút với ~500MB)...")
        info = api.upload_folder(
            repo_id=repo,
            folder_path=str(local),
            ignore_patterns=UPLOAD_IGNORE,
            commit_message=args.message or f"Update {name.lower()} model",
        )
        sha = info.oid
        (local / MARKER).write_text(sha + "\n", encoding="utf-8")
        text = re.sub(rf"(?m)^HF_{name}_REVISION=.*$", f"HF_{name}_REVISION={sha}", text)
        print(f"[{name}] xong → revision {sha}")
    CONF_PATH.write_text(text, encoding="utf-8")
    print(
        f"\nĐã cập nhật {CONF_PATH.relative_to(CHATBOT_DIR)}. Việc còn lại:\n"
        "  git add scripts/models.conf\n"
        '  git commit -m "chore(chatbot): cập nhật model PhoBERT"\n'
        "  git push\n"
        "rồi nhắc team chạy: python scripts/hf_models.py download"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("download", help="tải model theo models.conf")
    d.add_argument("--force", action="store_true", help="tải lại kể cả khi đã đúng bản")
    d.set_defaults(func=cmd_download)

    s = sub.add_parser("status", help="so model local với models.conf (exit 1 nếu thiếu/cũ)")
    s.set_defaults(func=cmd_status)

    u = sub.add_parser("upload", help="upload model local lên HF và ghi revision mới vào models.conf")
    u.add_argument("--private", action="store_true", help="tạo repo private (chỉ áp dụng khi repo chưa tồn tại)")
    u.add_argument("--only", choices=["intent", "ner"], help="chỉ upload 1 model")
    u.add_argument("-m", "--message", help="commit message trên HF")
    u.set_defaults(func=cmd_upload)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
