"""Live ICMP subsystem and public guest API tests.

All ICMP command calls are mocked; tests never Ping public networks.
"""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from nmpas.live import LiveMonitor, sample_target, ping_once
from nmpas.server import make_server


class LiveMetricsTests(unittest.TestCase):
    def test_success_loss_and_jitter(self):
        readings=iter([(True,12.0),(True,16.0),(False,None),(True,20.0)])
        with patch('nmpas.live.ping_once',side_effect=lambda _ : next(readings)):
            x=sample_target('1.1.1.1')
        self.assertEqual(x['sent'],4)
        self.assertEqual(x['received'],3)
        self.assertEqual(x['loss_percent'],25.0)
        self.assertEqual(x['latency_ms'],16.0)
        self.assertEqual(x['jitter_ms'],4.0)
        self.assertTrue(x['reachable'])

    def test_no_ping_replies_does_not_invent_latency(self):
        with patch('nmpas.live.ping_once',return_value=(False,None)):
            x=sample_target('8.8.8.8')
        self.assertEqual(x['loss_percent'],100.0)
        self.assertIsNone(x['latency_ms'])
        self.assertIsNone(x['jitter_ms'])

    def test_ping_command_uses_no_shell_and_fixed_timeout(self):
        class Result:
            returncode=0
            stdout=b'Reply from 1.1.1.1: bytes=32 time=14ms TTL=56\r\n'
        with patch('nmpas.live.platform.system',return_value='Windows'),patch('nmpas.live.subprocess.run',return_value=Result()) as r:
            self.assertEqual(ping_once('1.1.1.1'),(True,14.0))
            cmd=r.call_args.args[0]
            self.assertEqual(cmd,['ping','-n','1','-w','1200','1.1.1.1'])
            self.assertNotIn('shell',r.call_args.kwargs)

    def test_manual_request_creates_new_readings_and_preserves_10s_interval(self):
        m=LiveMonitor()
        self.assertEqual(m.interval,10)
        sample={'sent':4,'received':4,'loss_percent':0.0,'latency_ms':13.5,
                'jitter_ms':0.5,'reachable':True}
        with patch('nmpas.live.sample_target',return_value=sample.copy()) as mocked:
            first=m.measure_now()
            second=m.measure_now()
        self.assertEqual(mocked.call_count,4)  # 2 fixed endpoints x 2 batches
        self.assertEqual(len(first['targets'][0]['history']),1)
        self.assertEqual(len(second['targets'][0]['history']),2)
        self.assertEqual(second['interval_seconds'],10)
        self.assertFalse(second['sampling'])

    def test_monitor_state_has_no_simulated_or_saved_results(self):
        monitor=LiveMonitor()
        data=monitor.snapshot()
        self.assertEqual(data['source'],'server_laptop_icmp')
        self.assertIsNone(data['updated_at'])
        self.assertTrue(all(x['latest'] is None for x in data['targets']))

class LiveEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.server=make_server(0,Path(cls.tmp.name)/'http.sqlite',exhibit=True)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.tmp.cleanup()
    def request(self,path,invite=True):
        headers={'Host':'example.ts.net'}
        if invite:headers['X-NMPAS-Invite']=self.server.invite
        return urllib.request.urlopen(urllib.request.Request(self.url+path,headers=headers),timeout=5)
    def test_live_requires_invitation(self):
        for path in ['/api/live','/api/echo']:
            with self.assertRaises(urllib.error.HTTPError) as e:self.request(path,invite=False)
            self.assertEqual(e.exception.code,403)
    def test_live_snapshot_is_not_fake_ai_prediction(self):
        with self.request('/api/live') as r:data=json.load(r)
        self.assertEqual(data['source'],'server_laptop_icmp')
        self.assertEqual(len(data['targets']),2)
        self.assertIsNone(data['updated_at'])
    def post(self,path,invite=True):
        headers={'Host':'example.ts.net','Origin':'https://example.ts.net',
                 'Content-Type':'application/json'}
        if invite:headers['X-NMPAS-Invite']=self.server.invite
        return urllib.request.urlopen(urllib.request.Request(self.url+path,headers=headers,
                                       data=b'{}',method='POST'),timeout=10)
    def test_manual_ping_blocked_for_all_guests_even_with_valid_invite(self):
        with patch.object(self.server.live_monitor,'measure_now') as mocked:
            for with_invite in (False,True):
                with self.assertRaises(urllib.error.HTTPError) as e:
                    self.post('/api/live/run',invite=with_invite)
                self.assertEqual(e.exception.code,403)
                self.assertIn('local administrator',e.exception.read().decode())
            mocked.assert_not_called()

    def test_exhibit_still_exposes_live_snapshot_and_browser_echo(self):
        with self.request('/api/live') as r:
            self.assertEqual(r.status,200)
            self.assertEqual(json.load(r)['interval_seconds'],10)
        with self.request('/api/echo?s=guest') as r:
            self.assertEqual(json.load(r),{'ok':True})

    def test_echo_only_returns_a_tiny_response(self):
        with self.request('/api/echo?s=0123') as r:
            self.assertEqual(json.load(r),{'ok':True})
            self.assertEqual(r.headers['Cache-Control'],'no-store')
    def test_pwa_has_fifth_page_and_secure_browser_endpoint(self):
        with self.request('/',invite=False) as r:
            html=r.read().decode()
        self.assertIn('id="live"',html)
        self.assertIn('data-page="live"',html)
        self.assertIn('Test My Connection',html)

class AdminManualPingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.server=make_server(0,Path(cls.tmp.name)/'admin.sqlite',exhibit=False)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.tmp.cleanup()

    def post(self,include_token=True):
        port=self.server.server_port
        headers={'Host':f'127.0.0.1:{port}',
                 'Origin':f'http://127.0.0.1:{port}',
                 'Content-Type':'application/json'}
        if include_token:
            headers['X-NMPAS-Token']=self.server.token
        return urllib.request.urlopen(urllib.request.Request(self.url+'/api/live/run',
            data=b'{}',headers=headers,method='POST'),timeout=10)

    def test_admin_token_is_required_for_manual_ping(self):
        with patch.object(self.server.live_monitor,'measure_now') as mocked:
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.post(include_token=False)
            self.assertEqual(e.exception.code,403)
            mocked.assert_not_called()

    def test_local_admin_can_measure_and_is_rate_limited(self):
        sample={'sent':4,'received':4,'loss_percent':0.0,'latency_ms':15.0,
                'jitter_ms':1.0,'reachable':True}
        with patch('nmpas.live.sample_target',return_value=sample) as mocked:
            with self.post() as r: data=json.load(r)
            self.assertEqual(r.status,200)
            self.assertEqual(mocked.call_count,2)
            self.assertEqual(data['targets'][0]['latest']['latency_ms'],15.0)
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.post()
            self.assertEqual(e.exception.code,429)
            self.assertEqual(mocked.call_count,2)

    def test_guest_button_hidden_until_mode_resolves(self):
        html=(Path(__file__).resolve().parent.parent/'web/index.html').read_text(encoding='utf-8')
        script=(Path(__file__).resolve().parent.parent/'web/app.js').read_text(encoding='utf-8')
        self.assertIn('class="secondary hidden" id="refreshLive"',html)
        self.assertIn("$('#refreshLive').classList.toggle('hidden',exhibitMode)",script)
        self.assertIn('if(exhibitMode || !token || livePending)return;',script)

if __name__=='__main__': unittest.main(verbosity=2)
