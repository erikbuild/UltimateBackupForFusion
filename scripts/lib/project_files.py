#!/usr/bin/env python3
# ABOUTME: prints the files that belong to the project under a directory, one per line.
# ABOUTME: the checkers that audit a whole tree run it, so they agree on what the project is.
#
# usage: project_files.py [<root>]. paths are printed relative to <root>, sorted. run by
# scripts/lib/check_env_example.py, scripts/check-image-pins.sh and
# scripts/audit/check-docker-baseline.sh
#
# inside a git checkout, which is a .git entry at or above <root>, the project's files are the
# tracked ones plus the untracked ones git does not ignore, so gitignored content (upstream
# clones, caches, build output) is never audited as the project's own. what lies inside a
# submodule or a nested repository belongs to that repository and is not listed, unless the
# project tracks files in that same directory: git then reports the rest of it as the project's
# untracked files, and so does this list. the checkout is found from <root> alone: the caller's
# GIT_DIR and its relatives have no say. outside a checkout every file under <root> is listed,
# and git is not needed
#
# only regular files are listed, a symlink to one among them. a name with nothing behind it (a
# tracked file deleted from disk, a link that leads nowhere) is left out, and so is a tracked
# file whose directory was replaced by a symlink, whatever that link leads to
#
# exit: 0 the list was printed, 2 it could not be produced: git is missing, does not recognise
# the checkout, failed or said anything on stderr, a directory or a listed path could not be
# reached, or a listed name holds a line break. a caller that gets 2 must fail, never treat the
# tree as empty. nothing is printed on 2. git runs with its tracing switched off, so a caller's
# GIT_TRACE is not mistaken for a complaint
import errno
import os
import stat
import subprocess
import sys

# what stat reports for a name with nothing behind it
ABSENT = {errno.ENOENT, errno.ENOTDIR, errno.ELOOP}
# the trace2 targets, switched off. the environment outranks a target named in the git config
UNTRACED = {"GIT_TRACE2": "0", "GIT_TRACE2_EVENT": "0", "GIT_TRACE2_PERF": "0"}


class Unlistable(Exception):
    pass


def unreachable(error):
    name = os.fsdecode(error.filename) if error.filename else "a path"
    return Unlistable(f"cannot reach {name}: {error.strerror}")


def checkout_holding(root):
    # the nearest directory at or above <root> with a .git entry, or None. looked up here and
    # not asked of git, which reports a checkout it cannot read in the words it uses for no
    # checkout at all
    current = os.path.realpath(root)
    while True:
        if os.path.lexists(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def tracked_and_unignored(root, checkout):
    def git(environment, *arguments):
        try:
            return subprocess.run(["git", *arguments], capture_output=True, env=environment)
        except FileNotFoundError:
            raise Unlistable(f"{checkout} is a git checkout, and git is not installed")

    def said(result):
        return result.stderr.decode(errors="replace").strip()

    # tracing the caller switched on would land on the stderr that is read for warnings, or in
    # a file inside the tree being listed, so no git call here is traced
    quiet = {name: value for name, value in os.environ.items() if not name.startswith("GIT_TRACE")}
    quiet.update(UNTRACED)

    # git has to find the repository from <root> alone, so the variables that name one for the
    # caller (GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE and the rest) are not passed on
    named = git(quiet, "rev-parse", "--local-env-vars")
    if named.returncode != 0:
        raise Unlistable(f"git could not name its repository variables: {said(named)}")
    callers = set(named.stdout.decode().split())
    own = {name: value for name, value in quiet.items() if name not in callers}

    # git skips a .git it cannot read and may settle on a repository further up, whose ignore
    # rules are not this checkout's
    top = git(own, "-C", root, "rev-parse", "--show-toplevel")
    # git ends the path with one line break, and the path may end in one of its own
    found = top.stdout[:-1] if top.stdout.endswith(b"\n") else top.stdout
    if top.returncode != 0 or not os.path.exists(found) or not os.path.samefile(found, checkout):
        raise Unlistable(f"git does not recognise the checkout at {checkout}: {said(top)}")

    listing = git(own, "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    # git exits 0 after skipping a directory it could not open, and says so only in a warning
    if listing.returncode != 0 or listing.stderr.strip():
        raise Unlistable(f"git could not list every file under {root}: {said(listing)}")
    return [name for name in listing.stdout.split(b"\0") if name]


def every_file(root):
    def refuse(error):
        # there are no ignore rules here to say a directory is not the project's, so a caller
        # that would have skipped this one by name still has to see the list fail
        raise Unlistable(f"{unreachable(error)}. outside a git checkout no directory is skipped unread")

    top = os.fsencode(root)
    names = []
    for directory, subdirectories, files in os.walk(top, onerror=refuse):
        if b".git" in subdirectories:
            subdirectories.remove(b".git")
        for name in files:
            if name != b".git":
                names.append(os.path.relpath(os.path.join(directory, name), top))
    return names


def is_regular_file(path):
    try:
        mode = os.stat(path).st_mode
    except OSError as error:
        if error.errno in ABSENT:
            return False
        raise unreachable(error)
    return stat.S_ISREG(mode)


def behind_a_link(top, name, known):
    # true when a directory between <top> and the name is a symlink. git tracks nothing through
    # one, so such a name is a tracked file whose directory was replaced: deleted, to git
    directory = os.path.dirname(name)
    if not directory:
        return False
    if directory not in known:
        known[directory] = os.path.islink(os.path.join(top, directory)) or behind_a_link(top, directory, known)
    return known[directory]


def project_files(root):
    if not os.path.isdir(root):
        raise Unlistable(f"not a directory: {root}")
    # a directory that is readable and not searchable shows names and nothing behind them, its
    # .git entry included
    if not os.access(root, os.R_OK | os.X_OK):
        raise Unlistable(f"cannot read and search {root}")
    checkout = checkout_holding(root)
    names = tracked_and_unignored(root, checkout) if checkout else every_file(root)
    top = os.fsencode(root)
    links = {}
    listed = set()
    for name in names:
        if behind_a_link(top, name, links) or not is_regular_file(os.path.join(top, name)):
            continue
        # the list is handed on one path per line, so a name holding a line break would read as
        # two paths that do not exist and its file would go unaudited
        if b"\n" in name:
            raise Unlistable(f"a file name under {root} holds a line break")
        listed.add(name)
    return sorted(listed)


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    try:
        names = project_files(root)
    except (Unlistable, OSError) as error:
        print(f"project-files: {error}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(b"".join(name + b"\n" for name in names))
    return 0


if __name__ == "__main__":
    sys.exit(main())
