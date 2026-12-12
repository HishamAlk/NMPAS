"""Local laboratory web server. Bound to loopback; no remote telemetry or CDN assets."""
import argparse,io,json,secrets,threading,hmac,time,os,re
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlparse,parse_qs,quote
import pandas as pd
from .schema import ROOT
from .service import Engine,clean
from .datasets import load_nsl,load_cic
from .live import LiveMonitor

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,body,content_type='application/json'):
        if content_type=='application/json':body=json.dumps(clean(body),allow_nan=False).encode()
        elif isinstance(body,str):body=body.encode()
        self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers();self.wfile.write(body)
    def check_host(self):
        return self.headers.get('Host') in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
    def valid_invite(self):
        # Short-lived bearer link, distributed only to meeting attendees by QR.
        value=self.headers.get('X-NMPAS-Invite','')
        return bool(self.server.exhibit and value and hmac.compare_digest(value,self.server.invite))
    def allowed_view(self):
        # Funnel connects to the loopback proxy, and may forward a loopback Host.
        # Never treat Host as authentication while the guest mode is enabled.
        return self.valid_invite() if self.server.exhibit else self.check_host()
    def valid_post_origin(self):
        origin=self.headers.get('Origin')
        if not origin:return not self.server.exhibit  # Browser POSTs always include Origin.
        host=self.headers.get('Host','')
        if self.server.exhibit:
            if origin == f'https://{host}':return True
            # Some local reverse proxies rewrite Host to localhost. The guest
            # bearer token is still REQUIRED for every endpoint, including GET.
            if self.check_host() and origin.startswith('https://'):
                return (urlparse(origin).hostname or '').endswith('.ts.net')
            return False
        return origin in {f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}
    def do_GET(self):
        if not self.server.exhibit and not self.check_host():return self.send(403,{'error':'Invalid host'})
        try:
            u=urlparse(self.path);q=parse_qs(u.query);kind=q.get('dataset',['custom'])[0]
            if kind not in ['custom','cicids2017','nsl_kdd']:raise ValueError('Unknown dataset')
            if u.path.startswith('/api/') and not self.allowed_view():
                return self.send(403,{'error':'Invitation required. Open the NMPAS QR link shared by the presenter.'})
            if u.path=='/api/status':return self.send(200,{'token':None if self.server.exhibit else self.server.token,
                'version':'1.2.2-pwa-live-ping-admin-only','mode':'exhibition' if self.server.exhibit else 'controlled laboratory',
                'models':{k:(ROOT/'models'/f'{k}.joblib').exists() for k in ['custom','cicids2017','nsl_kdd']}})
            if u.path=='/api/live':return self.send(200,self.server.live_monitor.snapshot())
            if u.path=='/api/echo':return self.send(200,{'ok':True})
            if u.path=='/api/history':return self.send(200,self.server.engine.history(kind,q.get('limit',[500])[0],q.get('device',[None])[0]))
            if u.path=='/api/evaluation':
                path=ROOT/'results'/kind/'metrics.json'
                return self.send(200,json.loads(path.read_text())) if path.exists() else self.send(404,{'error':'No evaluation yet'})
            if u.path=='/api/export':
                records=self.server.engine.history(kind,20000)['records']
                flat=[dict(id=r['id'],timestamp=r['timestamp'],device_id=r['device_id'],source=r['source'],prediction=r['prediction'],confidence=r['confidence'],acknowledged=r['acknowledged'],**{k:v for k,v in r['payload'].items() if k not in ['timestamp','device_id','source','prediction','confidence','acknowledged','id']}) for r in records]
                df=pd.DataFrame(flat)
                # Avoid CSV formula execution when the export is opened in a spreadsheet.
                for c in df.select_dtypes(include='object'):df[c]=df[c].map(lambda v:"'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v)
                return self.send(200,df.to_csv(index=False),'text/csv; charset=utf-8')
            if u.path=='/university-logo.jpeg':return self.send(200,(ROOT/'web/university-logo.jpeg').read_bytes(),'image/jpeg')
            if u.path in ('/university-logo.png','/icons/nmpas-192.png','/icons/nmpas-512.png'):
                return self.send(200,(ROOT/'web'/u.path.lstrip('/')).read_bytes(),'image/png')
            if u.path=='/manifest.webmanifest':
                manifest=json.loads((ROOT/'web/manifest.webmanifest').read_text(encoding='utf-8'))
                invite=q.get('invite',[''])[0]
                if self.server.exhibit and invite and hmac.compare_digest(invite,self.server.invite):
                    # PWA launched from an installed icon retains the temporary invitation.
                    manifest['start_url']='/?invite='+quote(invite,safe='')+'&source=pwa'
                return self.send(200,json.dumps(manifest),'application/manifest+json; charset=utf-8')
            if u.path=='/sw.js':return self.send(200,(ROOT/'web/sw.js').read_bytes(),'application/javascript; charset=utf-8')
            assets={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}
            if u.path in assets:
                file=ROOT/'web'/assets[u.path];mime={'html':'text/html','js':'application/javascript','css':'text/css'}[file.suffix[1:]]
                body=file.read_bytes()
                if u.path=='/' and self.server.exhibit:
                    invite=q.get('invite',[''])[0]
                    if invite and hmac.compare_digest(invite,self.server.invite):
                        # The correct start_url must be in the manifest on FIRST HTML parse
                        # so Add to Home Screen opens the installed app with its invitation.
                        body=body.replace(b'href="/manifest.webmanifest"',
                            ('href="/manifest.webmanifest?invite='+quote(invite,safe='')+'"').encode('ascii'))
                return self.send(200,body,mime+'; charset=utf-8')
            return self.send(404,{'error':'Not found'})
        except (ValueError,KeyError) as e:self.send(400,{'error':str(e)})
        except Exception as e:self.send(500,{'error':'Server error: '+str(e)})
    def do_POST(self):
        if self.server.exhibit:
            # Guests can see automatic ICMP readings, but must not trigger OS Ping.
            # Deny at the HTTP handler, not just by hiding the UI button.
            if self.path=='/api/live/run':
                return self.send(403,{'error':'Manual Ping is available only to the local administrator (port 8765).'})
            # No CSV uploads, acknowledgement, deletion or other admin actions through Funnel.
            if self.path!='/api/demo':return self.send(403,{'error':'Disabled during exhibition'})
            if not self.valid_invite():return self.send(403,{'error':'Valid exhibition invitation required'})
        else:
            if not self.check_host():return self.send(403,{'error':'Invalid host'})
            if self.headers.get('X-NMPAS-Token')!=self.server.token:return self.send(403,{'error':'Invalid session token'})
        if not self.valid_post_origin():return self.send(403,{'error':'Invalid origin'})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if size<=0 or size>25*1024*1024:raise ValueError('Request must be between 1 byte and 25 MB')
            body=json.loads(self.rfile.read(size));kind=body.get('dataset','custom')
            if kind not in ['custom','nsl_kdd','cicids2017']:raise ValueError('Unknown dataset')
            if self.path=='/api/live/run':
                # Admin-only: exhibition requests were rejected before parsing.
                # One manual measurement per 5 seconds per local server process.
                with self.server.live_run_lock:
                    elapsed=time.monotonic()-self.server.last_live_run
                    if elapsed < 5:
                        return self.send(429,{'error':'A Ping was just requested. Please wait a few seconds before trying again.'})
                    self.server.last_live_run=time.monotonic()
                return self.send(200,self.server.live_monitor.measure_now())
            if self.path=='/api/history/clear':
                if body.get('confirmation')!='DELETE ALL RECORDS':raise ValueError('Explicit confirmation required')
                return self.send(200,self.server.engine.clear_history())
            if self.path=='/api/ack':self.server.engine.acknowledge(body['id']);return self.send(200,{'ok':True})
            if self.path=='/api/demo':
                if self.server.exhibit:
                    # Global cooldown and total cap protect the host laptop during Q&A.
                    with self.server.exhibit_lock:
                        if self.server.demo_runs>=30:
                            return self.send(429,{'error':'Demonstration session limit reached. Ask presenter to restart the exhibition server.'})
                        if time.monotonic()-self.server.last_demo<3:
                            return self.send(429,{'error':'A demonstration just ran. Refresh the Overview to see shared results, or try again in a few seconds.'})
                        self.server.last_demo=time.monotonic()
                        self.server.demo_runs+=1
                if kind=='custom':df=pd.read_csv(ROOT/'data/custom/demo.csv')
                elif kind=='nsl_kdd':df,_,_=load_nsl(ROOT/'data/raw/nsl_kdd/KDDTest+.txt');df=df.sample(200,random_state=17)
                else:df,_,_=load_cic(ROOT/'data/cicids2017_subset.csv.gz');df=df.sample(200,random_state=17)
                result=self.server.engine.predict(df,kind,'synthetic_demo' if kind=='custom' else 'benchmark_replay')
            elif self.path=='/api/predict':
                if 'csv' in body:
                    if kind=='nsl_kdd':
                        from .schema import NSL_COLUMNS
                        df=pd.read_csv(io.StringIO(body['csv']),header=None)
                        if df.shape[1]!=43:raise ValueError('NSL-KDD upload expects original 43-column TXT/CSV without header')
                        df.columns=NSL_COLUMNS
                    else:
                        df=pd.read_csv(io.StringIO(body['csv']));df.columns=df.columns.str.strip()
                        if kind=='cicids2017':
                            import numpy as np
                            features=self.server.engine.model(kind)['features']
                            for c in features:
                                if c in df:df[c]=pd.to_numeric(df[c],errors='coerce')
                            df=df.replace([np.inf,-np.inf],np.nan)
                else:df=pd.DataFrame(body.get('records',[]))
                if len(df)>20000:raise ValueError('Upload limited to 20,000 records per request; use CLI for training')
                if df.empty:raise ValueError('No records supplied')
                result=self.server.engine.predict(df,kind,'uploaded_csv')
            else:return self.send(404,{'error':'Not found'})
            # Return latest data through history separately, avoiding very large responses.
            result.pop('records',None);return self.send(200,result)
        except (ValueError,KeyError,pd.errors.ParserError) as e:self.send(400,{'error':str(e)})
        except FileNotFoundError as e:self.send(400,{'error':'Dataset/model file missing. See README.'})
        except Exception as e:self.send(500,{'error':'Processing failed: '+str(e)})

def load_or_create_invitation(path):
    """Keep the invite stable across launches of the same, locally hosted PWA.

    The invite stays on disk *outside* the public web directory. Keep private:
    anyone with the QR link can view the guest demo while Funnel is running.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        candidate = secrets.token_urlsafe(32)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass  # Another startup just created it; use that value.
        else:
            with os.fdopen(fd, 'w', encoding='ascii') as f:
                f.write(candidate + '\n')
    invite = path.read_text(encoding='ascii').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', invite):
        raise ValueError('Invalid saved invitation. Stop the server and securely restore or rotate results/exhibit_invitation.txt.')
    return invite

def make_server(port=8765,db=None,exhibit=False,invite=None):
    # Always listen only on the laptop. Use a secure tunnel for exhibition.
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.engine=Engine(db)
    server.exhibit=exhibit
    server.token=secrets.token_urlsafe(32)
    server.invite=(invite or secrets.token_urlsafe(32)) if exhibit else ''
    server.exhibit_lock=threading.Lock()
    server.demo_runs=0
    server.last_demo=0
    server.live_monitor=LiveMonitor(interval_seconds=10)
    server.live_run_lock=threading.Lock()
    server.last_live_run=0
    return server

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--port',type=int,default=None)
    p.add_argument('--exhibit',action='store_true',help='Enable restricted QR demonstration; saved invite persists across restarts')
    a=p.parse_args()
    invite_file=ROOT/'results'/'exhibit_invitation.txt'
    saved_invite=load_or_create_invitation(invite_file) if a.exhibit else None
    server=make_server(a.port if a.port is not None else (8766 if a.exhibit else 8765),exhibit=a.exhibit,invite=saved_invite)
    print(f'NMPAS running at http://127.0.0.1:{server.server_port} (Ctrl+C to stop)',flush=True)
    if a.exhibit:
        # Kept outside web/, models/ and exports: never served by this application.
        print('EXHIBITION MODE — limited audience demo, no uploads/acks/history deletion.',flush=True)
        print('Persistent private invite saved at: '+str(invite_file),flush=True)
        print('Local presenter link: http://127.0.0.1:'+str(server.server_port)+'/?invite='+server.invite,flush=True)
        print('This invitation remains valid after restart; only share the full QR with intended guests.',flush=True)
    server.live_monitor.start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.live_monitor.stop()
        server.server_close()
if __name__=='__main__':main()
