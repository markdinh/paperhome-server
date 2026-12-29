"""Run with the dashboard environment and the repository on PYTHONPATH."""
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
from shopping import list_app


class ShoppingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for attr,name in [('ACCESS','current.json'),('DB','items.db')]:
            override=patch.object(list_app,attr,root/name)
            override.start()
            self.addCleanup(override.stop)
        (root/"changed").touch()
        self.today = datetime.now(ZoneInfo(list_app.PUBLIC['timezone'])).date()
        self.config = dict(stay='one', arrival=str(self.today), departure=str(self.today),enabled=True,
                           digest=hashlib.sha256(b'demo').hexdigest())
        self.publish()
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=list_app.app),
                                      base_url='http://guest',headers={'Authorization':'Bearer demo'})
        self.addAsyncCleanup(self.client.aclose)

    def publish(self):
        list_app.ACCESS.write_text(json.dumps(self.config))

    async def test_dining_page_uses_configured_place(self):
        with patch.dict(list_app.PUBLIC, place="Test Cove"):
            page = (await self.client.get('/dining')).text
        self.assertIn('<small>Test Cove</small>', page)
        self.assertNotIn('__PUBLIC_PLACE__', page)

    async def test_checked_lifecycle(self):
        c=self.client
        key=(await c.post('/api/items',json={'name':'Bread'})).json()[0]['id']
        await c.post('/api/items',json={'name':'Milk'})
        self.assertEqual((await c.post('/api/items',json={'name':'  '})).status_code,422)
        row='/api/items/'+key
        await c.patch(row,json={'done':True})
        self.assertTrue((await c.get('/api/items')).json()[0]['done'])
        await c.patch(row,json={'done':False,'name':'Rolls'})
        self.assertEqual(len((await c.delete('/api/checked/'+key)).json()),2)
        await c.patch(row,json={'done':True})
        self.assertEqual(len((await c.delete('/api/checked/'+key)).json()),1)
        await c.post('/api/items',json={'name':'Tea'})
        key=(await c.get('/api/items')).json()[0]['id']
        await c.patch('/api/items/'+key,json={'done':True})
        self.assertEqual([i['name'] for i in (await c.delete('/api/checked')).json()],['Tea'])

    async def test_isolation_and_expiry(self):
        c=self.client
        self.assertEqual((await c.get('/api/items',headers={'Authorization':'Bearer invalid'})).status_code,403)
        await c.post('/api/items',json={'name':'Bread'})
        self.config.update(stay='two')
        self.publish()
        self.assertEqual((await c.get('/api/items')).json(),[])
        self.config.update(departure=str(self.today-timedelta(days=1)))
        self.publish()
        self.assertEqual((await c.get('/api/items')).status_code,403)

    async def test_home_screen_cookie_and_revocation(self):
        public = patch.dict(list_app.PUBLIC, {'public_shop': 'https://shop.example.org'})
        public.start()
        self.addCleanup(public.stop)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=list_app.app),
                                     base_url=list_app.PUBLIC['public_shop']) as client:
            headers={'X-Guest-List':'1'}
            scanned=await client.get('/api/items',headers={**headers,'Authorization':'Bearer demo'})
            self.assertEqual(scanned.status_code,200)
            cookie=scanned.headers['set-cookie'].lower()
            for flag in ['secure','httponly','samesite=strict','max-age=']:
                self.assertIn(flag,cookie)
            self.assertEqual((await client.get('/api/items')).status_code,403)
            self.assertEqual((await client.post('/api/items',headers=headers,json={'name':'Check out'})).status_code,200)
            self.assertEqual((await client.get('/api/items',headers=headers)).json()[0]['name'],'Check out')
            self.config.update(digest=hashlib.sha256(b'new').hexdigest())
            self.publish()
            self.assertEqual((await client.get('/api/items',headers=headers)).status_code,403)

    async def test_refresh_signal_on_committed_changes_only(self):
        import os
        marker=list_app.ACCESS.with_name("changed")
        os.utime(marker,(100,100))
        await self.client.get('/api/items')
        await self.client.post('/api/items',json={'name':''})
        self.assertEqual(marker.stat().st_mtime,100)
        response=await self.client.post('/api/items',json={'name':'Juice'})
        self.assertGreater(marker.stat().st_mtime,100)
        os.utime(marker,(100,100))
        await self.client.patch('/api/items/'+response.json()[0]['id'],json={'done':True})
        self.assertGreater(marker.stat().st_mtime,100)
