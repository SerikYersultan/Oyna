import argparse
import os
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROOT_FILES = {
    ".env.example", ".gitignore", "README.md", "compose.yaml", "compose.qa.yaml", "compose.production.yaml",
}
SOURCE_DIRS = {"backend", "deployment", "docs", "frontend", "scripts", ".github"}
SKIP = {
    ".git", ".venv", "node_modules", "__pycache__", ".ruff_cache", ".pytest_cache", "dist",
    "test-results", "playwright-report", ".cache", ".pnpm-store", "media", "logs",
}
BLOCKED_SUFFIXES = {".dump", ".sqlite", ".sqlite3", ".db", ".pem", ".key", ".pfx", ".p12", ".pyc", ".log", ".zip"}
ALLOWED_SUFFIXES = {
    ".conf", ".cjs", ".css", ".csv", ".docx", ".html", ".in", ".jpg", ".js", ".json", ".md", ".mjs", ".pdf", ".png", ".py",
    ".sh", ".sql", ".svg", ".toml", ".ts", ".tsx", ".txt", ".webp", ".yaml", ".yml", ".lock",
}
ALLOWED_NAMES = {".dockerignore", ".gitignore", "Dockerfile", "production.env.example"}


def permitted(path):
    name = path.name
    if path.is_symlink() or name in SKIP or name.startswith((".env", "postgres_data")):
        return False
    return (
        path.is_dir()
        or (path.is_file() and (name in ALLOWED_NAMES or path.suffix in ALLOWED_SUFFIXES)
            and not any(suffix in BLOCKED_SUFFIXES for suffix in path.suffixes)
            and not name.lower().startswith(("secrets.", "credentials.", "backup.")))
    )


def collect(path):
    if permitted(path):
        if path.is_dir():
            for child in sorted(path.iterdir()):
                yield from collect(child)
        else:
            yield path


def package(output):
    if ROOT in output.parents:
        raise ValueError("Choose an archive path outside the source tree.")
    template = ROOT / ".env.example"
    if not template.is_file() or template.is_symlink():
        raise ValueError("The .env.example template is required.")
    files = sorted(
        [ROOT / name for name in ROOT_FILES if (ROOT / name).is_file() and not (ROOT / name).is_symlink()]
        + [path for name in SOURCE_DIRS for path in collect(ROOT / name)],
    )
    descriptor = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream, tarfile.open(fileobj=stream, mode="w:gz") as archive:
            for source in files:
                relative = source.relative_to(ROOT)
                archive.add(source, "Oyna/" + relative.as_posix(), recursive=False)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    return len(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        path = args.archive.resolve()
        print(f"Packaged {package(path)} files into {path}")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Packaging failed: {error}\n")
