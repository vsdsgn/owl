"""OWL connection inventory without token storage or fictitious account OAuth.

Local clients are discovered from installed binaries and known local stores.
Cloud consumer chats require explicit, user-supplied official data exports.
Nothing here reads cached OAuth/API credentials or calls a vendor network API.
"""
import argparse
import json
import os
import shutil
import subprocess
import stat
import tempfile
from pathlib import Path

from .auto_cli import detect
from .cloud_exports import SOURCE_FORMATS, _input_file, _load_source
from .portable import canonical, _decode

SCHEMA = "owl-connections-1"
LOCAL = ("claude", "codex", "gemini", "opencode", "hermes")
CLOUD = ("chatgpt-web", "claude-web", "gemini-web")
CLOUD_TO_EXPORT = {"chatgpt-web": "chatgpt", "claude-web": "claude",
                   "gemini-web": "gemini"}
GUIDES = {
    "chatgpt-web": "ChatGPT Settings > Data controls > Export data; download ZIP.",
    "claude-web": "Claude Settings > Privacy > Export data; download ZIP.",
    "gemini-web": "Google Takeout > Gemini Apps activity > JSON export.",
    "claude": "Install Claude Code and sign in with its own CLI.",
    "codex": "Install Codex CLI, then run 'codex login' to sign in.",
    "gemini": "Install Gemini CLI, run 'gemini', then choose Sign in with Google.",
    "opencode": "Install OpenCode and authenticate using its native interface.",
    "hermes": "Install Hermes and configure authorization in the native client.",
}
MAX_REGISTRY = 16 * 1024


def config_dir(base=None, *, create=False):
    root = Path(base) if base is not None else Path(
        os.environ.get("OWL_CONFIG_HOME", str(Path.home() / ".config" / "owl"))
    )
    root = root.expanduser().absolute()
    if root.exists():
        if root.is_symlink() or not stat.S_ISDIR(root.lstat().st_mode):
            raise ValueError("OWL config home must be a normal directory")
        if create:
            root.chmod(0o700)
    elif create:
        root.mkdir(parents=True, mode=0o700)
        root.chmod(0o700)
    return root


def read_registry(base=None):
    root = config_dir(base)
    file = root / "connections.json"
    if not file.exists() and not file.is_symlink():
        return {"schema": SCHEMA, "exports": {}}
    if file.is_symlink():
        raise ValueError("OWL connections registry must not be a symlink")
    st = file.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_REGISTRY:
        raise ValueError("OWL connections registry invalid or oversized")
    value = _decode(file.read_bytes())
    if (not isinstance(value, dict) or set(value) != {"schema", "exports"}
            or value["schema"] != SCHEMA or not isinstance(value["exports"], dict)
            or set(value["exports"]) - set(CLOUD)):
        raise ValueError("invalid OWL connection registry format")
    for name, entry in value["exports"].items():
        if (not isinstance(entry, dict) or set(entry) != {"path"}
                or not isinstance(entry["path"], str) or not entry["path"]):
            raise ValueError("invalid OWL export connection metadata")
    return value


def _save(value, base=None):
    root = config_dir(base, create=True)
    file = root / "connections.json"
    if file.is_symlink():
        raise ValueError("refuse replacing symlinked connections registry")
    binary = canonical(value)
    if len(binary) > MAX_REGISTRY:
        raise ValueError("connections registry exceeds size limit")
    fd, temp = tempfile.mkstemp(prefix=".owl-connections-", dir=root)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as out:
            out.write(binary)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, file)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def add_export(provider, source, base=None):
    if provider not in CLOUD:
        raise ValueError("local CLI agents are auto-discovered; cloud export provider required")
    path = _input_file(source).resolve()
    # Parsing here rejects unrelated ZIPs. Neither message text nor
    # original export bytes are copied to OWL's config directory.
    payload, _ = _load_source(CLOUD_TO_EXPORT[provider], path)
    config = read_registry(base)
    config["exports"][provider] = {"path": str(path)}
    _save(config, base)
    return {"status": "OFFICIAL_EXPORT_REGISTERED", "provider": provider,
            "json_members": len(payload), "oauth_connected": False,
            "credentials_saved": False, "network_calls": 0}


def disconnect(provider, base=None):
    if provider not in CLOUD:
        raise ValueError("OWL can only forget registered cloud export locations")
    config = read_registry(base)
    existed = provider in config["exports"]
    config["exports"].pop(provider, None)
    _save(config, base)
    return {"status": "EXPORT_REFERENCE_REMOVED", "provider": provider,
            "was_registered": existed, "source_file_deleted": False,
            "native_logout_performed": False}


def status(base=None):
    config = read_registry(base)
    found = detect()["runtimes"]
    entries = []
    for name in LOCAL:
        meta = found[name]
        available = bool(meta["cli_installed"])
        entries.append({
            "name": name, "kind": "local_cli",
            "status": "installed_auth_unverified" if available else
                      ("local_data_only" if meta["local_store_detected"] else "not_installed"),
            "ready_for_native_cloud_import": False,
            "cli_installed": available,
            "local_store_detected": meta["local_store_detected"],
            "credentials_read": False, "next_step": GUIDES[name],
        })
    for name in CLOUD:
        source = config["exports"].get(name)
        usable = False
        if source:
            try:
                _input_file(source["path"])
                usable = True
            except (OSError, ValueError):
                usable = False
        entries.append({
            "name": name, "kind": "official_export",
            "status": "export_registered" if usable else
                      ("export_missing" if source else "needs_manual_export"),
            "ready_for_native_cloud_import": False,
            "oauth_connected": False,
            "registered_export": bool(source),
            "next_step": GUIDES[name],
        })
    return {"schema": SCHEMA, "status": "OWL_CONNECTION_INVENTORY",
            "entries": entries, "paperclip_required": False,
            "account_oauth_connected": False, "secrets_saved": False,
            "network_calls": 0}


def available_sources(base=None):
    config = read_registry(base)
    sources = []
    for name in CLOUD:
        ref = config["exports"].get(name)
        if ref:
            try:
                _input_file(ref["path"])
            except (OSError, ValueError):
                continue
            sources.append((CLOUD_TO_EXPORT[name], ref["path"]))
    return sources


def print_status(out, base=None):
    inventory = status(base)
    print("OWL connections (local; no credentials stored)", file=out)
    for row in inventory["entries"]:
        print(f"  {row['name']:<14} {row['status']}", file=out)
    print("Web chat exports are files, not OAuth or native account access.", file=out)
    return inventory


NATIVE_AUTH = {
    "claude": {"login": ("auth", "login"), "status": ("auth", "status")},
    "codex": {"login": ("login",), "status": ("login", "status")},
}


def check_native_auth(provider, *, env=None):
    """Use supported native status commands, never inspect credential stores."""
    if provider not in NATIVE_AUTH:
        raise ValueError("native authentication status supported only for Claude Code/Codex")
    binary = shutil.which(provider)
    if not binary:
        return {"provider": provider, "status": "native_cli_not_installed",
                "account_token_read_by_owl": False}
    try:
        # The native tool reads its own credentials; OWL discards all output.
        proc = subprocess.run([binary, *NATIVE_AUTH[provider]["status"]],
                              stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,
                              timeout=8, check=False, env=env)
        result = "native_cli_authenticated" if proc.returncode == 0 else "native_cli_not_authenticated"
    except (OSError, subprocess.TimeoutExpired):
        result = "native_auth_status_unavailable"
    return {"provider": provider, "status": result,
            "account_token_read_by_owl": False,
            "oauth_access_to_web_chats": False}


def native_login(provider, *, approve_native_login=False):
    """Delegate browser/device authorization to installed vendor CLI only."""
    if not approve_native_login:
        raise ValueError("explicit authorization to run native CLI login required")
    if provider not in NATIVE_AUTH:
        raise ValueError("native sign-in currently supported for claude and codex only")
    binary = shutil.which(provider)
    if not binary:
        raise ValueError("native CLI not installed: " + provider)
    result = subprocess.run([binary, *NATIVE_AUTH[provider]["login"]],
                            check=False)
    return {"provider": provider,
            "status": "NATIVE_LOGIN_COMMAND_COMPLETED" if result.returncode == 0
                      else "NATIVE_LOGIN_COMMAND_FAILED",
            "exit_code": result.returncode,
            "credential_stored_by_owl": False,
            "web_chat_api_access_granted": False}


def main(argv=None):
    cli = argparse.ArgumentParser(prog="owl connect")
    cmds = cli.add_subparsers(dest="command")
    attach = cmds.add_parser("add", help="Register an official cloud export")
    attach.add_argument("provider", choices=CLOUD)
    attach.add_argument("--export", required=True)
    remove = cmds.add_parser("remove", help="Forget a registered export path")
    remove.add_argument("provider", choices=CLOUD)
    cmds.add_parser("status")
    native = cmds.add_parser("login", help="Launch native Claude/Codex login (user approval)")
    native.add_argument("provider", choices=sorted(NATIVE_AUTH))
    native.add_argument("--confirm-native-login", action="store_true")
    check = cmds.add_parser("check", help="Check native CLI authentication without showing secrets")
    check.add_argument("provider", choices=sorted(NATIVE_AUTH))
    args = cli.parse_args(argv)
    if args.command == "add":
        result = add_export(args.provider, args.export)
    elif args.command == "remove":
        result = disconnect(args.provider)
    elif args.command == "status":
        result = status()
    elif args.command == "login":
        result = native_login(args.provider,
                              approve_native_login=args.confirm_native_login)
    elif args.command == "check":
        result = check_native_auth(args.provider)
    else:
        cli.print_help()
        return 0
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    main()
