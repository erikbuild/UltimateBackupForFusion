#!/usr/bin/env python3
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
SKIP_DIRS = {".git", ".venv", "node_modules", "dist", "build", ".claude", "scripts", "tests"}
SOURCE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".svelte", ".go"}
MANIFESTS = {"pyproject.toml", "package.json", "go.mod", "Cargo.toml"}
TEMPLATE_NAMES = (".env.example", ".env.sample")
PATTERNS = (
    re.compile(r"os\.(?:getenv|environ\.get)\(\s*['\"]([A-Z][A-Z0-9_]*)['\"]"),
    re.compile(r"os\.environ\[\s*['\"]([A-Z][A-Z0-9_]*)['\"]\s*\]"),
    re.compile(r"(?:process\.env|import\.meta\.env)\??\.([A-Z][A-Z0-9_]*)"),
    re.compile(r"(?:process\.env|import\.meta\.env)(?:\?\.)?\[\s*['\"]([A-Z][A-Z0-9_]*)['\"]\s*\]"),
    re.compile(r"os\.(?:Getenv|LookupEnv)\(\s*\"([A-Z][A-Z0-9_]*)\""),
)
COMPOSE_PATTERN = re.compile(r"\$\{([A-Z][A-Z0-9_]*)(?::?[-+?][^}]*)?\}")
SVELTE_STATIC_IMPORT = re.compile(
    r"import\s*\{([^}]+)\}\s*from\s*['\"]\$env/static/(?:private|public)['\"]"
)
SVELTE_DYNAMIC_IMPORT = re.compile(
    r"import\s*\{\s*env\s*\}\s*from\s*['\"]\$env/dynamic/(?:private|public)['\"]"
)
BUILT_INS = {"BASE_URL", "DEV", "MODE", "PROD", "SSR"}
SECRET_PATTERNS_FILE = Path(__file__).with_name("secret-patterns.txt")
PROJECT_FILES_SCRIPT = Path(__file__).with_name("project_files.py")


def secret_pattern():
    # the patterns are shared with pre-commit, pre-push and the history scan. a list that cannot
    # be read fails the check: env templates would otherwise go unscanned
    try:
        lines = SECRET_PATTERNS_FILE.read_text().splitlines()
    except (OSError, UnicodeDecodeError) as error:
        print(f"FAIL: cannot read the secret-pattern list {SECRET_PATTERNS_FILE}: {error}")
        raise SystemExit(1)
    patterns = [line for line in lines if line.strip() and not line.lstrip().startswith("#")]
    if not patterns:
        print(f"FAIL: the secret-pattern list {SECRET_PATTERNS_FILE} lists no pattern")
        raise SystemExit(1)
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns))


SECRET_PATTERN = secret_pattern()


def app_root(path: Path) -> Path:
    current = path.parent
    while current != ROOT:
        if any(current / manifest in MANIFEST_FILES for manifest in MANIFESTS):
            return current
        current = current.parent
    return ROOT


def project_files():
    # the project's own files, from the list the tree-auditing checkers share. gitignored
    # content is not on it, and every entry is a regular file. a list that cannot be produced
    # fails the check: the tree would otherwise go unaudited
    try:
        listing = subprocess.run([sys.executable, str(PROJECT_FILES_SCRIPT), str(ROOT)], capture_output=True)
    except OSError as error:
        print(f"FAIL: cannot list the project files with {PROJECT_FILES_SCRIPT}: {error}")
        raise SystemExit(1)
    if listing.returncode != 0:
        detail = listing.stderr.decode(errors="replace").strip()
        print(f"FAIL: cannot list the project files with {PROJECT_FILES_SCRIPT}: {detail}")
        raise SystemExit(1)
    paths = set()
    for name in listing.stdout.split(b"\n"):
        if not name:
            continue
        path = ROOT / os.fsdecode(name)
        if not any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts[:-1]):
            paths.add(path)
    return sorted(paths)


PROJECT_FILES = project_files()
MANIFEST_FILES = {path for path in PROJECT_FILES if path.name in MANIFESTS}


def source_files():
    for path in PROJECT_FILES:
        relative = path.relative_to(ROOT)
        if path.suffix in SOURCE_SUFFIXES:
            yield path, PATTERNS
        elif (
            path.name.startswith(("compose", "docker-compose"))
            or path.name.endswith((".compose.yml", ".compose.yaml"))
            or (relative.parts and relative.parts[0] == "docker" and path.suffix in {".yml", ".yaml"})
        ):
            yield path, (COMPOSE_PATTERN,)


def without_comments(path: Path, text: str) -> str:
    if path.suffix == ".py":
        return "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    if path.suffix in {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".svelte"}:
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
        return "\n".join(line.split("//", 1)[0] for line in text.splitlines())
    return text


required: dict[Path, dict[str, set[str]]] = {}
for path, patterns in source_files():
    try:
        text = without_comments(path, path.read_text())
    except (OSError, UnicodeDecodeError) as error:
        print(f"FAIL: cannot read {path}: {error}")
        raise SystemExit(1)
    root = app_root(path)
    for pattern in patterns:
        for name in pattern.findall(text):
            if name not in BUILT_INS:
                required.setdefault(root, {}).setdefault(name, set()).add(str(path.relative_to(ROOT)))
    if path.suffix in {".svelte", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}:
        for imports in SVELTE_STATIC_IMPORT.findall(text):
            for imported in imports.split(","):
                name = imported.strip().split(" as ", 1)[0].strip()
                if re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
                    required.setdefault(root, {}).setdefault(name, set()).add(str(path.relative_to(ROOT)))
        if SVELTE_DYNAMIC_IMPORT.search(text):
            for name in re.findall(r"\benv\.([A-Z][A-Z0-9_]*)", text):
                required.setdefault(root, {}).setdefault(name, set()).add(str(path.relative_to(ROOT)))

templates = [path for path in PROJECT_FILES if path.name in TEMPLATE_NAMES]
for template in templates:
    for line_number, raw_line in enumerate(template.read_text().splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        value = line.split("=", 1)[1]
        if SECRET_PATTERN.search(value):
            print(f"FAIL: real-looking secret in {template.relative_to(ROOT)}:{line_number}")
            raise SystemExit(1)

if not required and not templates:
    print("no runtime environment variables found (ok)")
    raise SystemExit(0)

failures = 0
for root, variables in sorted(required.items(), key=lambda item: str(item[0])):
    local_templates = [path for path in templates if path.parent == root]
    if not local_templates:
        print(f"FAIL: {root.relative_to(ROOT) or Path('.')} reads environment variables but has no .env.example")
        if any(os.path.isfile(root / name) for name in TEMPLATE_NAMES):
            print("  the one on disk is gitignored, so it is not the project's")
        for name, paths in sorted(variables.items()):
            print(f"  {name}: {', '.join(sorted(paths))}")
        failures += 1
        continue
    documented: set[str] = set()
    for template in local_templates:
        for raw_line in template.read_text().splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key = line.split("=", 1)[0].strip()
            if key.startswith("export "):
                key = key[7:].strip()
            documented.add(key)
    for name in sorted(set(variables) - documented):
        print(f"FAIL: {root.relative_to(ROOT) or Path('.')}/.env.example is missing {name}")
        print(f"  read by: {', '.join(sorted(variables[name]))}")
        failures += 1

if failures:
    raise SystemExit(1)
print("environment variable coverage clean")
