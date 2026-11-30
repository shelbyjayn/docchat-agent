"""Write one UTF-8 file, commit it, and test it if it is Python."""
from tools.safe import is_path_safe
from tools.write_files import write_files


def write_file(path, contents=None, commit_message='', diff=None):
    """Write UTF-8 text (or apply a unified diff), commit, and return the doctest report.

    >>> write_file('../outside.txt', 'x', 'nope')  # doctest: +IGNORE_EXCEPTION_DETAIL
    Traceback (most recent call last):
    ValueError: unsafe path: ../outside.txt
    """
    if not isinstance(path, str) or not path or not is_path_safe(path):
        raise ValueError(f'unsafe path: {path}')
    entry = {'path': path}
    if contents is not None:
        entry['contents'] = contents
    if diff is not None:
        entry['diff'] = diff
    return write_files([entry], commit_message or f'write {path}')
