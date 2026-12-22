#!/usr/bin/env python3
"""Drag-and-drop uploader for the windcorner-picture GitHub repository.

The script accepts files or folders as command-line arguments, uploads supported
media files through GitHub's Contents API, and writes a text file containing the
original names and jsDelivr links.
"""

from __future__ import annotations

import base64
import getpass
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Iterable


OWNER = "601816594wq-cloud"
REPO = "windcorner-picture"
BRANCH = "main"
UPLOAD_ROOT = "uploads"
MAX_BYTES = 95 * 1024 * 1024

SUPPORTED_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".ico", ".avif",
    ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma",
    ".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v", ".wmv",
}

APP_DIR = Path(os.getenv("APPDATA", Path.home())) / "WindcornerPicture"
CONFIG_PATH = APP_DIR / "config.json"


def api_url(path: str) -> str:
    return f"https://api.github.com{path}"


def load_config() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def save_config(config: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def ask_for_token() -> str:
    print("首次使用需要 GitHub Fine-grained Personal Access Token。")
    print("请创建只允许访问 601816594wq-cloud/windcorner-picture 的 Contents 读写权限的令牌。")
    token = getpass.getpass("粘贴 Token（输入时不会显示）：").strip()
    if not token:
        raise RuntimeError("没有提供 GitHub Token。")
    save_config({"token": token})
    print(f"Token 已保存到本机：{CONFIG_PATH}")
    return token


def get_token() -> str:
    env_token = os.getenv("GITHUB_TOKEN", "").strip()
    if env_token:
        return env_token
    config = load_config()
    token = str(config.get("token", "")).strip()
    return token or ask_for_token()


def request_json(method: str, path: str, token: str, payload: dict | None = None) -> tuple[int, dict]:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(api_url(path), data=data, method=method)
    request.add_header("Accept", "application/vnd.github+json")
    request.add_header("X-GitHub-Api-Version", "2022-11-28")
    request.add_header("User-Agent", "windcorner-picture-uploader")
    request.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(body)
        except json.JSONDecodeError:
            detail = {"message": body}
        return error.code, detail


def validate_token(token: str) -> None:
    status, body = request_json("GET", f"/repos/{OWNER}/{REPO}", token)
    if status != 200:
        message = body.get("message", "GitHub API 请求失败")
        raise RuntimeError(f"无法访问仓库，HTTP {status}：{message}")


def iter_media_files(inputs: Iterable[str]) -> list[Path]:
    files: list[Path] = []
    seen: set[str] = set()
    for raw in inputs:
        path = Path(raw).expanduser()
        if not path.exists():
            print(f"跳过不存在的路径：{path}")
            continue
        candidates = path.rglob("*") if path.is_dir() else [path]
        for candidate in candidates:
            if not candidate.is_file() or candidate.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            key = str(candidate.resolve()).casefold()
            if key not in seen:
                seen.add(key)
                files.append(candidate)
    return files


def safe_remote_name(file_path: Path) -> str:
    # Keep the original file name, while avoiding control characters in URLs.
    cleaned = "".join(ch for ch in file_path.name if ord(ch) >= 32 and ch not in "\\/\r\n\t")
    return cleaned or f"file-{int(time.time())}{file_path.suffix.lower()}"


def remote_path_for(file_path: Path, batch_stamp: str) -> str:
    return f"{UPLOAD_ROOT}/{batch_stamp}/{safe_remote_name(file_path)}"


def get_existing_sha(remote_path: str, token: str) -> str | None:
    encoded = urllib.parse.quote(remote_path, safe="/")
    status, body = request_json("GET", f"/repos/{OWNER}/{REPO}/contents/{encoded}?ref={urllib.parse.quote(BRANCH)}", token)
    if status == 200 and isinstance(body, dict):
        return body.get("sha")
    if status == 404:
        return None
    raise RuntimeError(f"检查远程文件失败，HTTP {status}：{body.get('message', '')}")


def upload_file(file_path: Path, remote_path: str, token: str) -> str:
    size = file_path.stat().st_size
    if size > MAX_BYTES:
        raise RuntimeError(f"文件超过 95 MiB GitHub API 安全上限：{file_path.name}")
    content = base64.b64encode(file_path.read_bytes()).decode("ascii")
    payload = {
        "message": f"Upload {remote_path}",
        "content": content,
        "branch": BRANCH,
    }
    existing_sha = get_existing_sha(remote_path, token)
    if existing_sha:
        payload["sha"] = existing_sha
    encoded = urllib.parse.quote(remote_path, safe="/")
    status, body = request_json("PUT", f"/repos/{OWNER}/{REPO}/contents/{encoded}", token, payload)
    if status not in (200, 201):
        raise RuntimeError(f"上传失败，HTTP {status}：{body.get('message', '')}")
    return body["content"]["path"]


def make_cdn_url(remote_path: str) -> str:
    encoded = urllib.parse.quote(remote_path, safe="/")
    return f"https://cdn.jsdelivr.net/gh/{OWNER}/{REPO}@{BRANCH}/{encoded}"


def output_directory(files: list[Path]) -> Path:
    try:
        return files[0].parent
    except IndexError:
        return Path.cwd()


def write_links(files_and_urls: list[tuple[Path, str]], folder: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    output = folder / f"windcorner-links-{stamp}.txt"
    lines = [
        f"Windcorner Picture Links\n",
        f"Repository: https://github.com/{OWNER}/{REPO}\n",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}\n\n",
    ]
    lines.extend(f"{path.name}\t{url}\n" for path, url in files_and_urls)
    output.write_text("".join(lines), encoding="utf-8")
    return output


def main(argv: list[str]) -> int:
    inputs = argv[1:]
    if not inputs:
        print("请把图片、音乐或视频文件拖到这个脚本上运行。")
        print("也可以在命令行中把文件路径作为参数传入。")
        input("按 Enter 键退出……")
        return 0

    files = iter_media_files(inputs)
    if not files:
        print("没有找到支持的媒体文件。")
        input("按 Enter 键退出……")
        return 1

    token = get_token()
    validate_token(token)
    batch_stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    uploaded: list[tuple[Path, str]] = []

    for index, file_path in enumerate(files, start=1):
        remote_path = remote_path_for(file_path, batch_stamp)
        print(f"[{index}/{len(files)}] 上传 {file_path.name} …")
        saved_path = upload_file(file_path, remote_path, token)
        uploaded.append((file_path, make_cdn_url(saved_path)))
        print(f"       {uploaded[-1][1]}")

    output = write_links(uploaded, output_directory(files))
    print(f"\n完成。链接清单已写入：{output}")
    input("按 Enter 键退出……")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv))
    except KeyboardInterrupt:
        print("\n已取消。")
        raise SystemExit(130)
    except Exception as error:
        print(f"\n错误：{error}")
        input("按 Enter 键退出……")
        raise SystemExit(1)
