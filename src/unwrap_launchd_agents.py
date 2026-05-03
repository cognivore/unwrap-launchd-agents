"""Strip the /bin/sh wrapper from home-manager-generated launchd plists.

Home-manager wraps every launchd agent's program with

    /bin/sh -c '/bin/wait4path /nix/store && exec <real binary> ...'

so the agent doesn't fail before the Nix store is mounted on cold boot.
The side effect is that macOS Login Items / Background Items shows every
managed agent as "sh / Item from unidentified developer", and after a few
agents your Login Items panel becomes unreadable.

This script:

  - Walks every plist in ~/Library/LaunchAgents.
  - For each plist whose ProgramArguments matches the wrap pattern,
    extracts the real argv from `&& exec ...` and writes it back without
    the /bin/sh wrapper.
  - Bootout + bootstrap **only when the extracted argv differs from the
    last time we saw this plist**. Hash is stored in a sidecar
    `<plist>.unwrap-state.json`. Naive "always reload" had a habit of
    racing slow-to-start daemons into staying unloaded across activations.
  - As a safety net, walks every plist again at the end and re-bootstraps
    anything that wants to be loaded (RunAtLoad or KeepAlive) but isn't
    listed by `launchctl list`. This handles the case where home-manager's
    own setupLaunchAgents bootout/bootstrap raced and left an agent in the
    "I should be loaded but I'm not" state.

Caveat: dropping the /bin/sh wrapper also drops the wait4path safety. On
cold boot before /nix is mounted, launchd will retry under KeepAlive --
same outcome, a few extra restart cycles in the log.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import plistlib
import re
import shlex
import subprocess
import time

LAA = os.path.expanduser("~/Library/LaunchAgents")
UID = str(os.getuid())
LAUNCHCTL = "/bin/launchctl"


def sidecar_path(plist_path: str) -> str:
    return plist_path + ".unwrap-state.json"


def read_sidecar(plist_path: str):
    try:
        with open(sidecar_path(plist_path), "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def write_sidecar(plist_path: str, payload: dict) -> None:
    with open(sidecar_path(plist_path), "w") as f:
        json.dump(payload, f, indent=2)


def argv_hash(argv: list) -> str:
    encoded = json.dumps(argv, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def main() -> None:
    rewritten_no_reload = []
    rewritten_with_reload = []

    for path in sorted(glob.glob(f"{LAA}/*.plist")):
        name = os.path.basename(path)
        try:
            with open(path, "rb") as f:
                plist = plistlib.load(f)
        except Exception:
            continue
        args = plist.get("ProgramArguments", [])
        if not (len(args) >= 3 and args[0] == "/bin/sh" and args[1] == "-c"):
            # Already unwrapped (or never wrapped).
            continue
        m = re.search(r"&&\s+exec\s+(.+)$", args[2], re.DOTALL)
        if not m:
            continue
        try:
            new_args = shlex.split(m.group(1))
        except ValueError:
            continue
        if not new_args:
            continue

        new_hash = argv_hash(new_args)
        sidecar = read_sidecar(path)
        is_change = sidecar is None or sidecar.get("argv_hash") != new_hash

        plist["ProgramArguments"] = new_args
        os.chmod(path, 0o644)
        with open(path, "wb") as f:
            plistlib.dump(plist, f)
        os.chmod(path, 0o444)

        label = plist.get("Label", name.removesuffix(".plist"))
        if is_change:
            rewritten_with_reload.append((name, label))
        else:
            rewritten_no_reload.append((name, label))

        write_sidecar(path, {"argv_hash": new_hash, "argv": new_args})

    for _, label in rewritten_with_reload:
        subprocess.run(
            [LAUNCHCTL, "bootout", f"gui/{UID}/{label}"],
            stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        )
        # bootout-then-immediate-bootstrap occasionally races on Darwin and
        # the second call silently fails. Pause to let the agent's exit
        # propagate before re-bootstrapping.
        time.sleep(0.2)
        plist_path = os.path.join(LAA, f"{label}.plist")
        subprocess.run(
            [LAUNCHCTL, "bootstrap", f"gui/{UID}", plist_path],
            stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        )

    loaded_labels = set()
    proc = subprocess.run(
        [LAUNCHCTL, "list"],
        capture_output=True, text=True, check=False,
    )
    for line in proc.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 3:
            loaded_labels.add(parts[2])

    safety_loaded = []
    for path in sorted(glob.glob(f"{LAA}/*.plist")):
        label = os.path.basename(path).removesuffix(".plist")
        if label in loaded_labels:
            continue
        try:
            with open(path, "rb") as f:
                p = plistlib.load(f)
        except Exception:
            continue
        wants_loaded = bool(p.get("KeepAlive")) or bool(p.get("RunAtLoad"))
        if not wants_loaded:
            continue
        rc = subprocess.run(
            [LAUNCHCTL, "bootstrap", f"gui/{UID}", path],
            stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        ).returncode
        if rc == 0:
            safety_loaded.append(label)

    if rewritten_with_reload:
        print(f"[unwrap-launchd] reloaded {len(rewritten_with_reload)}: " +
              ", ".join(label for _, label in rewritten_with_reload))
    if safety_loaded:
        print(f"[unwrap-launchd] safety-bootstrapped {len(safety_loaded)}: " +
              ", ".join(safety_loaded))
    if rewritten_no_reload:
        labels = ", ".join(label for _, label in rewritten_no_reload)
        print(
            f"[unwrap-launchd] rewrote (no reload) "
            f"{len(rewritten_no_reload)}: {labels}"
        )
    if not rewritten_with_reload and not rewritten_no_reload:
        print("[unwrap-launchd] nothing to do")


if __name__ == "__main__":
    main()
