#!/usr/bin/env python3
import json
import sys

try:
    config = json.load(sys.stdin)
except (json.JSONDecodeError, OSError) as error:
    print(f"FAIL: cannot parse normalized Compose JSON: {error}")
    raise SystemExit(1)

services = config.get("services")
if not isinstance(services, dict) or not services:
    print("FAIL: normalized Compose configuration has no services")
    raise SystemExit(1)

issues: list[str] = []
for name, service in sorted(services.items()):
    if not isinstance(service, dict):
        issues.append(f"{name}: service definition is not an object")
        continue
    privileged = service.get("privileged", False)
    if not isinstance(privileged, bool) or privileged:
        issues.append(f"{name}: privileged mode is forbidden")
    network_mode = service.get("network_mode")
    if network_mode is not None and (not isinstance(network_mode, str) or "${" in network_mode):
        issues.append(f"{name}: network_mode must be a literal value")
    elif network_mode == "host":
        issues.append(f"{name}: host network mode is forbidden")
    security = service.get("security_opt") or []
    if "no-new-privileges:true" not in security:
        issues.append(f"{name}: missing security_opt no-new-privileges:true")
    cap_drop = service.get("cap_drop") or []
    if "ALL" not in cap_drop:
        issues.append(f"{name}: missing cap_drop ALL")
    healthcheck = service.get("healthcheck") or {}
    test = healthcheck.get("test") or []
    if not healthcheck or healthcheck.get("disable") is True or not test or test[0] not in {"CMD", "CMD-SHELL"}:
        issues.append(f"{name}: missing healthcheck")
    logging = service.get("logging") or {}
    options = logging.get("options") or {}
    if not options.get("max-size") or not options.get("max-file"):
        issues.append(f"{name}: logging must bound max-size and max-file")
    limits = (((service.get("deploy") or {}).get("resources") or {}).get("limits") or {})
    if not limits.get("cpus") or not limits.get("memory"):
        issues.append(f"{name}: resource limits must set cpus and memory")

if issues:
    print("docker baseline: FAIL")
    for issue in issues:
        print(f"  {issue}")
    raise SystemExit(1)
print(f"docker baseline clean ({len(services)} services)")
