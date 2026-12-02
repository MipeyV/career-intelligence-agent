"""Install the approved portable Node runtime locally, verifying the reviewed SHA-256."""

import hashlib
import json
import platform
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    metadata = json.loads((root / "docs/dependencies/ux1/toolchain.json").read_text("utf-8"))
    if platform.system() not in {"Windows", "Linux"} or platform.machine().lower() not in {
        "amd64",
        "x86_64",
    }:
        raise SystemExit("Use the pinned Node version from toolchain.json on this platform")
    suffix = "win-x64.zip" if platform.system() == "Windows" else "linux-x64.tar.xz"
    archive = next(item for item in metadata["node_files"] if item["file"].endswith(suffix))
    tools = root / ".tools.local"
    destination = tools / archive["file"].removesuffix(".zip").removesuffix(".tar.xz")
    if destination.exists():
        raise SystemExit("Portable runtime already exists; no files were replaced")
    tools.mkdir(exist_ok=True)
    with tempfile.TemporaryFile(dir=tools) as temporary:
        digest = hashlib.sha256()
        size = 0
        with urllib.request.urlopen(archive["url"], timeout=60) as response:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > 100 * 1024 * 1024:
                    raise SystemExit("Archive exceeds the reviewed download bound")
                digest.update(chunk)
                temporary.write(chunk)
        if digest.hexdigest() != archive["sha256"]:
            raise SystemExit("Archive checksum rejected; nothing extracted")
        temporary.seek(0)
        if suffix.endswith(".zip"):
            zipped = zipfile.ZipFile(temporary)
            if sum(item.file_size for item in zipped.infolist()) > 400 * 1024 * 1024:
                raise SystemExit("Archive expansion exceeds the bound")
            for item in zipped.infolist():
                path = (tools / item.filename).resolve()
                if not path.is_relative_to(destination.resolve()):
                    raise SystemExit("Archive path rejected; nothing extracted")
            zipped.extractall(tools)
            zipped.close()
        else:
            with tarfile.open(fileobj=temporary, mode="r:xz") as tar:
                members = tar.getmembers()
                if sum(member.size for member in members) > 400 * 1024 * 1024:
                    raise SystemExit("Archive expansion exceeds the bound")
                for member in members:
                    if not (tools / member.name).resolve().is_relative_to(destination.resolve()):
                        raise SystemExit("Archive path rejected; nothing extracted")
                tar.extractall(tools, filter="data")
    print(f"Verified portable runtime: {destination}")


if __name__ == "__main__":
    main()
