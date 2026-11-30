"""Apply a unified diff to one text file without touching the working tree."""
import os
import subprocess
import tempfile


def _git(args, folder, stdin=None):
    """Run a Git command in folder and return the finished process."""
    return subprocess.run(
        ['git', *args], cwd=folder, input=stdin,
        capture_output=True, text=True,
    )


def patched_text(path, original, diff):
    """Return original with diff applied, or raise ValueError.

    The diff must name only path and its context must match.

    >>> diff = '--- a/notes.txt\\n+++ b/notes.txt\\n@@ -1,3 +1,3 @@\\n first\\n-old\\n+new\\n last\\n'
    >>> patched_text('notes.txt', 'first\\nold\\nlast\\n', diff)
    'first\\nnew\\nlast\\n'
    >>> patched_text('other.txt', 'first\\nold\\nlast\\n', diff)  # doctest: +ELLIPSIS
    Traceback (most recent call last):
    ValueError: ...
    >>> patched_text('notes.txt', 'first\\nchanged\\nlast\\n', diff)  # doctest: +ELLIPSIS
    Traceback (most recent call last):
    ValueError: ...
    """
    if not isinstance(diff, str) or not diff.strip():
        raise ValueError(f'empty diff for {path}')
    if not diff.endswith('\n'):
        diff += '\n'
    target = os.path.normpath(path)
    with tempfile.TemporaryDirectory() as folder:
        _git(['init', '-q'], folder)
        level = None
        for strip in ('-p1', '-p0'):
            listing = _git(['apply', '--numstat', strip, '-'], folder, diff)
            names = [line.split('\t', 2)[-1] for line in listing.stdout.splitlines()]
            if listing.returncode == 0 and [os.path.normpath(n) for n in names] == [target]:
                level = strip
                break
        if level is None:
            raise ValueError(f'diff must change exactly one file, {path}')
        copy = os.path.join(folder, target)
        os.makedirs(os.path.dirname(copy) or folder, exist_ok=True)
        with open(copy, 'w', encoding='utf-8', newline='') as file:
            file.write(original)
        applied = _git(['apply', '--whitespace=nowarn', level, '-'], folder, diff)
        if applied.returncode != 0:
            raise ValueError(f'diff does not apply to {path}: {applied.stderr.strip()}')
        if not os.path.isfile(copy):
            raise ValueError(f'diff may not delete {path}')
        with open(copy, encoding='utf-8', newline='') as file:
            return file.read()
