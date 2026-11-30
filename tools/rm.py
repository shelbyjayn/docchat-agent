"""Delete files that match a path or glob and commit the deletion."""
import glob
import os

import git

from tools.commit import commit_paths
from tools.safe import is_path_safe


def rm(path):
    """Delete matching files and commit with the message [docchat] rm <path>.

    A pattern that matches nothing leaves the repository unchanged.

    >>> rm('/etc/*')  # doctest: +IGNORE_EXCEPTION_DETAIL
    Traceback (most recent call last):
    ValueError: unsafe path: /etc/*
    """
    if not isinstance(path, str) or not path or not is_path_safe(path):
        raise ValueError(f'unsafe path: {path}')
    matches = sorted({
        os.path.normpath(match) for match in glob.glob(path, recursive=True)
        if os.path.isfile(match) or os.path.islink(match)
    })
    matches = [
        match for match in matches
        if is_path_safe(match) and match.split(os.sep)[0] != '.git'
    ]
    if not matches:
        return f'No files match {path}; nothing was deleted.'
    repo = git.Repo('.')
    tracked = [name for name in repo.git.ls_files('-z', '--', *matches).split('\0') if name]
    for match in matches:
        os.remove(match)
    message = f'[docchat] rm {path}'
    if tracked:
        commit = commit_paths(tracked, message)
        return f'Deleted {", ".join(matches)} and committed {commit}: {message}'
    return f'Deleted {", ".join(matches)}; they were untracked, so there was nothing to commit.'
