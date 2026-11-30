"""A terminal coding agent that can read, edit, test, and commit files."""
import argparse
import json
import os
import shlex
import sys

import git
from dotenv import load_dotenv
from groq import Groq
from tools.calculate import calculate
from tools.ls import ls
from tools.cat import cat
from tools.grep import grep
from tools.doctests import doctests
from tools.write_file import write_file
from tools.write_files import write_files
from tools.rm import rm

functions = {
    'calculate': calculate, 'ls': ls, 'cat': cat, 'grep': grep,
    'doctests': doctests, 'write_file': write_file,
    'write_files': write_files, 'rm': rm,
}
tool_errors = (KeyError, ValueError, TypeError, OSError, git.GitError)
tool_specs = [
    {'type': 'function', 'function': {
        'name': 'calculate', 'description': 'Evaluate an arithmetic expression.',
        'parameters': {'type': 'object', 'properties': {
            'expression': {'type': 'string'}}, 'required': ['expression']}}},
    {'type': 'function', 'function': {
        'name': 'ls', 'description': 'List a folder inside the working directory.',
        'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}}}}},
    {'type': 'function', 'function': {
        'name': 'cat', 'description': 'Read a UTF-8 text file.',
        'parameters': {'type': 'object', 'properties': {
            'path': {'type': 'string'}}, 'required': ['path']}}},
    {'type': 'function', 'function': {
        'name': 'grep', 'description': 'Find matching lines in files selected by a glob.',
        'parameters': {'type': 'object', 'properties': {
            'regex': {'type': 'string'}, 'path': {'type': 'string'}},
            'required': ['regex', 'path']}}},
    {'type': 'function', 'function': {
        'name': 'doctests',
        'description': 'Run verbose doctests on a file and return the full report, including failures.',
        'parameters': {'type': 'object', 'properties': {
            'path': {'type': 'string'}}, 'required': ['path']}}},
    {'type': 'function', 'function': {
        'name': 'write_file',
        'description': (
            'Write a UTF-8 text file and commit it. Give the whole new file as contents, '
            'or give a unified diff instead of contents to change an existing file. '
            'Returns the doctest report if the file is Python.'
        ),
        'parameters': {'type': 'object', 'properties': {
            'path': {'type': 'string'},
            'contents': {'type': 'string', 'description': 'The complete new file.'},
            'commit_message': {'type': 'string'},
            'diff': {'type': 'string', 'description': 'A unified diff for this one file.'}},
            'required': ['path', 'commit_message']}}},
    {'type': 'function', 'function': {
        'name': 'write_files',
        'description': (
            'Write several UTF-8 text files in one commit. Each entry has a path and '
            'either contents or a unified diff. Returns doctest reports for Python files.'
        ),
        'parameters': {'type': 'object', 'properties': {
            'files': {'type': 'array', 'items': {'type': 'object', 'properties': {
                'path': {'type': 'string'},
                'contents': {'type': 'string'},
                'diff': {'type': 'string'}}, 'required': ['path']}},
            'commit_message': {'type': 'string'}},
            'required': ['files', 'commit_message']}}},
    {'type': 'function', 'function': {
        'name': 'rm',
        'description': 'Delete files matching a path or glob and commit the deletion.',
        'parameters': {'type': 'object', 'properties': {
            'path': {'type': 'string'}}, 'required': ['path']}}},
]


def is_repo_root(path='.'):
    """Return True if path is the top folder of a Git working tree.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     before = is_repo_root(folder)
    ...     _ = git.Repo.init(folder)
    ...     os.mkdir(os.path.join(folder, 'sub'))
    ...     after = is_repo_root(folder), is_repo_root(os.path.join(folder, 'sub'))
    >>> before, after
    (False, (True, False))
    """
    try:
        repo = git.Repo(path)
    except (git.InvalidGitRepositoryError, git.NoSuchPathError):
        return False
    if repo.bare or repo.working_tree_dir is None:
        return False
    return os.path.samefile(repo.working_tree_dir, path)


class Chat:
    """Keep the history, including tool requests and results.

    >>> Chat().messages
    []
    >>> from unittest.mock import MagicMock, patch
    >>> reply = MagicMock(content='Ready', tool_calls=None)
    >>> reply.model_dump.return_value = {'role': 'assistant', 'content': 'Ready'}
    >>> client = MagicMock()
    >>> client.chat.completions.create.return_value.choices = [MagicMock(message=reply)]
    >>> conversation = Chat()
    >>> with patch(__name__ + '.Groq', return_value=client):
    ...     conversation.send_message('Hello')
    'Ready'
    >>> conversation.messages
    [{'role': 'user', 'content': 'Hello'}, {'role': 'assistant', 'content': 'Ready'}]
    """

    def __init__(self):
        """Start a conversation, adding AGENTS.md through cat if it exists."""
        self.messages = []
        if os.path.isfile('AGENTS.md'):
            try:
                instructions = cat('AGENTS.md')
            except (ValueError, OSError):
                instructions = None
            if instructions:
                self.messages.append({'role': 'system', 'content': str(instructions)})

    def send_message(self, text):
        """Run tool requests until the model answers; see the class example."""
        load_dotenv()
        client = Groq()
        self.messages.append({'role': 'user', 'content': text})
        while True:
            completion = client.chat.completions.create(
                model=os.getenv('GROQ_MODEL', 'openai/gpt-oss-20b'),
                messages=self.messages, tools=tool_specs,
            )
            message = completion.choices[0].message
            self.messages.append(message.model_dump(exclude_none=True))
            if not message.tool_calls:
                return message.content
            for call in message.tool_calls:
                try:
                    arguments = json.loads(call.function.arguments)
                    result = functions[call.function.name](**arguments)
                except tool_errors as error:
                    result = f'Tool error: {error}'
                self.messages.append({
                    'role': 'tool', 'tool_call_id': call.id, 'content': str(result),
                })


def repl():
    """Run manual commands without an API key, or send questions to the model.

    >>> from unittest.mock import patch
    >>> with patch('builtins.input', side_effect=['/calculate "6 * 7"', EOFError]):
    ...     repl()
    42
    >>> with patch('builtins.input', side_effect=KeyboardInterrupt):
    ...     repl()
    """
    chat = Chat()
    try:
        while True:
            text = input('chat> ')
            if text.startswith('/'):
                name, *arguments = shlex.split(text[1:])
                try:
                    result = functions[name](*arguments)
                except tool_errors as error:
                    result = f'Tool error: {error}'
                print(result)
                chat.messages.append({'role': 'user', 'content': text})
                chat.messages.append({'role': 'assistant', 'content': str(result)})
            else:
                print(chat.send_message(text))
    except (EOFError, KeyboardInterrupt):
        return


def main():
    """Support one question on the command line or an interactive session.

    >>> import sys
    >>> from unittest.mock import patch
    >>> with patch.object(sys, 'argv', ['chat']), patch(__name__ + '.repl') as loop, \\
    ...         patch(__name__ + '.is_repo_root', return_value=True):
    ...     main()
    ...     loop.assert_called_once()
    >>> import io
    >>> with patch.object(sys, 'argv', ['chat']), patch(__name__ + '.repl') as loop, \\
    ...         patch(__name__ + '.is_repo_root', return_value=False), \\
    ...         patch('sys.stderr', io.StringIO()):
    ...     main()
    Traceback (most recent call last):
    SystemExit: 1
    >>> loop.called
    False
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('message', nargs='?')
    args = parser.parse_args()
    if not is_repo_root('.'):
        print('Error: run chat from the top folder of a Git repository.', file=sys.stderr)
        sys.exit(1)
    if args.message:
        print(Chat().send_message(args.message))
    else:
        repl()


if __name__ == '__main__':
    main()
