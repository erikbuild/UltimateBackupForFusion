#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

SECTIONS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
EXACT = re.compile(r"^v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    package_path = root / "package.json"
    try:
        package = json.loads(package_path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        print(f"FAIL: cannot parse {package_path}: {error}")
        return 1

    failures: list[str] = []
    package_manager = package.get("packageManager", "")
    npm_match = re.fullmatch(r"npm@(\d+)\.(\d+)\.(\d+)", package_manager)
    if not npm_match or tuple(map(int, npm_match.groups())) < (11, 10, 0):
        failures.append("packageManager must pin npm >=11.10.0 for min-release-age enforcement")
    expected: dict[str, str] = {}
    local_dependencies: dict[str, str] = {}
    for section in SECTIONS:
        values = package.get(section, {})
        if not isinstance(values, dict):
            failures.append(f"{section} must be an object")
            continue
        for name, version in values.items():
            if not isinstance(version, str):
                failures.append(f"{section}.{name}: version must be a string")
            elif version.startswith(("workspace:", "file:")):
                local_dependencies[name] = version
            elif not EXACT.fullmatch(version):
                failures.append(f"{section}.{name}: {version}")
            else:
                expected[name] = version

    npm_lock = root / "package-lock.json"
    pnpm_lock = root / "pnpm-lock.yaml"
    if npm_lock.is_file() and pnpm_lock.is_file():
        failures.append("both package-lock.json and pnpm-lock.yaml exist; keep one package manager")
    elif npm_lock.is_file():
        try:
            lock = json.loads(npm_lock.read_text())
        except (OSError, json.JSONDecodeError) as error:
            failures.append(f"cannot parse package-lock.json: {error}")
        else:
            packages = lock.get("packages")
            if not isinstance(packages, dict):
                failures.append("package-lock.json packages must be an object")
            else:
                root_metadata = packages.get("")
                if not isinstance(root_metadata, dict):
                    failures.append("package-lock.json is missing root package metadata")
                    root_metadata = {}
                locked_direct: dict[str, str] = {}
                for section in SECTIONS:
                    values = root_metadata.get(section, {})
                    if isinstance(values, dict):
                        locked_direct.update({str(name): str(value) for name, value in values.items()})
                for name, version in expected.items():
                    if locked_direct.get(name) != version:
                        failures.append(
                            f"package-lock.json is stale for {name}: expected {version}, "
                            f"found {locked_direct.get(name, 'missing')}"
                        )
                    artifact = packages.get(f"node_modules/{name}")
                    if not isinstance(artifact, dict):
                        failures.append(f"package-lock.json is missing artifact metadata for {name}")
                    else:
                        if artifact.get("version") != version:
                            failures.append(
                                f"package-lock.json artifact for {name} has version "
                                f"{artifact.get('version', 'missing')}, expected {version}"
                            )
                        if not artifact.get("resolved") or not artifact.get("integrity"):
                            failures.append(f"package-lock.json artifact for {name} lacks resolved or integrity")
                for name, version in local_dependencies.items():
                    if locked_direct.get(name) != version:
                        failures.append(f"package-lock.json is stale for local dependency {name}")
                    artifact = packages.get(f"node_modules/{name}")
                    if not isinstance(artifact, dict) or not artifact.get("resolved"):
                        failures.append(f"package-lock.json is missing local artifact metadata for {name}")
                    elif not artifact.get("link"):
                        failures.append(f"package-lock.json local artifact for {name} is not a link")
                    else:
                        target = str(artifact["resolved"]).removeprefix("./")
                        if version.startswith("file:"):
                            expected_target = version[5:].removeprefix("./")
                            if target != expected_target:
                                failures.append(f"package-lock.json local artifact for {name} targets {target}, expected {expected_target}")
                        if not isinstance(packages.get(target), dict):
                            failures.append(f"package-lock.json lacks metadata for local target {target}")
                for name, metadata in packages.items():
                    if not name or not isinstance(metadata, dict) or "resolved" not in metadata:
                        continue
                    if not metadata.get("link") and not metadata.get("integrity"):
                        failures.append(f"package-lock.json {name}: missing integrity")
    elif pnpm_lock.is_file():
        try:
            locked_direct, resolved_direct, integrity = parse_pnpm_lock(pnpm_lock.read_text())
        except OSError as error:
            failures.append(f"cannot read pnpm-lock.yaml: {error}")
        else:
            for name, version in expected.items():
                if locked_direct.get(name) != version:
                    failures.append(
                        f"pnpm-lock.yaml is stale for {name}: expected {version}, "
                        f"found {locked_direct.get(name, 'missing')}"
                    )
                resolved = resolved_direct.get(name, "").split("(", 1)[0]
                if resolved != version:
                    failures.append(
                        f"pnpm-lock.yaml resolved version for {name} is {resolved or 'missing'}, expected {version}"
                    )
                if not integrity.get((name, version), False):
                    failures.append(f"pnpm-lock.yaml artifact for {name}@{version} lacks integrity")
            for name, version in local_dependencies.items():
                if locked_direct.get(name) != version or name not in resolved_direct:
                    failures.append(f"pnpm-lock.yaml is missing local dependency metadata for {name}")
            for (name, version), sri in sorted(integrity.items()):
                if not sri:
                    failures.append(f"pnpm-lock.yaml registry artifact {name}@{version} lacks valid integrity")
    else:
        failures.append("package-lock.json or pnpm-lock.yaml is required")

    revision_mode = len(sys.argv) > 2 and sys.argv[2] == "--template"
    npmrc = root / ("npmrc.template" if revision_mode else ".npmrc")
    if not npmrc.is_file():
        failures.append(f"{npmrc} is required" + ("" if revision_mode else "; copy the adjacent npmrc.template"))
    else:
        settings: dict[str, str] = {}
        for raw_line in npmrc.read_text().splitlines():
            line = raw_line.strip()
            if not line or line.startswith(("#", ";")) or "=" not in line:
                continue
            key, value = line.split("=", 1)
            settings[key.strip()] = value.strip()
        for key, expected in (("ignore-scripts", "true"), ("save-exact", "true")):
            if settings.get(key) != expected:
                failures.append(f".npmrc must set {key}={expected}")
        if not settings.get("min-release-age", "").isdigit():
            failures.append(".npmrc must set min-release-age to a number of days")

    if failures:
        print("check-npm-pins: FAIL")
        for failure in failures:
            print(f"  {failure}")
        return 1
    print("check-npm-pins: PASS")
    return 0


def parse_pnpm_lock(text: str) -> tuple[dict[str, str], dict[str, str], dict[tuple[str, str], bool]]:
    # pnpm v9/v10 lockfiles keep direct dependency specifiers under the root
    # importer. Parse only that small stable shape; package snapshots are not
    # the manifest synchronization boundary.
    specifiers: dict[str, str] = {}
    versions: dict[str, str] = {}
    in_root = False
    section_indent = -1
    dependency = ""
    dependency_indent = -1
    for line in text.splitlines():
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" "))
        if stripped in ("'.':", '".":', ".:"):
            in_root = True
            section_indent = -1
            dependency = ""
            continue
        if in_root and indent <= 2 and stripped.endswith(":") and stripped not in ("importers:",):
            in_root = False
        if not in_root:
            continue
        if stripped.rstrip(":") in SECTIONS:
            section_indent = indent
            dependency = ""
            continue
        if section_indent >= 0 and indent <= section_indent and stripped:
            section_indent = -1
            dependency = ""
            continue
        if section_indent >= 0 and stripped.endswith(":") and indent > section_indent:
            dependency = stripped[:-1].strip("'\"")
            dependency_indent = indent
            continue
        if dependency and indent > dependency_indent and stripped.startswith("specifier:"):
            specifiers[dependency] = stripped.split(":", 1)[1].strip().strip("'\"")
        if dependency and indent > dependency_indent and stripped.startswith("version:"):
            versions[dependency] = stripped.split(":", 1)[1].strip().strip("'\"")

    integrity: dict[tuple[str, str], bool] = {}
    in_packages = False
    package_name = ""
    package_version = ""
    package_indent = -1
    for line in text.splitlines():
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" "))
        if stripped == "packages:":
            in_packages = True
            continue
        if in_packages and indent == 0 and stripped.endswith(":"):
            in_packages = False
        if not in_packages:
            continue
        if indent == 2 and stripped.endswith(":"):
            key = stripped[:-1].strip("'\"").lstrip("/")
            match = re.match(r"(.+)@(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)$", key)
            if match:
                package_name, package_version = match.groups()
                package_indent = indent
                integrity[(package_name, package_version)] = False
            else:
                package_name = ""
            continue
        if package_name and indent > package_indent and "integrity:" in stripped:
            value = stripped.split("integrity:", 1)[1].strip().strip("{} ,")
            integrity[(package_name, package_version)] = bool(
                re.fullmatch(r"sha(?:256|384|512)-[A-Za-z0-9+/=_-]+", value)
            )
    return specifiers, versions, integrity


if __name__ == "__main__":
    raise SystemExit(main())
