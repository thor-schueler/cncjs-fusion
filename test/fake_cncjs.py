"""Stand-in for the watch API of cncjs, so that the tests need no server.

Usage: python test/fake_cncjs.py <command> [arguments]
Runs the command with the address and the watch directory of the stand-in as its last arguments, first
without and then with user accounts. In the second case, user name and password follow. A Python file
runs with the same Python.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

USER, PASSWORD = 'fusion', 's3cret'


class Handler(BaseHTTPRequestHandler):
    """Answers like feat/watch-folder-api, as far as the add-in and the post use it."""

    protocol_version = 'HTTP/1.1'

    def handle_request(self):
        content = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        url = urllib.parse.urlsplit(self.path)
        is_raw = self.headers.get('Content-Type') == 'application/octet-stream'
        params = dict(urllib.parse.parse_qsl(url.query))
        if content and not is_raw:
            params.update(json.loads(content))
        method = self.command
        if method == 'POST':
            method = self.headers.get('X-HTTP-Method-Override', method)

        if (method, url.path) == ('POST', '/api/signin'):
            self.sign_in(params)
        elif self.headers.get('Authorization') != 'Bearer token' and url.path.startswith('/api/'):
            self.answer(403, {'msg': 'Forbidden'})
        elif (method, url.path) == ('GET', '/api/watch/status'):
            self.answer(200, {'configured': True, 'supportsFolders': True})
        elif (method, url.path) == ('POST', '/api/watch/files'):
            self.list_files(params.get('path', ''))
        elif (method, url.path) == ('PUT', '/api/watch/file'):
            self.write_file(params, content if is_raw else params.get('data', '').encode())
        elif url.path == '/api/watch/file':
            self.read_file(params.get('file', ''))
        else:
            self.answer(404, {})

    do_GET = do_POST = do_PUT = handle_request

    def sign_in(self, params):
        is_valid = not self.server.has_users or (params.get('name'), params.get('password')) == (USER, PASSWORD)
        self.answer(200 if is_valid else 401, {'token': 'token'} if is_valid else {'msg': 'Authentication failed'})

    def resolve(self, path):
        root = self.server.watch_directory
        target = os.path.normpath(os.path.join(root, path))
        return target if os.path.commonpath([root, target]) == root else None

    def list_files(self, path):
        folder = self.resolve(path)
        if not folder or not os.path.isdir(folder):
            self.answer(404 if folder else 400, {'msg': 'Folder not found'})
            return
        self.answer(200, {'path': path, 'files': [
            {'name': entry.name, 'type': 'd' if entry.is_dir() else 'f'} for entry in os.scandir(folder)]})

    def write_file(self, params, data):
        path = params.get('file', '')
        target = self.resolve(path)
        if not path or not target:
            self.answer(400, {'msg': 'Invalid path'})
            return
        if str(params.get('overwrite', True)).lower() == 'false' and os.path.exists(target):
            self.answer(409, {'msg': 'File already exists'})
            return
        if str(params.get('createFolders', False)).lower() == 'true':
            os.makedirs(os.path.dirname(target), exist_ok=True)
        elif not os.path.isdir(os.path.dirname(target)):
            self.answer(404, {'msg': 'Folder not found'})
            return
        with open(target, 'wb') as file:
            file.write(data)
        self.answer(200, {'file': path})

    def read_file(self, path):
        target = self.resolve(path)
        if not target or not os.path.isfile(target):
            self.answer(404, {'msg': 'File not found'})
            return
        with open(target, encoding='utf-8') as file:
            self.answer(200, {'file': path, 'data': file.read()})

    def answer(self, status, data):
        content = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *_):
        pass


def start(watch_directory, has_users):
    """
    @brief Starts the stand-in on a free port of this computer.
    @param watch_directory - the folder for the files
    @param has_users - True if signing in needs a user name and password
    @return the server. Its address is http://localhost:<server_port>.
    """
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    server.watch_directory = os.path.realpath(watch_directory)
    server.has_users = has_users
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main(command):
    if command[0].endswith('.py'):
        command = [sys.executable, '-B', *command]
    for has_users in (False, True):
        print(f'== {"With" if has_users else "Without"} user accounts', flush=True)
        with tempfile.TemporaryDirectory() as folder:
            server = start(folder, has_users)
            login = [USER, PASSWORD] if has_users else []
            result = subprocess.run([*command, f'http://127.0.0.1:{server.server_port}', folder, *login], check=False)
            server.shutdown()
        if result.returncode:
            return result.returncode
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]) if sys.argv[1:] else __doc__)
