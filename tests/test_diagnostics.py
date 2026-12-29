"""Diagnostic endpoints: legacy GET ack and batched POST, restricted to display IPs."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx


class DiagnosticTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import server, runtime
        self.server = server
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.log = Path(tmp.name) / 'diag.log'
        for p in (patch.dict(os.environ, {'PAPERHOME_DISPLAY_IPS': '192.0.2.11', 'PAPERHOME_STORE_DIAGNOSTICS': '1'}),
                  patch.object(runtime, 'DIAGNOSTIC_LOG', self.log)):
            p.start()
            self.addCleanup(p.stop)

    def client(self, ip):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=self.server.app, client=(ip, 1234)),
                                 base_url='http://testserver')

    async def test_legacy_get_acknowledged_with_200(self):
        async with self.client('192.0.2.11') as c:
            r = await c.get('/diagnostic', params={'event': '2026-12-29T07:24:00.000Z v0.4.19 APPLICATION START', 't': 1})
        self.assertEqual(r.status_code, 200)
        self.assertIn('APPLICATION START', self.log.read_text())

    async def test_batch(self):
        rows = [f'2026-12-29T07:24:0{i}.000Z v0.4.19 EVENT {i}' for i in range(3)]
        async with self.client('192.0.2.11') as c:
            self.assertEqual((await c.post('/diagnostic-batch', content=json.dumps(rows))).status_code, 204)
            self.assertEqual((await c.post('/diagnostic-batch', content=json.dumps(['bad'] * 3))).status_code, 400)
            self.assertEqual((await c.post('/diagnostic-batch', content=json.dumps(rows * 9))).status_code, 400)
        self.assertEqual(self.log.read_text().splitlines(), rows)

    async def test_other_hosts_refused(self):
        async with self.client('192.0.2.99') as c:
            self.assertEqual((await c.get('/diagnostic')).status_code, 403)
            self.assertEqual((await c.post('/diagnostic-batch', content='[]')).status_code, 403)


if __name__ == '__main__':
    unittest.main()
