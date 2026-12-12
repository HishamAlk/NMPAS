import json,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
import pandas as pd
from nmpas.schema import ROOT,LABELS,validate_custom
from nmpas.simulate import generate
from nmpas.train import group_split,metrics
from nmpas.service import Engine
from nmpas.server import make_server,load_or_create_invitation
from nmpas.datasets import load_nsl,load_cic
class DataTests(unittest.TestCase):
    def setUp(self):self.df=generate(42,episodes=28,points=3)
    def test_reproducible(self):pd.testing.assert_frame_equal(self.df,generate(42,28,3))
    def test_all_scenarios(self):self.assertEqual(set(self.df.label),set(LABELS))
    def test_missing_schema_rejected(self):
        with self.assertRaises(ValueError):validate_custom(self.df.drop(columns=['jitter_average_ms']))
    def test_invalid_percent_rejected(self):
        d=self.df.copy();d.loc[0,'packet_loss_rate_percent']=105
        with self.assertRaises(ValueError):validate_custom(d)
    def test_unknown_status_rejected(self):
        d=self.df.copy();d.loc[0,'device_reachability_status']=2
        with self.assertRaises(ValueError):validate_custom(d)
    def test_outage_nan_preserved(self):
        d=validate_custom(self.df);self.assertTrue(d.loc[d.label.eq('Device Unavailable'),'round_trip_time_ms'].isna().all())
    def test_episode_isolation(self):
        a,b=group_split(self.df,.25);self.assertFalse(set(a.episode_id)&set(b.episode_id));self.assertEqual(set(a.label),set(b.label))
    def test_fpr_definition(self):
        m=metrics(['Normal','Normal','Abnormal Traffic'],['Normal','Abnormal Traffic','Normal']);self.assertEqual(m['false_positive_rate'],.5)
    def test_nsl_features_exclude_labels(self):
        _,f,_=load_nsl(ROOT/'data/raw/nsl_kdd/KDDTest+.txt');self.assertEqual(len(f),41);self.assertNotIn('difficulty',f)
    def test_cic_identifiers_excluded(self):
        _,f,_=load_cic(ROOT/'data/cicids2017_subset.csv.gz');self.assertNotIn('Destination Port',f);self.assertNotIn('source_file',f)
class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.db=Path(cls.tmp.name)/'test.sqlite';cls.engine=Engine(cls.db)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_predict_without_labels(self):
        r=self.engine.predict(generate(2,7,2).drop(columns=['label']),persist=False)
        self.assertEqual(r['count'],14);self.assertTrue(all(0<=x['confidence']<=1 for x in r['records']))
    def test_outage_alert(self):
        d=generate(7,7,2);r=self.engine.predict(d[d.label.eq('Device Unavailable')],persist=False)
        self.assertTrue(all(x['prediction']=='Device Unavailable' and x['severity']=='critical' for x in r['records']))
    def test_persist_and_ack(self):
        r=self.engine.predict(generate(8,7,2));alert=next(x for x in r['records'] if x['prediction']!='Normal')
        self.engine.acknowledge(alert['id']);history=Engine(self.db).history()
        self.assertTrue(next(x for x in history['records'] if x['id']==alert['id'])['acknowledged'])
    def test_label_not_input(self):
        d=generate(3,7,2);p1=self.engine.predict(d,persist=False);d['label']='FAKE';p2=self.engine.predict(d,persist=False)
        self.assertEqual([x['prediction'] for x in p1['records']],[x['prediction'] for x in p2['records']])
    def test_benchmark_models(self):
        for kind,path,loader in [('nsl_kdd',ROOT/'data/raw/nsl_kdd/KDDTest+.txt',load_nsl),('cicids2017',ROOT/'data/cicids2017_subset.csv.gz',load_cic)]:
            df,_,_=loader(path);self.assertEqual(self.engine.predict(df.iloc[:5],kind,persist=False)['count'],5)
class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.server=make_server(0,Path(cls.tmp.name)/'http.sqlite');threading.Thread(target=cls.server.serve_forever,daemon=True).start();cls.url=f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.tmp.cleanup()
    def request(self,path,body=None,token=True):
        h={'Content-Type':'application/json'}
        if token:h['X-NMPAS-Token']=self.server.token
        return urllib.request.urlopen(urllib.request.Request(self.url+path,data=json.dumps(body).encode() if body is not None else None,headers=h))
    def test_status(self):
        with self.request('/api/status') as r:self.assertTrue(json.load(r)['models']['custom'])
    def test_csrf_rejected(self):
        with self.assertRaises(urllib.error.HTTPError) as e:self.request('/api/demo',{'dataset':'custom'},False)
        self.assertEqual(e.exception.code,403)
    def test_upload_and_history(self):
        with self.request('/api/predict',{'dataset':'custom','csv':generate(11,7,2).to_csv(index=False)}) as r:self.assertEqual(json.load(r)['count'],14)
        with self.request('/api/history') as r:self.assertGreaterEqual(json.load(r)['total'],14)
    def test_invalid_upload(self):
        with self.assertRaises(urllib.error.HTTPError) as e:self.request('/api/predict',{'csv':'a,b\n1,2'})
        self.assertEqual(e.exception.code,400)
    def test_no_path_traversal(self):
        with self.assertRaises(urllib.error.HTTPError) as e:self.request('/../models/custom.joblib')
        self.assertEqual(e.exception.code,404)
    def test_html_asset(self):
        with self.request('/') as r:self.assertIn(b'Network overview',r.read())
class StableInviteTests(unittest.TestCase):
    def test_persistent_invitation_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'results'/'exhibit_invitation.txt'
            first=load_or_create_invitation(p)
            self.assertEqual(first,load_or_create_invitation(p))
            self.assertGreaterEqual(len(first),32)
            s1=make_server(0,Path(d)/'db1.sqlite',exhibit=True,invite=first)
            s1.server_close()
            s2=make_server(0,Path(d)/'db2.sqlite',exhibit=True,invite=load_or_create_invitation(p))
            self.assertEqual(first,s2.invite)
            s2.server_close()
    def test_secret_can_be_rotated(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'exhibit_invitation.txt'
            first=load_or_create_invitation(p)
            p.unlink()
            self.assertNotEqual(first,load_or_create_invitation(p))

class PWATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.server=make_server(0,Path(cls.tmp.name)/'pwa.sqlite',exhibit=True)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.url=f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.tmp.cleanup()
    def request(self,path,body=None,invite=True,origin=True):
        h={'Host':'demo.trycloudflare.com'}
        if invite:h['X-NMPAS-Invite']=self.server.invite
        if body is not None:
            h['Content-Type']='application/json'
            if origin:h['Origin']='https://demo.trycloudflare.com'
        return urllib.request.urlopen(urllib.request.Request(self.url+path,data=json.dumps(body).encode() if body is not None else None,headers=h))
    def test_pwa_assets(self):
        for url,ctype in [('/sw.js','javascript'),('/icons/nmpas-192.png','image/png'),('/manifest.webmanifest','manifest+json')]:
            with self.request(url,invite=False) as r:
                self.assertEqual(r.status,200);self.assertIn(ctype,r.headers['Content-Type'])
    def test_pwa_manifest_invite(self):
        with self.request('/manifest.webmanifest?invite='+self.server.invite,invite=False) as r:
            self.assertIn(self.server.invite,json.load(r)['start_url'])
    def test_remote_read_needs_invite(self):
        with self.assertRaises(urllib.error.HTTPError) as err:self.request('/api/history',invite=False)
        self.assertEqual(err.exception.code,403)
        with self.request('/api/status') as r:
            data=json.load(r);self.assertEqual(data['mode'],'exhibition');self.assertIsNone(data['token'])
    def test_local_host_header_does_not_bypass_guest_invite(self):
        # Reverse proxies may forward localhost Host, so verify it is not trusted.
        for path in ('/api/status','/api/history','/api/evaluation'):
            request=urllib.request.Request(self.url+path,headers={'Host':f'127.0.0.1:{self.server.server_port}'})
            with self.assertRaises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(request)
            self.assertEqual(err.exception.code,403)

    def test_exhibition_blocks_sensitive_writes(self):
        for path,data in [('/api/history/clear',{'confirmation':'DELETE ALL RECORDS'}),('/api/ack',{'id':1}),('/api/predict',{'dataset':'custom','records':[{}]})]:
            with self.assertRaises(urllib.error.HTTPError) as err:self.request(path,data)
            self.assertEqual(err.exception.code,403)
    def test_exhibition_demo_auth_and_rate_limit(self):
        with self.assertRaises(urllib.error.HTTPError) as err:self.request('/api/demo',{'dataset':'custom'},invite=False)
        self.assertEqual(err.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as err:self.request('/api/demo',{'dataset':'custom'},origin=False)
        self.assertEqual(err.exception.code,403)
        with self.request('/api/demo',{'dataset':'custom'}) as r:
            data=json.load(r);self.assertGreater(data['count'],0)
        with self.assertRaises(urllib.error.HTTPError) as err:self.request('/api/demo',{'dataset':'custom'})
        self.assertEqual(err.exception.code,429)
        with self.request('/api/history') as r:self.assertGreater(json.load(r)['total'],0)
if __name__=='__main__':unittest.main(verbosity=2)
