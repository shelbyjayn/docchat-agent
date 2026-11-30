"""Run a file's doctests and report every result."""
import os
import subprocess
import sys
import tempfile

from tools.safe import is_path_safe


def run_doctests(path, timeout=120):
    """Run verbose doctests and return the finished process.

    The return code is 0 only when every example passes.

    >>> run_doctests('../secret.py')  # doctest: +IGNORE_EXCEPTION_DETAIL
    Traceback (most recent call last):
    ValueError: unsafe path: ../secret.py
    """
    if not isinstance(path, str) or not path or not is_path_safe(path):
        raise ValueError(f'unsafe path: {path}')
    # A fresh bytecode cache keeps Python from running a stale .pyc when a
    # quick edit leaves the file the same size within the same second.
    with tempfile.TemporaryDirectory() as cache:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONPYCACHEPREFIX=cache)
        return subprocess.run(
            [sys.executable, '-m', 'doctest', '--verbose', path],
            capture_output=True, text=True, timeout=timeout, env=env,
        )


def doctests(path):
    """Run verbose doctests and return their output, including failures.

    >>> doctests('/etc/passwd')  # doctest: +IGNORE_EXCEPTION_DETAIL
    Traceback (most recent call last):
    ValueError: unsafe path: /etc/passwd
    """
    try:
        result = run_doctests(path)
    except subprocess.TimeoutExpired:
        return f'Doctests for {path} timed out.'
    return result.stdout + result.stderr
