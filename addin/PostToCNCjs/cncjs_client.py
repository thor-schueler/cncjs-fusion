"""Access to the watch directory of cncjs over its API. Does not need Fusion."""

import http.client
import json
import socket
import ssl
import urllib.parse

TIMEOUT_CONNECT = 5
TIMEOUT_UPLOAD = 120


class CncjsError(Exception):
    """A problem that is described for the user."""


def open_socket(host, port, timeout):
    """
    @brief Connects to a server, first over IPv4. For "localhost", Python would try IPv6 first, and
      Windows needs 2 seconds to refuse that if the server only listens on IPv4.
    @param host - the name or the address of the server
    @param port - the port
    @param timeout - the time to wait for each address, in seconds
    @return the connected socket
    """
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses.sort(key=lambda entry: entry[0] != socket.AF_INET)
    problem = None
    for family, kind, protocol, _, address in addresses:
        connection = None
        try:
            connection = socket.socket(family, kind, protocol)
            connection.settimeout(timeout)
            connection.connect(address)
            connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            return connection
        except OSError as error:
            if connection:
                connection.close()
            problem = problem or error
    raise problem or OSError('no address found')


class HttpConnection(http.client.HTTPConnection):
    """An HTTP connection that uses open_socket."""

    def connect(self):
        self.sock = open_socket(self.host, self.port, self.timeout)


class HttpsConnection(http.client.HTTPSConnection):
    """An HTTPS connection that uses open_socket."""

    def __init__(self, host, port, timeout, context):
        super().__init__(host, port, timeout=timeout, context=context)
        self._tls = context

    def connect(self):
        self.sock = self._tls.wrap_socket(
            open_socket(self.host, self.port, self.timeout), server_hostname=self.host)


class CncjsClient:
    """A signed-in client of cncjs. All requests use one connection, as opening one takes time."""

    def __init__(self, server, user_name='', password=''):
        """
        @brief Signs in and checks that the server can manage folders in its watch directory.
        @param server - the address of cncjs
        @param user_name - empty if cncjs has no user accounts
        @param password - empty if cncjs has no user accounts
        """
        self._server = server.strip().rstrip('/')
        self._token = ''
        self._connection = None
        self._was_used = False  # whether the last request used an open connection
        self._base_path = ''

        try:
            self._sign_in(user_name, password)
        except CncjsError:
            self.close()
            raise

    def _sign_in(self, user_name, password):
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
            try:
                answer = self._request(method, path, content, headers, timeout)
            except (http.client.RemoteDisconnected, ConnectionError):
                # cncjs closes a connection that was not used for a few seconds. Repeating is safe,
                # because every request has the same result when it is sent twice.
                if not self._was_used:
                    raise
                answer = self._request(method, path, content, headers, timeout)
            status, text, location = answer
        except (OSError, ValueError, http.client.HTTPException) as error:
            self.close()
            raise CncjsError(f'Could not connect to {self._server} ({error}).') from error

        if 300 <= status < 400 and location:
            target = urllib.parse.urlsplit(urllib.parse.urljoin(self._server, location))
            raise CncjsError(f'{self._server} redirects to {target.scheme}://{target.netloc}. Use this address.')
        try:
            data = json.loads(text)
        except ValueError:  # e.g. an error page of a proxy
            data = None
        return status, data if isinstance(data, dict) else {}

    def _request(self, method, path, content, headers, timeout):
        """
        @brief Sends a request over the open connection, or over a new one if there is none.
        @return the HTTP status, the content of the answer and the address of a redirect or None
        """
        self._was_used = self._connection is not None
        if not self._connection:
            self._connection = self._create_connection(timeout)
        try:
            self._connection.timeout = timeout
            if self._connection.sock:
                self._connection.sock.settimeout(timeout)
            self._connection.request(method, self._base_path + path, content, headers)
            answer = self._connection.getresponse()
            return answer.status, answer.read(), answer.headers.get('Location')
        except (OSError, http.client.HTTPException):
            self.close()
            raise

    def _create_connection(self, timeout):
        url = urllib.parse.urlsplit(self._server)
        self._base_path = url.path
        if url.scheme == 'http' and url.hostname:
            return HttpConnection(url.hostname, url.port or 80, timeout=timeout)
        if url.scheme == 'https' and url.hostname:
            # Uses the certificates that the operating system trusts, including an own authority.
            return HttpsConnection(url.hostname, url.port or 443, timeout, ssl.create_default_context())
        raise ValueError('the address must start with http:// or https://')

    def close(self):
        """
        @brief Closes the connection. The next request opens a new one.
        """
        if self._connection:
            self._connection.close()
            self._connection = None

    @staticmethod
    def _describe(action, status, data):
        return f'{action} failed with status {status}: {data.get("msg") or "no reason given"}'
