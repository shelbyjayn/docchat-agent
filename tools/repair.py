"""Ask the agent to fix failing doctests without changing the tests."""
import ast
import collections
import doctest

from tools.doctests import run_doctests
from tools.safe import is_path_safe

DOCSTRING_NODES = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def doctest_examples(source):
    """Return a Counter of (example source, expected output) pairs, without running the code.

    >>> code = "def f():\\n    '''\\n    >>> 1 + 1\\n    2\\n    '''\\n"
    >>> doctest_examples(code)
    Counter({('1 + 1\\n', '2\\n'): 1})
    """
    parser = doctest.DocTestParser()
    examples = collections.Counter()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, DOCSTRING_NODES):
            docstring = ast.get_docstring(node, clean=False)
            if docstring:
                for example in parser.get_examples(docstring):
                    examples[(example.source, example.want)] += 1
    return examples


def _read(path):
    with open(path, encoding='utf-8', newline='') as file:
        return file.read()


def _write(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as file:
        file.write(text)


def _report(result):
    return result.stdout + result.stderr


def repair(chat, path, max_rounds=5):
    """Let the agent fix path until its doctests pass; return True on success.

    Returns False after max_rounds failed attempts, or as soon as an attempt
    changes or removes an original doctest (the file is then restored).

    >>> repair(None, '../x.py')  # doctest: +IGNORE_EXCEPTION_DETAIL
    Traceback (most recent call last):
    ValueError: unsafe path: ../x.py
    """
    if not isinstance(path, str) or not path or not is_path_safe(path):
        raise ValueError(f'unsafe path: {path}')
    original_tests = doctest_examples(_read(path))
    result = run_doctests(path)
    if result.returncode == 0:
        return True
    for _ in range(max_rounds):
        before = _read(path)
        chat.send_message(
            f'The doctests in {path} are failing. Fix the code in {path} with your '
            'editing tools so the doctests pass. Do not change, add to, or remove '
            'the existing doctest examples or their expected output.\n\n'
            f'Doctest report:\n{_report(result)}'
        )
        try:
            current_tests = doctest_examples(_read(path))
        except (OSError, SyntaxError, ValueError):
            current_tests = None
        if current_tests is None or current_tests & original_tests != original_tests:
            _write(path, before)
            return False
        result = run_doctests(path)
        if result.returncode == 0:
            return True
    return False
