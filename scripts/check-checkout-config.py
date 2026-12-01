#!/usr/bin/env python3
"""Refuse checkout-owned configuration that can run code before a leg starts."""
import json
import os
from pathlib import Path
import stat
import sys

LIMIT = 1024 * 1024


def populated(root):
    if root.is_symlink():
        return root
    if not root.is_dir():
        return root if os.path.lexists(root) else None
    def on_error(_error):
        raise OSError("cannot inspect " + str(root))
    try:
        for parent, dirs, files in os.walk(root, onerror=on_error):
            for name in files + dirs:
                path = Path(parent) / name
                if path.is_symlink() or not path.is_dir():
                    return path
    except OSError:
        return root
    return None


def invalid_constant(value):
    raise ValueError("invalid JSON constant: " + value)


def read_json(path, substitutions=False):
    # Reject symlinks and special files before opening; bound the actual read too.
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("not a regular file")
    with path.open("rb") as source:
        raw = source.read(LIMIT + 1)
    if len(raw) > LIMIT or (substitutions and (b"{env:" in raw or b"{file:" in raw)):
        raise ValueError("oversized or contains substitutions")
    return json.loads(raw.decode("utf-8"), parse_constant=invalid_constant)


def unsafe(adapter, directory):
    if adapter == "cursor":
        path = directory / ".cursor" / "hooks.json"
        if os.path.lexists(path):
            return path
        for name in ("settings.json", "settings.local.json"):
            path = directory / ".claude" / name
            if os.path.lexists(path):
                try:
                    data = read_json(path)
                    if not isinstance(data, dict) or "hooks" in data:
                        return path
                except (OSError, ValueError, UnicodeError):
                    return path
        return None
    if adapter == "codex":
        return populated(directory / ".codex")
    # .claude and .agents hold skills opencode offers to a leg alongside its own .opencode
    for root in (directory / ".opencode", directory / ".claude" / "skills", directory / ".agents" / "skills"):
        path = populated(root)
        if path:
            return path
    path = directory / "opencode.jsonc"
    if os.path.lexists(path):
        return path
    path = directory / "opencode.json"
    if os.path.lexists(path):
        try:
            data = read_json(path, substitutions=True)
            if not isinstance(data, dict) or set(data) - {"$schema", "permission"}:
                return path
        except (OSError, ValueError, UnicodeError):
            return path
    return None


def main():
    adapter, target = sys.argv[1:]
    if adapter not in ("cursor", "codex", "opencode"):
        sys.exit("checkout config guard: unknown adapter %r; nothing was checked" % adapter)
    directory = Path(target).resolve()
    home = Path.home().resolve()
    while True:
        path = unsafe(adapter, directory) if directory != home else None
        if path:
            sys.exit("checkout config guard: %s; review from a checkout without it, or, only if the lead trusts this checkout, render again with --allow-checkout-config" % path)
        if directory == directory.parent:
            break
        directory = directory.parent


if __name__ == "__main__":
    main()
