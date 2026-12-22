#!/usr/bin/env python3
"""Build a review leg's prompt from that adapter's adversarial framing.

Usage: review-prompt.py --adapter <name> --base <rev> --target <frozen worktree>
                        [--evidence <new dir>] [--lens-file <path>]
                        [--rebutted <file>] < lens > prompt

The lead's brief is the LENS; this wraps it in
skills/<adapter>-adversarial-review/references/adversarial-framing.md. One pass
over the template, so a `{{HEAD}}` written inside the lens stays literal; an
unknown placeholder, an empty lens or an unresolvable HEAD is an error, never
an empty or half-filled prompt handed to a paid run.

A framing that carries `{{EVIDENCE}}` is for a leg that cannot run commands
(agy in plan mode): --evidence names a directory, outside the frozen target,
that this script creates and fills with what the leg would otherwise have read
through git -- DIFF.patch, base/<path> for every changed path that exists at
the base, BLOBS.txt (mode and blob id on both sides) and COMMITS.txt -- then
makes read-only. An existing pack is reused only when it matches freshly
generated evidence exactly; other contents are left untouched and refused. A
submodule (gitlink) has no file content to copy: BLOBS.txt carries its commit
id on each side, and base/ has no entry for it.

--rebutted names a file of points settled in earlier rounds (findings the lead
rebutted or recorded as known limits). When the file exists and is not blank,
it is appended to the lens under a fixed instruction not to re-raise those
points without something new; a missing file is no rebuttal. leg-cmd.sh passes
"$RUN_DIR/rebutted.md", so writing that file beside prompt.md is all a fix round
needs (a peer pasted the same block into every brief by hand, 2026-10-30).

BASE is resolved to a commit once, and that hash is what the prompt and every
piece of evidence use: a branch name that moves mid-run would otherwise make the
diff, the commit list and base/ describe different ranges.
"""
import argparse
import os
import re
import select
import stat
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))      # run with -I, which leaves this directory out
from _common import run_git  # noqa: E402

SKILLS = Path(__file__).resolve().parent.parent / "skills"


REBUTTED_HEADER = (
    "## Settled in earlier rounds\n\n"
    "The points below were raised before and answered: rebutted with the reason, "
    "or recorded as known limits. Do not raise them again unless you show a concrete "
    "sequence, input or code path the answer does not cover, and say what is new.\n\n")


def with_rebutted(lens, rebutted):
    """The lens, followed by the settled points when there are any."""
    if not rebutted or not rebutted.strip():
        return lens
    return lens + "\n\n" + REBUTTED_HEADER + rebutted.strip()


def framing_path(adapter):
    if not re.fullmatch(r"[a-z][a-z0-9-]*", adapter or ""):
        raise ValueError("not an adapter name: %r" % adapter)
    return SKILLS / ("%s-adversarial-review" % adapter) / "references" / "adversarial-framing.md"


def build(frame, base, head, lens, evidence=None):
    frame = re.sub(r"\A<!--.*?-->\r?\n", "", frame, count=1, flags=re.S)
    values = {"BASE": base, "HEAD": head, "LENS": lens}
    wants = set(re.findall(r"\{\{([A-Za-z0-9_]+)\}\}", frame))
    if "EVIDENCE" in wants and evidence is None:
        raise ValueError("this framing needs {{EVIDENCE}}: pass --evidence <new dir outside the target>")
    if evidence is not None:
        if "EVIDENCE" not in wants:
            raise ValueError("--evidence was given but this framing has no {{EVIDENCE}}; "
                             "it would be materialized and never read")
        values["EVIDENCE"] = evidence
    unknown = wants - set(values)
    if unknown:
        raise ValueError("unknown placeholder(s) in the framing: %s" % sorted(unknown))
    return re.sub(r"\{\{(%s)\}\}" % "|".join(values), lambda m: values[m.group(1)], frame)


def _git(target, *args, binary=False):
    r = run_git(target, *args)
    if r.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr.decode(errors="replace").strip()))
    return r.stdout if binary else r.stdout.decode("utf-8", "surrogateescape")


def _tree_entry(target, rev, path):
    """(mode, type, blob) of path at rev, or None when it does not exist there."""
    out = _git(target, "ls-tree", "-z", rev, "--", path)
    for rec in out.split("\0"):
        if not rec:
            continue
        meta, name = rec.split("\t", 1)
        if name == path:
            mode, typ, obj = meta.split()
            return mode, typ, obj
    return None


def check_dest(target, dest):
    """Refuse an evidence directory before anything is written to it."""
    dest = Path(dest)
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ValueError("--evidence %s already exists and is not an empty directory; "
                         "use a fresh run directory per leg" % dest)
    tgt = os.path.realpath(target)
    real = os.path.realpath(dest)
    if real == tgt or real.startswith(tgt.rstrip(os.sep) + os.sep):
        raise ValueError("--evidence %s is inside the frozen target; it would dirty the "
                         "tree the review is certified against" % dest)


def materialize(target, base, head, dest, made=None):
    """Write the evidence a no-command leg reads instead of running git.

    Every file written and directory created is appended to `made`, so a
    failed run removes exactly what it wrote and nothing another process put
    beside it.
    """
    made = [] if made is None else made
    dest = Path(dest)
    # On retry, compare against a freshly generated pack. Never alter existing
    # contents, even when they have unexpected files or links.
    if dest.is_dir() and not dest.is_symlink() and any(dest.iterdir()):
        if os.path.commonpath((os.path.realpath(target), os.path.realpath(dest))) == os.path.realpath(target):
            raise ValueError("--evidence is inside the frozen target")
        with tempfile.TemporaryDirectory(prefix="evidence-check-", dir=dest.parent) as temp:
            fresh = Path(temp) / "pack"
            materialize(target, base, head, fresh)
            def snapshot(root):
                result = {}
                for parent, dirs, files in os.walk(root, followlinks=False):
                    for name in dirs + files:
                        entry = Path(parent) / name
                        if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
                            raise ValueError("--evidence contains a symlink or special file")
                        result[str(entry.relative_to(root))] = None if entry.is_dir() else entry.read_bytes()
                return result
            try:
                if snapshot(dest) != snapshot(fresh):
                    raise ValueError("--evidence differs from the current evidence; use a fresh run directory")
            finally:
                for parent, dirs, files in os.walk(fresh):
                    os.chmod(parent, 0o700)
            # Refuse, never repair: a chmod here would reach whatever a hard link or a
            # swapped entry points at.
            for entry in [dest] + [Path(r) / n for r, ds, fs in os.walk(dest) for n in ds + fs]:
                info = os.lstat(entry)
                regular = stat.S_ISREG(info.st_mode)
                if regular and info.st_nlink > 1:
                    raise ValueError("--evidence holds a hard-linked file; use a fresh run directory")
                # Windows cannot mark a directory read-only
                if info.st_mode & 0o222 and (regular or os.name != "nt"):
                    raise ValueError("--evidence is writable; use a fresh run directory")
            return
    check_dest(target, dest)

    def mkdirs(d):
        missing = []
        while not d.exists():
            missing.append(d)
            d = d.parent
        for m in reversed(missing):
            m.mkdir()
            made.append(m)

    def write(path, data):
        # Exclusive and no-follow: a name another process planted after the
        # directory check -- a symlink into the frozen tree, say -- is refused,
        # never written through, and never recorded as ours to clean up.
        # Native Windows has no O_NOFOLLOW; O_EXCL alone refuses a name that exists there, a
        # planted link included.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
        made.append(path)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data if isinstance(data, bytes) else data.encode("utf-8", "surrogateescape"))

    mkdirs(dest)
    write(dest / "DIFF.patch",
          _git(target, "diff", "--no-textconv", "--no-ext-diff", "--no-color", base, head, binary=True))
    write(dest / "COMMITS.txt", _git(target, "log", "--format=%H %s", "%s..%s" % (base, head)))
    names = [n for n in _git(target, "diff", "--name-only", "--no-renames", "-z", base, head).split("\0") if n]
    lines = []
    for path in names:
        parts = Path(path).parts
        if Path(path).is_absolute() or ".." in parts:
            raise ValueError("refusing an unsafe path from git: %r" % path)
        old = _tree_entry(target, base, path)
        new = _tree_entry(target, head, path)
        shown = path.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")
        lines.append("%s\t%s %s\t%s %s" % (shown, *(old[0::2] if old else ("-", "-")),
                                            *(new[0::2] if new else ("-", "-"))))
        if old and old[1] == "blob":
            out = dest / "base" / path
            mkdirs(out.parent)
            write(out, _git(target, "cat-file", "blob", old[2], binary=True))
    write(dest / "BLOBS.txt",
          ("path\tbase mode+blob\thead mode+blob ('-' = absent; mode 160000 = a submodule's "
           "commit, not in base/; \\t \\n \\\\ escaped in paths)\n"
           + "".join(l + "\n" for l in lines)).encode("utf-8", "surrogateescape"))
    # Read-only for the leg's whole run, not just equal at the endpoints.
    for root, _dirs, files in os.walk(dest, topdown=False):
        for f in files:
            os.chmod(os.path.join(root, f), stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        os.chmod(root, stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP
                 | stat.S_IROTH | stat.S_IXOTH)


def main(argv=None, prog="review-prompt"):
    ap = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--target", required=True, help="the frozen worktree; HEAD is read from it")
    ap.add_argument("--evidence", help="new directory to materialize evidence into (no-command legs)")
    ap.add_argument("--lens-file", help="read the lens from this file instead of stdin")
    ap.add_argument("--rebutted", help="file of points settled in earlier rounds; ignored when absent")
    args = ap.parse_args(argv)
    # The lens arrives, and the framed prompt leaves, as UTF-8 whatever the locale: on a Windows
    # with a legacy code page (cp950) a pipe would otherwise decode the lead's UTF-8 brief wrongly
    # and fail to encode a character the code page lacks. An injected stream without reconfigure
    # (a unit caller's StringIO) is text already.
    # utf-8-sig on the way in: a brief saved with a BOM (Notepad, PowerShell's utf8) reads without it,
    # so a BOM-only brief is still refused as empty
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8-sig")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.lens_file:
        try:
            lens = Path(args.lens_file).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            sys.exit("%s: cannot read --lens-file %s: %s" % (prog, args.lens_file, exc))
    else:
        if sys.stdin.isatty():
            sys.exit("%s: stdin is a TTY; pipe the lens on stdin or pass --lens-file" % prog)
        raw_wait = os.environ.get("DEV_LEAD_LENS_WAIT", "10")
        try:
            wait = float(raw_wait)
            if wait < 0:
                raise ValueError
        except ValueError:
            sys.exit("%s: DEV_LEAD_LENS_WAIT must be a non-negative number of seconds" % prog)
        try:
            try:
                readable, _writeable, _errors = select.select([sys.stdin], [], [], wait)
            except (OSError, ValueError):
                # Unit callers sometimes inject an in-memory stdin, which has no
                # file descriptor to poll but is already readable by definition.
                lens = sys.stdin.read()
            else:
                if not readable:
                    sys.exit("%s: no lens arrived on stdin within %ss" % (prog, raw_wait))
                lens = sys.stdin.read()
        except UnicodeDecodeError as exc:
            sys.exit("%s: the lens on stdin is not UTF-8 (%s); save the brief as UTF-8" % (prog, exc))
    if not lens.strip():
        if args.lens_file:
            sys.exit("%s: empty lens from --lens-file %s -- refusing to build a prompt with no brief"
                     % (prog, args.lens_file))
        sys.exit("%s: empty lens on stdin -- refusing to build a prompt with no brief" % prog)
    rebutted = ""
    if args.rebutted:
        # Only a file that is not there counts as "no rebuttal"; a permission or
        # decoding error is reported, never read as an empty list.
        try:
            rebutted = Path(args.rebutted).read_text(encoding="utf-8")
        except FileNotFoundError:
            rebutted = ""
        except (OSError, UnicodeDecodeError) as exc:
            sys.exit("%s: cannot read --rebutted %s: %s" % (prog, args.rebutted, exc))
    head = run_git(args.target, "rev-parse", "--verify", "HEAD", text=True)
    if head.returncode:
        sys.exit("%s: cannot read HEAD of %s: %s" % (prog, args.target, head.stderr.strip()))
    head = head.stdout.strip()
    base = run_git(args.target, "rev-parse", "--verify", "--quiet", args.base + "^{commit}", text=True)
    if base.returncode:
        sys.exit("%s: --base %s is not a commit in %s" % (prog, args.base, args.target))
    base = base.stdout.strip()
    evidence = os.path.abspath(args.evidence) if args.evidence else None
    made = []
    try:
        text = build(framing_path(args.adapter).read_text(encoding="utf-8"),
                     base, head, with_rebutted(lens.strip(), rebutted), evidence)
        if evidence is not None:
            materialize(args.target, base, head, evidence, made)
    except (OSError, UnicodeDecodeError, ValueError, RuntimeError) as exc:
        # A half-written evidence directory would make the retry refuse, and
        # reads like evidence to anyone who opens it. Remove exactly what this
        # run wrote, newest first; rmdir leaves a directory someone else filled.
        # The read-only pass may have run part-way: give the directories this
        # run created their owner-write bit back first, or nothing inside them
        # can be removed and the retry is refused as non-empty.
        for path in made:
            if path.is_dir() and not path.is_symlink():
                try:
                    os.chmod(path, stat.S_IRWXU)
                except OSError:
                    pass
        for path in reversed(made):
            try:
                if path.is_dir() and not path.is_symlink():
                    path.rmdir()
                else:
                    path.unlink()
            except OSError:
                pass
        sys.exit("%s: %s" % (prog, exc))
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
