import unittest

import httpx

from lib.http_cache import SessionReadTransport


class ReadCacheTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.now = 0

        def handle(request):
            self.calls.append(request)
            return httpx.Response(200, json={"version": len(self.calls)}, headers={"content-range": "0-0/12"})

        self.transport = SessionReadTransport(httpx.MockTransport(handle), clock=lambda: self.now)
        self.client = httpx.Client(transport=self.transport, base_url="https://example.test")

    def tearDown(self):
        self.client.close()

    def test_reuses_read_and_preserves_count_header(self):
        a = self.client.get('/rest/v1/students')
        b = self.client.get('/rest/v1/students')
        self.assertEqual(a.json(), b.json())
        self.assertEqual(b.headers['content-range'], '0-0/12')
        self.assertEqual(len(self.calls), 1)

    def test_expires_and_invalidates_after_write(self):
        self.client.get('/rest/v1/students')
        self.now = 21
        self.client.get('/rest/v1/students')
        self.client.patch('/rest/v1/students', json={"active": False})
        self.client.get('/rest/v1/students')
        self.assertEqual(len(self.calls), 4)

    def test_separates_tokens_filters_and_ranges(self):
        for path, headers in [('/rest/v1/students', {'Authorization': 'Bearer a'}),
                              ('/rest/v1/students', {'Authorization': 'Bearer b'}),
                              ('/rest/v1/students?active=eq.true', {}),
                              ('/rest/v1/students', {'Range': '0-9'})]:
            self.client.get(path, headers=headers)
        self.assertEqual(len(self.calls), 4)

    def test_auth_and_rpc_are_never_cached(self):
        for _ in range(2):
            self.client.get('/auth/v1/user')
            self.client.get('/rest/v1/rpc/report')
        self.assertEqual(len(self.calls), 4)

    def test_cached_compressed_response_is_not_decoded_twice(self):
        import gzip
        transport = SessionReadTransport(httpx.MockTransport(
            lambda r: httpx.Response(200, content=gzip.compress(b'{"ok":true}'),
                                     headers={"content-encoding": "gzip"})))
        with httpx.Client(transport=transport) as client:
            first = client.get('https://example.test/rest/v1/students')
            second = client.get('https://example.test/rest/v1/students')
            self.assertEqual(first.json(), second.json())
            self.assertNotIn('content-encoding', second.headers)

    def test_clients_do_not_share_cache(self):
        self.client.get('/rest/v1/students')
        with httpx.Client(transport=SessionReadTransport(httpx.MockTransport(lambda r: httpx.Response(200, json={'other': True})))) as other:
            self.assertEqual(other.get('https://example.test/rest/v1/students').json(), {'other': True})


if __name__ == '__main__':
    unittest.main()
