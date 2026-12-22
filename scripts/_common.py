"""What the scripts next to this file share.

Not a program. Each script is still run as `python3 scripts/<name>.py`, which
puts this directory first on sys.path, so `import _common` works from any of
them; roster.py, which leg-cmd.sh loads by file path, adds the directory
itself. Added 0.6.49 to replace four copies of the git spawn, three of the
manifest read and three of the family inference.
"""
from __future__ import annotations

import errno
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PureWindowsPath

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent

VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def semver(text):
    """(major, minor, patch), or None if `text` is not exactly X.Y.Z.

    A non-string is None too, not a TypeError: a manifest can say
    `"version": 7`, and every caller treats None as "not a version"."""
    if not isinstance(text, str):
        return None
    m = VERSION_RE.match(text)
    return tuple(int(g) for g in m.groups()) if m else None


def is_abs(value):
    """os.path.isabs(), except that on Windows a drive or a UNC share is required: before Python 3.13
    isabs() is also true for \\quota, which depends on the current drive."""
    return PureWindowsPath(value).is_absolute() if os.name == "nt" else os.path.isabs(value)


def windows_which(name, plain=False):
    """The absolute path of `name` found in the PATH directories with the PATHEXT extensions (codex is a
    codex.cmd shim there and Popen searches neither), or None. The current directory is never searched
    (shutil.which does that first on Windows, and so does CreateProcess for a bare name, ahead of the system
    directories and PATH: a leg runs IN the checkout under review, where a planted pwsh.exe or cursor-agent.cmd
    would run): an empty or relative PATH entry and the current directory itself are skipped, and the caller
    always starts the returned absolute path, never the bare name. `plain` also takes a file with no extension,
    after the others of the same directory (Git Bash runs an sh script by that name), and the extensions in
    lower case. A name with a directory part is the caller's own choice and is used as given."""
    if os.path.dirname(name):
        return name
    here = os.getcwd()
    exts = [e for e in (os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD").split(";") if e]
    # a name that already carries a PATHEXT extension is looked for as it is, as shutil.which does; .exe always is one
    if os.path.splitext(name)[1].upper() in [".EXE"] + [e.upper() for e in exts]:
        candidates = [name]
    elif plain:
        candidates = [name + e for ext in exts for e in dict.fromkeys((ext, ext.lower()))] + [name]
    else:
        candidates = [name + e for e in exts]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not is_abs(entry):                    # "" and "." are not absolute
            continue
        try:
            if os.path.samefile(entry, here):    # the same directory under another spelling (a junction, 8.3, \\?\)
                continue
        except OSError:
            continue                             # an entry that cannot be opened has nothing to start
        for candidate in candidates:
            full = os.path.join(entry, candidate)
            if os.path.exists(full) and not os.path.isdir(full):     # as shutil.which: a Store alias is no plain file
                return full
    return None


def windows_exe(name):
    """What CreateProcess starts for a bare name (an .exe, not a .cmd shim), less the current directory; or None."""
    return windows_which(name if os.path.splitext(name)[1] else name + ".exe")


def program(name):
    """argv[0] for a system program a script starts by name: on Windows its absolute path, never one in the
    current directory (see windows_which); elsewhere the name, which execvp looks up in PATH only."""
    if sys.platform != "win32":
        return name
    found = windows_exe(name)
    if found is None:
        raise FileNotFoundError(errno.ENOENT, "not found on PATH (the current directory is not searched)", name)
    return found


def run_git(repo, *args, timeout=None, text=False, errors=None):
    """The one place a script spawns git: `git -C <repo> <args>`, output captured.

    Returns the CompletedProcess; what a non-zero status MEANS is the caller's
    (lint reads None, triage raises its input error, claim-audit exits 2), so
    the mapping stays where its contract is documented. OSError (no git, an
    unusable directory) and subprocess.TimeoutExpired propagate for the same
    reason.
    """
    return subprocess.run([program("git"), "-C", str(repo), *args], capture_output=True,
                          text=text, errors=errors, timeout=timeout)


def read_manifest(root):
    """(path, data, problem) for <root>/.claude-plugin/plugin.json.

    `data` is the parsed object or None; `problem` is "missing", "invalid JSON:
    ..." or None. Callers that only need to know the file is unreadable, and
    that check_manifest already said so, test `data is None`.
    """
    path = Path(root) / ".claude-plugin" / "plugin.json"
    if not path.is_file():
        return path, None, "missing"
    try:
        return path, json.loads(path.read_text(encoding="utf-8")), None
    except json.JSONDecodeError as exc:
        return path, None, "invalid JSON: %s" % exc


def declared_version(root):
    """(path, data, declared, version): the manifest's `version` as written and
    as semver, with `data` None when the manifest could not be read at all."""
    path, data, _problem = read_manifest(root)
    declared = data.get("version") if isinstance(data, dict) else None
    return path, data, declared, semver(declared)


def infer_family(serves, leg):
    """The family a leg belongs to, or None when it cannot be told.

    An explicit `family` on the leg wins. Otherwise an adapter that serves
    exactly one family is that family, and the leg may omit the key; one that
    serves several (cursor, opencode, agy) cannot be guessed at.
    """
    if isinstance(leg, dict) and leg.get("family"):
        return leg["family"]
    serves = list(serves or [])
    return serves[0] if len(serves) == 1 else None
