import argparse
import os
import re
from pathlib import Path
from secrets import token_urlsafe
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent.parent
SECRETS = {"POSTGRES_PASSWORD", "DJANGO_SECRET_KEY", "OYNA_DEMO_PASSWORD"}
FLAGS = {"OYNA_DEV_MODE", "OYNA_DEV_SEED", "OYNA_MOCK_PAYMENTS"}
REQUIRED = SECRETS | FLAGS | {"POSTGRES_DB", "POSTGRES_USER", "OYNA_PORT"}


def validate(text, *, template):
    values = {}
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep or not re.fullmatch(r"[A-Z_][A-Z0-9_]*", key) or key in values:
            raise ValueError("Invalid or duplicate environment assignment.")
        values[key] = value
    if not REQUIRED <= values.keys():
        raise ValueError("Missing required local environment variables.")
    if template:
        if set(values) != REQUIRED or any(values[key] for key in SECRETS):
            raise ValueError("The template must contain only local defaults and empty secret placeholders.")
        if any(values[key] not in {"0", "1"} for key in FLAGS):
            raise ValueError("Local flags must use 0 or 1.")
        if any(not re.fullmatch(r"[a-zA-Z0-9_]+", values[key]) for key in ("POSTGRES_DB", "POSTGRES_USER")):
            raise ValueError("Invalid database identifier.")
        port = values["OYNA_PORT"]
        if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
            raise ValueError("Invalid local port.")
    elif any(not values[key].strip("\"' ") for key in SECRETS if key != "OYNA_DEMO_PASSWORD"):
        raise ValueError("Existing .env is missing a database password or Django key.")


def initialize(directory):
    target = directory / ".env"
    if target.exists() or target.is_symlink():
        validate(target.read_text(), template=False)
        return "Using existing .env."
    template = (directory / ".env.example").read_text()
    validate(template, template=True)
    lines = []
    for line in template.splitlines():
        key = line.partition("=")[0]
        lines.append(f"{key}={token_urlsafe(48)}" if key in SECRETS else line)
    with NamedTemporaryFile(mode="w", dir=directory, prefix=".env-init-") as temporary:
        temporary.write("\n".join(lines) + "\n")
        temporary.flush()
        os.fsync(temporary.fileno())
        try:
            os.link(temporary.name, target)
        except FileExistsError:
            validate(target.read_text(), template=False)
            return "Using existing .env."
    return "Created .env with local credentials."


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        print(initialize(args.directory))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Environment initialization failed: {error}\n")
