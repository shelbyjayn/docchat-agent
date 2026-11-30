"""Shared Git helper: commit exactly the paths a tool changed."""
import os

import git

FALLBACK_IDENTITY = {'name': 'docchat', 'email': 'docchat@localhost'}


def identity_env(repo):
    """Supply a commit identity only when Git has none configured.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     repo = git.Repo.init(folder)
    ...     isinstance(identity_env(repo), dict)
    True
    """
    env = {}
    for field in ('name', 'email'):
        try:
            repo.git.config('--get', f'user.{field}')
        except git.GitCommandError:
            for role in ('AUTHOR', 'COMMITTER'):
                variable = f'GIT_{role}_{field.upper()}'
                if variable not in os.environ:
                    env[variable] = FALLBACK_IDENTITY[field]
    return env


def commit_paths(paths, message):
    """Stage only these paths and make one commit with the message.

    Other staged or modified files stay out of the commit.
    Returns the short ID of the new commit.

    >>> import tempfile
    >>> start = os.getcwd()
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     repo = git.Repo.init(folder)
    ...     os.chdir(folder)
    ...     with open('a.txt', 'w') as f:
    ...         _ = f.write('a')
    ...     with open('b.txt', 'w') as f:
    ...         _ = f.write('b')
    ...     _ = commit_paths(['a.txt'], 'add a')
    ...     names = sorted(repo.head.commit.stats.files)
    ...     os.chdir(start)
    >>> names
    ['a.txt']
    """
    repo = git.Repo('.')
    with repo.git.custom_environment(**identity_env(repo)):
        repo.git.add('-A', '--', *paths)
        repo.git.commit('--only', '--allow-empty', '-m', message, '--', *paths)
    return repo.head.commit.hexsha[:7]
