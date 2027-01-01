"""Tests how the add-in uses its connection to cncjs, with a stand-in for cncjs."""

import os
import socket
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(ROOT, 'addin', 'test'), os.path.join(ROOT, 'addin'), os.path.join(ROOT, 'test')]

import fake_cncjs
import fake_fusion

fake_fusion.install()
from PostToCNCjs import cncjs_client
from PostToCNCjs.cncjs_client import CncjsClient, CncjsError


class ConnectionTest(unittest.TestCase):
    """Counts the connections, because each one can take seconds."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.server = fake_cncjs.start(folder.name, has_users=False)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.address = f'http://localhost:{self.server.server_port}'
        patcher = mock.patch.object(cncjs_client, 'open_socket', wraps=cncjs_client.open_socket)
        self.open_socket = patcher.start()
        self.addCleanup(patcher.stop)

    def connect(self):
        client = CncjsClient(self.address)
        self.addCleanup(client.close)
        return client

    def test_one_connection_for_all_requests(self):
        client = self.connect()
        for number in range(5):
            client.upload(f'Part/Setup/{number}.nc', b'M30')
        self.assertEqual(len(client.list_files('Part/Setup')), 5)
        self.assertEqual(self.open_socket.call_count, 1)

    def test_connects_again_if_cncjs_closed_the_connection(self):
        client = self.connect()
        client._connection.sock.shutdown(socket.SHUT_RDWR)
        client.upload('Part/Setup/1.nc', b'M30')
        self.assertEqual(client.list_files('Part/Setup'), ['1.nc'])
        self.assertEqual(self.open_socket.call_count, 2)

    def test_server_that_has_stopped(self):
        client = self.connect()
        client.close()
        self.server.shutdown()
        self.server.server_close()
        with self.assertRaisesRegex(CncjsError, 'Could not connect'):
            client.list_files('Part')

    def test_ipv4_first(self):
        port = self.server.server_port
        addresses = [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, '', ('::1', port, 0, 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', port))]
        with mock.patch.object(socket, 'getaddrinfo', return_value=addresses):
            connection = cncjs_client.open_socket('localhost', port, 5)
        self.addCleanup(connection.close)
        self.assertEqual(connection.family, socket.AF_INET)


if __name__ == '__main__':
    unittest.main()
