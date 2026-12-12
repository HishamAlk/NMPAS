"""Inference, explanations and durable SQLite history."""
import json,sqlite3,time
from datetime import datetime,timezone
import joblib
import numpy as np
import pandas as pd
from .schema import ROOT,FEATURES,validate_custom

def clean(value):
    if isinstance(value,dict): return {str(k):clean(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)): return [clean(v) for v in value]
    if isinstance(value,np.generic):value=value.item()
    if isinstance(value,float) and not np.isfinite(value):return None
    return value

class Engine:
    def __init__(self,db=None):
        self.db=str(db or ROOT/'data/history.sqlite3');self.models={}
        with self.connect() as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS records (id INTEGER PRIMARY KEY, created_at TEXT,
             dataset TEXT, source TEXT, device_id TEXT, timestamp TEXT, prediction TEXT, confidence REAL,
             severity TEXT, payload TEXT, evidence TEXT, acknowledged INTEGER DEFAULT 0, processing_ms REAL)''')
            conn.execute('CREATE INDEX IF NOT EXISTS ix_dataset_id ON records(dataset,id)')
    def connect(self):return sqlite3.connect(self.db,timeout=15)
    def model(self,kind):
        if kind not in self.models:
            path=ROOT/'models'/f'{kind}.joblib'
            if not path.exists():raise ValueError(f'{kind} model is not trained. Follow README training commands.')
            self.models[kind]=joblib.load(path) # trusted local artifacts only, never user-uploaded pickle
        return self.models[kind]
    def predict(self,df,kind='custom',source='uploaded_csv',persist=True):
        start=time.perf_counter();bundle=self.model(kind)
        if kind=='custom':df=validate_custom(df)
        missing=set(bundle['features'])-set(df.columns)
        if missing:raise ValueError('Missing model features: '+', '.join(sorted(missing)))
        x=df[bundle['features']];pipe=bundle['pipeline'];pred=pipe.predict(x);prob=pipe.predict_proba(x).max(axis=1)
        novelty=-bundle['isolation_model'].score_samples(bundle['isolation_preprocess'].transform(x))
        output=[];now=datetime.now(timezone.utc).isoformat()
        for i,(_,row) in enumerate(df.iterrows()):
            payload=clean(row.to_dict());label=str(pred[i]);evidence=[]
            for feature,(lo,hi) in bundle['normal_ranges'].items():
                v=payload.get(feature)
                if v is not None and isinstance(v,(float,int)) and (v<lo or v>hi):
                    distance=max(lo-v,v-hi)/max(hi-lo,1e-8)
                    evidence.append(dict(feature=feature,value=v,normal_p05=lo,normal_p95=hi,distance=distance))
            evidence=sorted(evidence,key=lambda x:-x['distance'])[:4]
            severity='critical' if label=='Device Unavailable' else ('warning' if label!='Normal' else 'normal')
            output.append(dict(created_at=now,dataset=kind,source=source,
              device_id=str(payload.get('device_id','benchmark-flow')),timestamp=str(payload.get('timestamp',now)),
              prediction=label,confidence=float(prob[i]),severity=severity,payload=payload,evidence=evidence,
              novelty_score=float(novelty[i]),novelty_flag=bool(novelty[i]>bundle['isolation_threshold']),
              acknowledged=0,processing_ms=0))
        elapsed=(time.perf_counter()-start)*1000
        for r in output:r['processing_ms']=elapsed/max(len(output),1)
        if persist:
            with self.connect() as conn:
                for r in output:
                    # Novelty metadata is retained with the input payload for history reconstruction.
                    r['payload']['_novelty_score']=r['novelty_score'];r['payload']['_novelty_flag']=r['novelty_flag']
                    cursor=conn.execute('INSERT INTO records(created_at,dataset,source,device_id,timestamp,prediction,confidence,severity,payload,evidence,processing_ms) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                        (r['created_at'],kind,source,r['device_id'],r['timestamp'],r['prediction'],r['confidence'],r['severity'],json.dumps(r['payload'],allow_nan=False),json.dumps(r['evidence'],allow_nan=False),r['processing_ms']))
                    r['id']=cursor.lastrowid
        return {'count':len(output),'anomalies':sum(r['prediction']!='Normal' for r in output),'processing_ms':elapsed,'records':output}
    def history(self,kind='custom',limit=500,device=None):
        limit=max(1,min(int(limit),20000));params=[kind];where='dataset=?'
        if device:where+=' AND device_id=?';params.append(device)
        with self.connect() as conn:
            conn.row_factory=sqlite3.Row
            rows=conn.execute(f'SELECT * FROM records WHERE {where} ORDER BY id DESC LIMIT ?',params+[limit]).fetchall()
            total=conn.execute('SELECT count(*) FROM records WHERE '+where,params).fetchone()[0]
        out=[]
        for row in reversed(rows):
            r=dict(row);r['payload']=json.loads(r['payload']);r['evidence']=json.loads(r['evidence']);out.append(r)
        return {'records':out,'total':total,'returned':len(out)}
    def acknowledge(self,id):
        with self.connect() as conn:
            cur=conn.execute("UPDATE records SET acknowledged=1 WHERE id=? AND prediction!='Normal'",(int(id),))
            if not cur.rowcount:raise ValueError('Alert not found')

    def clear_history(self):
        """Delete saved predictions and alerts across all datasets atomically."""
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            count=conn.execute('SELECT COUNT(*) FROM records').fetchone()[0]
            conn.execute('DELETE FROM records')
        return {'deleted':count}
