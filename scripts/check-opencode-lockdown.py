#!/usr/bin/env python3
"""Refuse an opencode review launch whose target has no read-only opencode.json.

opencode has no read-only mode: the lock-down config at the project root is
one part of the boundary, and without it `opencode run` starts as the build agent
with edit and bash open. leg-cmd.sh puts this check at the head of the
emitted command, so it runs against the tree the leg will really use.

    check-opencode-lockdown.py <target-dir> [evidence-dir] [--home <dir>]

This is an ALLOW-list of the one shape the review skill documents, not a list of
known ways to reopen a door: opencode keeps the LAST matching rule, merges later
config sources after the project file, and has aliases and array forms of the
same permissions, so a deny-list is never finished. Exit 0 only when ALL hold:
  - <target> is the root of a git checkout with a commit (opencode binds a
    project's config only there; with zero commits the log says projectID=global
    and every rule is silently ignored; in a subdirectory the file is not read);
  - <target>/opencode.json is a regular file whose top-level keys are only
    "$schema" and "permission"; permission starts with "*": "deny";
  - read is denied or uses the ordered env-protecting rules below; grep, glob,
    and list may be allowed or denied; all other tools must be denied;
  - edit is "deny";
  - external_directory is "deny", or an object whose FIRST rule is "*": "deny"
    and whose other rules are "deny" or an "allow" of a literal absolute path
    (2+ segments, none empty, "." or "..", no wildcard but a trailing "/*");
  - without evidence, external_directory has no allow rule; with evidence it
    allows exactly that directory and read is enabled;
  - no symlink outside .git resolves outside the target;
  - bash is "deny" or {"*": "deny"};
  - no opencode.jsonc, no .opencode entry in the target, and no OPENCODE_CONFIG*
    or OPENCODE_DISABLE* variable in the environment (sources merged after, or
    switches that drop, this file).
With --home (leg-cmd passes it for every review leg since 0.6.144): <dir> is the
HOME the leg will run under, `opencode run --standalone` with XDG_CONFIG_HOME
inside it, so no user config layer (MCP servers, plugins, skills) is loaded. It
must be a real directory (not a symlink) holding no file and no symlink at any
depth; empty directories opencode leaves behind are fine.
Known limit: without --home, user, parent, agent and managed config are not
checked; merged rules may override this file, including earlier specific keys
kept after '*'. Even with it, the launcher -- not this check -- is what runs the
leg standalone under that home; leg-log-check.sh checks the log afterwards.
Exit 1 with the reason otherwise.
"""
import json
import ntpath
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # also when run with -I or loaded by path
from _common import program  # noqa: E402

TEMPLATE = "skills/opencode-adversarial-review/SKILL.md (the opencode.json block under \"The read-only boundary\")"

READ_RULES = [("*", "allow"), ("*.env", "deny"), ("*.env.*", "deny"), ("*.env.example", "allow")]
_SEGMENT = re.compile(r"[A-Za-z0-9_.@+~ -]+\Z")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key %r" % key)
        result[key] = value
    return result


def _literal_path(key, windows=os.name == "nt"):
    """An absolute path of 2+ literal segments, optionally ending in /*: no empty, "." or ".." segment
    (they normalize to a broader path: "/././*" is "/*"), no other wildcard. On Windows a drive letter may stand
    before the first slash: Git Bash hands Python D:/run/evidence for /d/run/evidence."""
    parts = key.split("/")
    if parts[0] != "" and not (windows and re.match(r"[A-Za-z]:\Z", parts[0])):
        return False
    parts = parts[1:]
    if parts and parts[-1] == "*":
        parts = parts[:-1]
    return len(parts) >= 2 and all(p not in (".", "..") and _SEGMENT.match(p) for p in parts)


def _evidence_rule(evidence, windows=os.name == "nt"):
    """The one external_directory key that names the evidence directory, with forward slashes on Windows as
    freeze-target.sh writes it (os.path.abspath answers D:\\run\\evidence there)."""
    if windows:
        return ntpath.normpath(ntpath.abspath(evidence)).replace("\\", "/") + "/*"
    return os.path.normpath(os.path.abspath(evidence)) + "/*"


def _rules(rule, allowed):
    """Why `rule` is not a deny-by-default rule list, or None. `allowed(key)` says which allow keys pass."""
    if rule == "deny":
        return None
    if not isinstance(rule, dict) or next(iter(rule.items()), None) != ("*", "deny"):
        return "must be \"deny\" or an object whose first rule is \"*\": \"deny\""
    for key, value in list(rule.items())[1:]:
        if value == "deny":
            continue
        if value != "allow" or not allowed(key):
            return "rule %r: %r is not an allowed rule" % (key, value)
    return None


def problem(target, evidence=None):
    target_real = os.path.realpath(target)
    def walk_error(exc):
        raise exc

    try:
        return _problem(target, evidence, target_real, walk_error)
    except OSError as exc:
        return "%s: cannot inspect target symlinks: %s" % (target, exc)


def _problem(target, evidence, target_real, walk_error):
    for root, dirs, files in os.walk(target, followlinks=False, onerror=walk_error):
        if os.path.realpath(root) == target_real and ".git" in dirs:
            dirs.remove(".git")
        for name in dirs + files:
            if os.path.realpath(root) == target_real and name == ".git":
                continue
            entry = os.path.join(root, name)
            if os.path.islink(entry) and os.path.commonpath((target_real, os.path.realpath(entry))) != target_real:
                return "%s: symlink leaves the target" % entry
    path = os.path.join(target, "opencode.json")
    if os.path.islink(path) or not os.path.isfile(path):
        return "%s is missing or not a regular file" % path
    try:
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
            if "{env:" in raw or "{file:" in raw:
                raise ValueError("opencode substitution is forbidden")
            cfg = json.loads(raw, object_pairs_hook=_unique_object,
                             parse_constant=lambda value: (_ for _ in ()).throw(ValueError("invalid JSON constant %s" % value)))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return "cannot read %s: %s" % (path, exc)
    # git writes a path in the file system's encoding: UTF-8 on Windows, where the locale (cp950, cp1252) would misread it
    top, commit = (subprocess.run([program("git"), "-C", target, "rev-parse", *args], capture_output=True,
                                  encoding=sys.getfilesystemencoding(), errors="surrogateescape")
                   for args in (("--show-toplevel",), ("--verify", "-q", "HEAD^{commit}")))
    if top.returncode != 0 or commit.returncode != 0 \
            or os.path.realpath(top.stdout.strip()) != os.path.realpath(target):
        return ("%s is not the root of a git checkout with a commit; opencode reads opencode.json only there "
                "(projectID=global otherwise)" % target)
    if not isinstance(cfg, dict):
        return "%s: the config must be a JSON object" % path
    extra = sorted(set(cfg) - {"$schema", "permission"})
    if extra:
        return "%s: unexpected top-level key(s) %s; only \"$schema\" and \"permission\" are allowed" % (path, extra)
    if "$schema" in cfg and cfg["$schema"] != "https://opencode.ai/config.json":
        return "%s: invalid $schema" % path
    perm = cfg.get("permission")
    if not isinstance(perm, dict):
        return "%s has no permission block" % path
    if next(iter(perm.items()), None) != ("*", "deny"):
        return '%s: permission must begin with "*": "deny"; otherwise unlisted tools remain allowed' % path
    read = perm.get("read", "deny")
    if read != "deny" and (not isinstance(read, dict) or list(read.items()) != READ_RULES):
        return "%s: permission.read must be deny or the ordered env-protecting object" % path
    for key, value in perm.items():
        if key in {"*", "read", "edit", "external_directory", "bash"}:
            continue
        if key in {"grep", "glob", "list"} and value in ("allow", "deny"):
            continue
        if value != "deny":
            return "%s: permission.%s must be deny" % (path, key)
    if perm.get("edit") != "deny":
        return "%s: permission.edit must be \"deny\"" % path
    why = _rules(perm.get("external_directory"), _literal_path)
    if why:
        return "%s: permission.external_directory %s (allow rules: literal absolute paths)" % (path, why)
    external = perm.get("external_directory")
    if isinstance(external, dict) and len(external) > 2:
        return "%s: external_directory permits more than one evidence directory" % path
    if evidence is None and isinstance(external, dict) and any(v == "allow" for v in external.values()):
        return "%s: external_directory allow requires an evidence argument" % path
    if evidence is not None:
        if read == "deny":
            return "%s: permission.read must allow the evidence files" % path
        expected = _evidence_rule(evidence)
        if not _literal_path(expected) or external != {"*": "deny", expected: "allow"} or list(external)[0] != "*":
            return "%s: external_directory must allow only evidence directory %s" % (path, expected)
    why = None if perm.get("bash") in ("deny", {"*": "deny"}) else "must be deny or {\"*\": \"deny\"}"
    if why:
        return "%s: permission.bash %s" % (path, why)
    for extra in ("opencode.jsonc", ".opencode"):
        if os.path.lexists(os.path.join(target, extra)):
            return "%s is merged after opencode.json and could reopen a door; remove it from the review target" % os.path.join(target, extra)
    for var in sorted(os.environ):
        if os.environ[var] and (var.startswith(("OPENCODE_CONFIG", "OPENCODE_DISABLE")) or var == "OPENCODE_PERMISSION"):
            return "%s is set and changes which config opencode reads; unset it for the review leg" % var
    return None


def _plain(name, windows):
    """One spelling of a logged path. Windows: C:\\Users\\u, C:/Users/u and Git Bash's /c/Users/u are the same, in any
    case. `..` is resolved by text on both, so a path cannot leave a directory and still start with its name."""
    if not windows:
        return os.path.normpath(name)
    drive = re.match(r"([A-Za-z]):[\\/]|/([A-Za-z])/", name)
    if drive:
        name = (drive.group(1) or drive.group(2)) + ":/" + name[3:]
    return ntpath.normpath(re.sub(r"[\\/]+", "/", name)).replace("\\", "/").lower()


def _is_windows(path):
    return bool(re.match(r"[A-Za-z]:[\\/]", path))


def is_opencode_config(path):
    """Does a path opencode logged lie at or below some `.config/opencode`? Read as a Windows path on every system:
    either slash, any case, with or without a drive -- one match too many only fails a leg."""
    return "/.config/opencode/" in _plain(path, True) + "/"


def inside(path, directory):
    """Is `path`, as opencode logged it, `directory` or below it?"""
    windows = _is_windows(path) or _is_windows(directory)
    return (_plain(path, windows) + "/").startswith(_plain(directory, windows) + "/")


def home_problem(home):
    """The isolated HOME of an opencode review leg: a real directory with nothing in it but empty directories."""
    if os.path.islink(home) or not os.path.isdir(home):
        return "%s: the isolated HOME must be a real directory" % home
    errors = []
    for root, dirs, files in os.walk(home, followlinks=False, onerror=errors.append):
        for name in files + [d for d in dirs if os.path.islink(os.path.join(root, d))]:
            return ("%s: the isolated HOME must be empty, it holds %s -- a config, plugin or skill there is loaded "
                    "as the user's" % (home, os.path.relpath(os.path.join(root, name), home)))
    if errors:                 # fail closed, like the target walk: a part that cannot be read is not known empty
        return "%s: cannot inspect the isolated HOME: %s" % (home, errors[0])
    return None


def main(argv):
    args = list(argv[1:])
    home = None
    if "--home" in args:
        i = args.index("--home")
        if i + 1 >= len(args):
            print("usage: check-opencode-lockdown.py <target-dir> [evidence-dir] [--home <dir>]", file=sys.stderr)
            return 2
        home = args[i + 1]
        del args[i:i + 2]
    if len(args) not in (1, 2):
        print("usage: check-opencode-lockdown.py <target-dir> [evidence-dir] [--home <dir>]", file=sys.stderr)
        return 2
    why = problem(args[0], args[1] if len(args) == 2 else None)
    if not why and home is not None:
        why = home_problem(home)
        if why:
            print("check-opencode-lockdown: %s\n  the lock-down config is fine; use a new $RUN_DIR for this leg (or empty "
                  "that directory, once you know what wrote there)" % why, file=sys.stderr)
            return 1
    if why:
        print("check-opencode-lockdown: %s\n  without it the leg runs as the build agent with tools potentially open; "
              "write the lock-down config first: %s" % (why, TEMPLATE), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
