"""Human and automation interfaces to the same lifecycle operations."""
import argparse
import json
import subprocess
from pathlib import Path

from .lifecycle import ERRORS, Lifecycle
from .releases import NAMES
from .stores import TABLES


def parser():
    root = argparse.ArgumentParser(prog="partner", description="Partner Core v5 · on-demand lifecycle")
    root.add_argument("--skills", type=Path, help="Skills directory (default ~/.agents/skills)")
    root.add_argument("--project", type=Path, help="Project owning an episodes database")
    root.add_argument("--json", action="store_true", help="Machine-readable results")
    cmds = root.add_subparsers(dest="action", required=True)
    cmds.add_parser("status", help="Inventory installed partners and available stores")
    cmds.add_parser("doctor", help="Check releases and SQLite integrity")
    cmds.add_parser("wizard", help="Interactive guided operation")

    def change(name, help_text):
        cmd = cmds.add_parser(name, help=help_text)
        cmd.add_argument("--apply", action="store_true", help="Execute instead of previewing")
        return cmd

    for name in ("install", "upgrade", "uninstall", "rollback"):
        cmd = change(name, f"{name.capitalize()} a managed skill, preserving user data")
        cmd.add_argument("subject", choices=NAMES)
        if name in ("install", "upgrade"):
            cmd.add_argument("--source", type=Path, help="Trusted repo root (default current directory)")
    for name in ("backup", "export", "restore", "import", "migrate"):
        inbound = name in ("restore", "import")
        text = "Rehearse TMP schema upgrade on a copy" if name == "migrate" else f"{name.capitalize()} a SQLite snapshot"
        cmd = change(name, text)
        cmd.add_argument("subject", choices=["projects"] if name == "migrate" else list(TABLES))
        cmd.add_argument("--bundle", type=Path, required=inbound or name == "export",
                         help="Snapshot directory (must be new for output)")
        if inbound:
            cmd.add_argument("--destination", type=Path, help="New DB file (default original store location)")
    change("schedule", "Set doctor interval, zero disables").add_argument("--hours", type=int, required=True)
    change("tick", "Run doctor if due, then exit")
    return root


def wizard(service):
    """Preview the selected operation before asking the user to apply it."""
    print("Partner Core v5 · No background service. Private stores stay on this device.")
    print("status / doctor / install / upgrade / uninstall / rollback")
    print("backup / export / restore / import / migrate (copy only) / schedule")
    action = input("Operation [doctor] ").strip() or "doctor"
    options = {}
    if action in ("install", "upgrade", "uninstall", "rollback"):
        options["subject"] = input("Partner (tip/tmp) ").strip()
        if action in ("install", "upgrade"):
            options["source"] = Path(input("Trusted repository root [current directory] ").strip() or ".")
    elif action in ("backup", "export", "restore", "import", "migrate"):
        print("Snapshots contain unencrypted private data. Choose a trusted private location.")
        options["subject"] = "projects" if action == "migrate" else input(
            "Store (" + "/".join(service.paths) + ") ").strip()
        options["bundle"] = Path(input("Snapshot directory ").strip()).expanduser()
        if action in ("restore", "import"):
            target = input("New database path [original location if empty] ").strip()
            if target:
                options["destination"] = Path(target).expanduser()
    elif action == "schedule":
        options["hours"] = int(input("Doctor interval in hours (0 disables) "))
    plan = service.run(action, **options)
    if plan.get("mode") == "preview":
        print(json.dumps(plan, indent=2))
        if input("Apply this operation? [y/N] ").strip().lower() == "y":
            return service.run(action, **options, apply=True)
    return plan


def main(argv=None):
    args = vars(parser().parse_args(argv))
    machine = args.pop("json")
    if machine and args["action"] == "wizard":
        parser().error("The wizard requires interactive input")
    try:
        service = Lifecycle(skills=args.pop("skills"), project=args.pop("project"))
        result = wizard(service) if args["action"] == "wizard" else service.run(**args)
    except (*ERRORS, subprocess.SubprocessError, EOFError) as exc:
        result = {"ok": False, "error": str(exc)}
    print(json.dumps(result, indent=None if machine else 2))
    return 0 if result.get("ok", True) else 1
