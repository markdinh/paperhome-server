import unittest
from unittest.mock import patch
import httpx
from fastapi import FastAPI
import manual_refresh as m


class ManualRefreshTest(unittest.IsolatedAsyncioTestCase):
    async def test_device_only(self):
        app=FastAPI()
        app.include_router(m.router)
        for ip in ['198.51.100.1',*m.DISPLAYS]:
            transport=httpx.ASGITransport(app=app,client=(ip,1234))
            with patch.object(m,'load_settings',return_value={}),patch.object(m,'threading') as threads,patch.object(m,'started',float('-inf')),patch.object(m,'status','idle'):
                async with httpx.AsyncClient(transport=transport,base_url='http://' + m.DASHBOARD_HOST) as client:
                    url='/display/manual'
                    if ip not in m.DISPLAYS:
                        self.assertEqual((await client.get(url)).status_code,403)
                        continue
                    self.assertEqual((await client.post(url,content='x'*32)).status_code,403)
                    response=await client.get(url)
                    token=response.json()['token']
                    reply=await client.post(url,content=token)
                    self.assertEqual(reply.json()['state'],'running')
                    self.assertEqual((await client.post(url,content=token)).status_code,403)
                    m.status='ready'
                    self.assertEqual((await client.post(url,content=reply.json()['token'])).json()['state'],'ready')
                    threads.Thread.assert_called_once()

    async def test_two_panels(self):
        import server
        from tempfile import TemporaryDirectory
        from pathlib import Path
        prefs = {'display_layout': 'main-landscape'}
        ips = ('192.0.2.11', '192.0.2.12')
        def client(ip):
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=server.app, client=(ip,1234)),
                                     base_url='http://' + m.DASHBOARD_HOST)
        import os
        with TemporaryDirectory() as tmp, patch.object(server,'OUTPUT',Path(tmp)), \
             patch.dict(os.environ, {'PAPERHOME_DISPLAY_IPS': ','.join(ips)}), \
             patch.object(server,'load_settings',return_value=prefs), patch.object(server,'save_settings',prefs.update), \
             patch.object(server,'verify_csrf'), patch.object(m,'DISPLAYS',ips), patch.object(m,'SECOND_DISPLAY',ips[1]), \
             patch.dict(server.app.dependency_overrides, {server.authenticate: lambda: True}), \
             patch.object(m,'challenges',dict(zip(ips,['a'*32,'b'*32]))), patch.object(m,'load_settings',return_value={}), \
             patch.object(m,'started',float('-inf')), patch.object(m,'status','idle'), patch.object(m,'threading') as threads:
            for i in range(1,5):
                (Path(tmp)/f'display{i}.png').write_bytes(bytes([i]))
            from PIL import Image
            from io import BytesIO
            image = Image.new("RGB", (3, 2))
            image.putpixel((0, 0), (255, 0, 0))
            image.save(Path(tmp)/"display2.png")
            async with client(ips[0]) as a, client(ips[1]) as b:
                path = '/settings/api/display-layout'
                self.assertEqual([p['layout'] for p in (await a.get(path)).json()['panels']], ['main-landscape']*2)
                self.assertEqual((await a.post(path,json={'layouts':['main-portrait','bad']})).status_code,400)
                self.assertEqual(prefs, {'display_layout':'main-landscape'})
                self.assertEqual((await a.post(path,json={'layouts':['main-landscape','main-portrait']})).status_code,200)
                rotated = Image.open(BytesIO((await a.get('/display/selected.png')).content))
                self.assertEqual(rotated.size, (2, 3))
                self.assertEqual(rotated.getpixel((1, 0)), (255, 0, 0))
                preview = Image.open(BytesIO((await a.get('/display/2.png')).content))
                self.assertEqual(preview.size, (3, 2))
                self.assertEqual((await b.get('/display/selected.png')).content,bytes([1]))
                url = '/display/manual'
                x,y = [(await c.get(url)).json()['token'] for c in (a,b)]
                self.assertEqual((await b.post(url,content=x)).status_code,403)
                import asyncio
                replies = await asyncio.gather(a.post(url,content=x), b.post(url,content=y))
                self.assertEqual([r.json()['state'] for r in replies], ['running','running'])
                threads.Thread.assert_called_once()

    def test_home_manual_and_scheduled_fingerprints(self):
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import render_fingerprint as rf
        with TemporaryDirectory() as tmp, patch.object(rf,'render_fingerprint',return_value='same'), \
             patch.dict(os.environ, PAPERHOME_RENDER_CANDIDATE='candidate', PAPERHOME_MANUAL_RENDER='0'):
            root=Path(tmp)
            for name in ('original.png','display1.png','display1-native.png','display2.png','dashboard.html','.render-fingerprint'):
                (root/name).write_text('same')
            with self.assertRaises(SystemExit) as skip:
                rf.begin_render(root,root,None,{})
            self.assertEqual(skip.exception.code,75)
            os.environ['PAPERHOME_MANUAL_RENDER']='1'
            self.assertEqual(rf.begin_render(root,root,None,{}),(Path('candidate'),'same'))
