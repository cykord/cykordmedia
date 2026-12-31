"""Build the staging-only source ZIP without copying environment or credential files."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "check-windows.cmd",
    "requirements.txt",
    "account.py",
    "api_client.py",
    "main.py",
    "staging.py",
    "studio.qss",
    "workers.py",
)


def package(source: Path, output: Path) -> None:
    files = [source / name for name in FILES]
    if any(path.is_symlink() or not path.is_file() for path in files):
        raise ValueError("Expected regular desktop files")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.name)


if __name__ == "__main__":
    target = ROOT / "dist/Cykord-Windows-Staging.zip"
    package(ROOT / "apps/desktop", target)
    print(target.name, sha256(target.read_bytes()).hexdigest())
