
import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from urllib.parse import quote
import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")

CHUNK_SIZE = 50 * 1024 * 1024
MAX_RETRIES = 5
STATE_DIR = BASE_DIR / ".upload-state"
STATE_DIR.mkdir(parents=True, exist_ok=True)

WORKER_URL = os.getenv("CLOUDFLARE_WORKER_URL", "").rstrip("/")
TOKEN = os.getenv("UPLOAD_TOKEN")


def create_session(token):
    session = requests.Session()

    retry = Retry(
        total=MAX_RETRIES,
        connect=MAX_RETRIES,
        read=MAX_RETRIES,
        backoff_factor=2,
        status_forcelist=[408, 429, 500, 502, 503, 504],
        allowed_methods=["GET", "PUT", "DELETE"],
    )

    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.headers.update({"Authorization": f"Bearer {token}"})

    return session


def state_path(filename):
    digest = hashlib.sha256(filename.encode()).hexdigest()[:16]
    return STATE_DIR / f"{digest}.json"


def save_state(path, state):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2), encoding="utf-8")
    temporary.replace(path)


def request(session, method, url, **kwargs):
    response = session.request(
        method,
        url,
        timeout=300,
        **kwargs,
    )
    response.raise_for_status()
    return response


def get_upload_url(filename):
    return f"{WORKER_URL}/{quote(filename, safe='')}"


def abort_upload(session, url, upload_id):
    request(
        session,
        "DELETE",
        url,
        params={
            "action": "mpu-abort",
            "uploadId": upload_id,
        },
    )


def check_existing(session, url):
    response = session.get(
        url,
        params={"action": "mpu-check"},
        timeout=30,
    )

    if response.status_code == 404:
        return None

    response.raise_for_status()
    return response.json()


def upload_file(file_path, session, restart=False, abort_only=False):
    file_path = Path(file_path).resolve()

    if not file_path.is_file():
        raise FileNotFoundError(file_path)

    filename = file_path.name
    file_size = file_path.stat().st_size
    modified = file_path.stat().st_mtime_ns
    total_parts = math.ceil(file_size / CHUNK_SIZE)

    if file_size == 0:
        raise ValueError("Cannot upload an empty file")

    if total_parts > 10000:
        raise ValueError("File exceeds the 10,000-part limit")

    url = get_upload_url(filename)
    state_file = state_path(filename)

    state = None

    if state_file.exists():
        state = json.loads(state_file.read_text(encoding="utf-8"))

    # Explicitly abort a locally tracked multipart upload.
    if abort_only:
        if not state:
            raise RuntimeError(
                "No saved upload state exists for this filename. "
                "This uploader can only abort sessions it has tracked."
            )

        if state.get("completed"):
            raise RuntimeError(
                "This upload is already completed. Nothing to abort."
            )

        upload_id = state.get("upload_id")

        if not upload_id:
            raise RuntimeError("Saved state has no upload ID")

        abort_upload(session, url, upload_id)
        state_file.unlink(missing_ok=True)

        print(f"Aborted multipart upload: {filename}")
        print("Local upload state removed.")
        return

    # Restart means abort the old session before creating another one.
    if restart and state:
        if not state.get("completed") and state.get("upload_id"):
            abort_upload(session, url, state["upload_id"])
            print("Previous multipart upload aborted.")

        state_file.unlink(missing_ok=True)
        state = None

    # Validate saved state before resuming.
    if state:
        same_file = (
            state.get("filename") == filename
            and state.get("size") == file_size
            and state.get("modified") == modified
            and state.get("chunk_size") == CHUNK_SIZE
        )

        if not same_file:
            raise RuntimeError(
                "File changed since the previous upload. "
                "Use --restart to discard the old upload and start again."
            )

        if state.get("completed"):
            print("This file has already been uploaded successfully.")
            return

    # Create a new multipart session if there is no resumable state.
    if state is None:
        if not restart:
            existing = check_existing(session, url)

            if existing and existing.get("size") == file_size:
                print(
                    "An object with this filename and size already exists. "
                    "Not overwriting it."
                )
                return

        response = request(
            session,
            "POST",
            url,
            params={"action": "mpu-create"},
        )

        state = {
            "filename": filename,
            "file_path": str(file_path),
            "size": file_size,
            "modified": modified,
            "chunk_size": CHUNK_SIZE,
            "upload_id": response.json()["uploadId"],
            "parts": {},
            "completed": False,
        }

        save_state(state_file, state)
        print(f"Created multipart upload: {filename}")

    upload_id = state["upload_id"]
    completed_parts = state["parts"]

    print(f"\nFile: {filename}")
    print(f"Size: {file_size / 1024**2:.2f} MiB")
    print(f"Parts: {total_parts}")
    print(f"Already uploaded: {len(completed_parts)}")

    with file_path.open("rb") as file:
        for number in range(1, total_parts + 1):
            offset = (number - 1) * CHUNK_SIZE
            expected_size = min(CHUNK_SIZE, file_size - offset)

            if str(number) in completed_parts:
                print(f"Skipping part {number}/{total_parts}")
                continue

            file.seek(offset)
            chunk = file.read(expected_size)

            if len(chunk) != expected_size:
                raise IOError(f"Could not read part {number}")

            response = request(
                session,
                "PUT",
                url,
                params={
                    "action": "mpu-uploadpart",
                    "uploadId": upload_id,
                    "partNumber": number,
                },
                data=chunk,
            )

            part = response.json()

            if "etag" not in part:
                raise RuntimeError(
                    f"Missing ETag for part {number}: {part}"
                )

            completed_parts[str(number)] = {
                "partNumber": number,
                "etag": part["etag"],
            }

            save_state(state_file, state)

            uploaded = sum(
                min(
                    CHUNK_SIZE,
                    file_size - (int(n) - 1) * CHUNK_SIZE,
                )
                for n in completed_parts
            )

            print(
                f"\rUploaded: {uploaded / file_size * 100:.1f}% "
                f"({len(completed_parts)}/{total_parts})",
                end="",
                flush=True,
            )

    parts = [
        completed_parts[str(number)]
        for number in range(1, total_parts + 1)
    ]

    print("\n\nCompleting multipart upload...")

    try:
        response = request(
            session,
            "POST",
            url,
            params={
                "action": "mpu-complete",
                "uploadId": upload_id,
            },
            json={"parts": parts},
        )
        result = response.json()

    except requests.RequestException:
        # Completion may have succeeded even if its response was lost.
        existing = check_existing(session, url)

        if not existing or existing.get("size") != file_size:
            raise RuntimeError(
                "Could not verify multipart completion. "
                "Saved upload state has been preserved."
            )

        result = existing

    state["completed"] = True
    state["result"] = result
    save_state(state_file, state)

    print("\nUpload completed successfully!")
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Resumable Cloudflare R2 multipart uploader"
    )

    parser.add_argument("file", help="File to upload")

    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--restart",
        action="store_true",
        help="Abort the tracked upload and start again",
    )
    actions.add_argument(
        "--abort",
        action="store_true",
        help="Abort the tracked multipart upload",
    )

    args = parser.parse_args()

    if not TOKEN:
        raise RuntimeError("UPLOAD_TOKEN is missing from .env")

    if not WORKER_URL:
        raise RuntimeError("CLOUDFLARE_WORKER_URL is missing from .env")

    session = create_session(TOKEN)

    try:
        upload_file(
            args.file,
            session,
            restart=args.restart,
            abort_only=args.abort,
        )
    finally:
        session.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted. Upload state has been preserved.")
        sys.exit(130)
    except Exception as error:
        print(f"\nUpload failed: {error}")
        sys.exit(1)
