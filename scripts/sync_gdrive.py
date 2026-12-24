#!/usr/bin/env python3
"""
Google Drive single-source-of-truth sync for travisdurham.com.

Mirrors photos and optional project metadata (`project.txt` or a Google Doc
named `project`) from a shared Google Drive folder ("Anyone with the link can
view") into `content/photos/` before `scripts/build.py` runs.

Environment variables:
  GDRIVE_FOLDER_ID  - Drive folder ID (defaults to Travis's portfolio folder)
  GDRIVE_API_KEY    - Google Cloud API key with Google Drive API enabled

Safety behavior:
  - Downloads into a temporary staging directory first.
  - Replaces `content/photos/` ONLY if at least one image was synced, so an
    empty folder or transient network error never blanks out the live site.
"""

import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content" / "photos"
STAGING_DIR = ROOT / "content" / "_photos_staging"
DRIVE_API = "https://www.googleapis.com/drive/v3/files"

DEFAULT_FOLDER_ID = "1h_PLsAaABf-eD3_dK8Dm3MY1Y9VHM1V9"
FOLDER_MIME = "application/vnd.google-apps.folder"
GDOC_MIME = "application/vnd.google-apps.document"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


def safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip()


def api_get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "tda-site-sync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {exc.code}: {body[:500]}") from exc


def download_file(url: str, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "tda-site-sync/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        dest.write_bytes(resp.read())


def list_children(folder_id: str, api_key: str) -> list[dict]:
    items = []
    page_token = None
    while True:
        params = {
            "q": f"'{folder_id}' in parents and trashed = false",
            "fields": "nextPageToken,files(id,name,mimeType,modifiedTime)",
            "pageSize": "100",
            "supportsAllDrives": "true",
            "includeItemsFromAllDrives": "true",
            "key": api_key,
        }
        if page_token:
            params["pageToken"] = page_token
        url = f"{DRIVE_API}?{urllib.parse.urlencode(params)}"
        data = api_get_json(url)
        items.extend(data.get("files", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return items


def sync_folder(folder_id: str, target_dir: Path, api_key: str, depth: int = 0) -> int:
    if depth > 2:
        return 0
    image_count = 0
    children = list_children(folder_id, api_key)
    for item in children:
        fid = item["id"]
        name = safe_name(item["name"])
        mime = item.get("mimeType", "")

        if mime == FOLDER_MIME:
            sub_dir = target_dir / name
            sub_dir.mkdir(parents=True, exist_ok=True)
            image_count += sync_folder(fid, sub_dir, api_key, depth + 1)
        elif mime == GDOC_MIME and name.lower().startswith("project"):
            export_url = (
                f"{DRIVE_API}/{fid}/export?mimeType=text/plain&key={urllib.parse.quote(api_key)}"
            )
            download_file(export_url, target_dir / "project.txt")
            print(f"Synced Google Doc metadata -> {target_dir.relative_to(STAGING_DIR)}/project.txt")
        elif name.lower() == "project.txt":
            dl_url = f"{DRIVE_API}/{fid}?alt=media&key={urllib.parse.quote(api_key)}"
            download_file(dl_url, target_dir / "project.txt")
            print(f"Synced metadata -> {target_dir.relative_to(STAGING_DIR)}/project.txt")
        elif Path(name).suffix.lower() in IMAGE_EXTS or mime.startswith("image/"):
            dest = target_dir / name
            if not dest.suffix:
                dest = dest.with_suffix(".jpg")
            dl_url = f"{DRIVE_API}/{fid}?alt=media&key={urllib.parse.quote(api_key)}"
            download_file(dl_url, dest)
            image_count += 1
            print(f"Synced image -> {dest.relative_to(STAGING_DIR)}")
    return image_count


def main():
    folder_id = os.environ.get("GDRIVE_FOLDER_ID", "").strip() or DEFAULT_FOLDER_ID
    api_key = os.environ.get("GDRIVE_API_KEY", "").strip()
    if not api_key:
        print("GDRIVE_API_KEY is not set; skipping Google Drive sync and using repo content/photos/.")
        return

    if STAGING_DIR.exists():
        shutil.rmtree(STAGING_DIR)
    STAGING_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Syncing Google Drive folder {folder_id} (single source of truth)...")
    try:
        count = sync_folder(folder_id, STAGING_DIR, api_key)
    except Exception as exc:
        shutil.rmtree(STAGING_DIR, ignore_errors=True)
        print(f"WARNING: Google Drive sync failed ({exc}); keeping existing repo content/photos/.", file=sys.stderr)
        return

    if count == 0:
        shutil.rmtree(STAGING_DIR, ignore_errors=True)
        print("Google Drive folder currently has 0 images; keeping existing repo content/photos/ until populated.")
        return

    # Single source of truth: atomically replace content/photos/ with the Drive mirror
    if CONTENT_DIR.exists():
        shutil.rmtree(CONTENT_DIR)
    STAGING_DIR.rename(CONTENT_DIR)
    print(f"Google Drive sync complete: mirrored {count} images into content/photos/.")


if __name__ == "__main__":
    main()
