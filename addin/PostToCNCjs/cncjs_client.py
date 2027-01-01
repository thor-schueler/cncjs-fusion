"""Access to the watch directory of cncjs over its API. Does not need Fusion."""

import json
import ssl
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT_CONNECT = 5
TIMEOUT_UPLOAD = 120


class CncjsError(Exception):
    """A problem that is described for the user."""


class CncjsClient:
    """A signed-in connection to cncjs."""

    def __init__(self, server, user_name='', password=''):
        """
        @brief Signs in and checks that the server can manage folders in its watch directory.
        @param server - the address of cncjs
        @param user_name - empty if cncjs has no user accounts
        @param password - empty if cncjs has no user accounts
        """
        self._server = server.strip().rstrip('/')
        self._token = ''
        # Uses the certificates that the operating system trusts, including an own authority.
        self._ssl_context = ssl.create_default_context()

        status, data = self._send_json('POST', '/api/signin', {'name': user_name, 'password': password})
        if status == 401:
            raise CncjsError('cncjs refused the user name or password.')
        if status != 200 or not data.get('token'):
            raise CncjsError(f'Signing in failed with status {status}. Is this the address of cncjs?')
        self._token = data['token']

        status, data = self._send_json('GET', '/api/watch/status')
        if status != 200:
            raise CncjsError(f'Reading the watch directory status failed with status {status}.')
        if not data.get('configured'):
            raise CncjsError('cncjs has no watch directory configured.')
        if not data.get('supportsFolders'):
            raise CncjsError('This version of cncjs cannot manage folders in the watch directory.')

    def list_files(self, folder):
        """
        @brief Lists the files in a folder, without its subfolders.
        @param folder - the path relative to the watch directory
        @return the names of the files, or an empty list if the folder does not exist
        """
        status, data = self._send_json('POST', '/api/watch/files', {'path': folder})
        if status == 404:
            return []
        if status != 200:
            raise CncjsError(self._describe(f'Listing {folder}', status, data))
        return [entry['name'] for entry in data.get('files', []) if entry.get('type') == 'f']

    def upload(self, path, content):
        """
        @brief Writes a file. Creates missing folders and replaces an existing file.
        @param path - the path relative to the watch directory
        @param content - the content as bytes
        """
        query = urllib.parse.urlencode({'file': path, 'createFolders': 'true', 'overwrite': 'true'})
        status, data = self._send('PUT', f'/api/watch/file?{query}', content, 'application/octet-stream', TIMEOUT_UPLOAD)
        if status != 200:
            raise CncjsError(self._describe(f'Uploading {path}', status, data))
        if data.get('file') != path:
            raise CncjsError(f'cncjs did not confirm that {path} was written.')

    def _send_json(self, method, path, body=None):
        content = None if body is None else json.dumps(body).encode()
        return self._send(method, path, content, 'application/json', TIMEOUT_CONNECT)

    def _send(self, method, path, content, content_type, timeout):
        """
        @brief Sends a request.
        @param method - the HTTP method
        @param path - the path and query of the address
        @param content - the content as bytes, or None
        @param content_type - the type of the content
        @param timeout - the time to wait for the server, in seconds
        @return the HTTP status and the answer as a dictionary
        """
        headers = {'Content-Type': content_type}
        if self._token:
            headers['Authorization'] = f'Bearer {self._token}'
        try:
            request = urllib.request.Request(self._server + path, data=content, headers=headers, method=method)
            try:
                answer = urllib.request.urlopen(request, timeout=timeout, context=self._ssl_context)
            except urllib.error.HTTPError as error:  # an answer with an error status
                answer = error
            with answer:
                status, text = answer.status, answer.read()
                location = answer.headers.get('Location')
        except (OSError, ValueError) as error:  # URLError is an OSError, a wrong address a ValueError
            reason = getattr(error, 'reason', error)
            raise CncjsError(f'Could not connect to {self._server} ({reason}).') from error

        if 300 <= status < 400 and location:
            target = urllib.parse.urlsplit(urllib.parse.urljoin(self._server, location))
            raise CncjsError(f'{self._server} redirects to {target.scheme}://{target.netloc}. Use this address.')
        try:
            data = json.loads(text)
        except ValueError:  # e.g. an error page of a proxy
            data = None
        return status, data if isinstance(data, dict) else {}

    @staticmethod
    def _describe(action, status, data):
        return f'{action} failed with status {status}: {data.get("msg") or "no reason given"}'
