"""Write several UTF-8 files, commit them together, and test the Python ones."""
import os

import git

from tools.commit import commit_paths
from tools.doctests import doctests
from tools.patch import patched_text
from tools.safe import is_path_safe


def _new_text(entry, path):
    """Return the full new contents for one batch entry, or raise ValueError."""
    has_contents = entry.get('contents') is not None
    has_diff = entry.get('diff') is not None
    if has_contents == has_diff:
        raise ValueError(f'give exactly one of contents or diff for {path}')
    if has_contents:
        if not isinstance(entry['contents'], str):
            raise ValueError(f'contents for {path} must be text')
        return entry['contents']
    if not os.path.isfile(path):
        raise ValueError(f'cannot patch {path} because it does not exist')
    try:
        with open(path, encoding='utf-8', newline='') as file:
            original = file.read()
    except UnicodeDecodeError as error:
        raise ValueError(f'cannot patch {path} because it is not UTF-8 text') from error
    return patched_text(path, original, entry['diff'])


def plan_writes(files):
    """Check every entry before anything is written.

    Returns a list of (path, new_text) pairs.

    >>> plan_writes([{'path': 'a.txt', 'contents': 'hi'}])
    [('a.txt', 'hi')]
    >>> plan_writes([{'path': 'a.txt', 'contents': 'hi'},
    ...              {'path': '/tmp/x', 'contents': 'no'}])  # doctest: +IGNORE_EXCEPTION_DETAIL
    Traceback (most recent call last):
    ValueError: unsafe path: /tmp/x
    """
    if not isinstance(files, list) or not files:
        raise ValueError('files must be a non-empty list of {path, contents} entries')
    for entry in files:
        if not isinstance(entry, dict) or not isinstance(entry.get('path'), str):
            raise ValueError('each entry needs a path')
        path = entry['path']
        if not path or not is_path_safe(path):
            raise ValueError(f'unsafe path: {path}')
    plan = []
    seen = set()
    for entry in files:
        path = entry['path']
        key = os.path.normpath(path)
        if key in seen:
            raise ValueError(f'{path} appears more than once in the batch')
        seen.add(key)
        if key.split(os.sep)[0] == '.git':
            raise ValueError(f'refusing to write inside .git: {path}')
        if os.path.isdir(path):
            raise ValueError(f'{path} is a directory')
        plan.append((path, _new_text(entry, path)))
    return plan


def _snapshot(paths):
    """Remember each file's bytes, or None if it does not exist yet."""
    saved = {}
    for path in paths:
        if os.path.isfile(path):
            with open(path, 'rb') as file:
                saved[path] = file.read()
        else:
            saved[path] = None
    return saved


def _restore(saved):
    """Put files back the way _snapshot found them."""
    for path, data in saved.items():
        if data is None:
            if os.path.isfile(path):
                os.remove(path)
        else:
            with open(path, 'wb') as file:
                file.write(data)


def write_files(files, commit_message):
    """Write every file, make one commit, and return each Python file's doctest report.

    Each entry is a dict with a path and either contents or a unified diff.
    Every path is checked before any file is written.
    """
    plan = plan_writes(files)
    paths = [path for path, _ in plan]
    repo = git.Repo('.')
    ignored = repo.ignored(*paths)
    if ignored:
        raise ValueError(f'refusing to write ignored files: {", ".join(ignored)}')
    saved = _snapshot(paths)
    try:
        for path, text in plan:
            folder = os.path.dirname(path)
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='') as file:
                file.write(text)
        message = f'[docchat] {commit_message}'
        commit = commit_paths(paths, message)
    except Exception:
        _restore(saved)
        try:
            repo.git.reset('-q', '--', *paths)
        except git.GitCommandError:
            pass
        raise
    lines = [f'Wrote {", ".join(paths)} and committed {commit}: {message}']
    for path in paths:
        if path.endswith('.py'):
            lines.append(f'\nDoctest report for {path}:\n{doctests(path)}')
    return '\n'.join(lines)
