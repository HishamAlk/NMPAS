"""Dataset-specific schemas. Never relabel flow timing as measured latency/jitter."""
import hashlib
from pathlib import Path
import pandas as pd
import numpy as np
from .schema import FEATURES, NSL_COLUMNS, validate_custom

def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def load_custom(path):
    return validate_custom(pd.read_csv(path),labels=True),FEATURES,[]

def load_nsl(path):
    df=pd.read_csv(path,header=None)
    if df.shape[1]!=43: raise ValueError('NSL-KDD TXT must have 43 columns, including label and difficulty')
    df.columns=NSL_COLUMNS
    df['original_label']=df.label.str.rstrip('.')
    df['label']=np.where(df.original_label.eq('normal'),'Normal','Abnormal Traffic')
    features=NSL_COLUMNS[:41]
    categorical=['protocol_type','service','flag']
    for c in set(features)-set(categorical): df[c]=pd.to_numeric(df[c],errors='raise')
    return df,features,categorical

def load_cic(path):
    files=sorted(Path(path).rglob('*.csv')) if Path(path).is_dir() else [Path(path)]
    if not files: raise ValueError('No CICIDS2017 CSV files found')
    frames=[]
    for file in files:
        d=pd.read_csv(file,encoding='utf-8-sig',low_memory=False)
        d.columns=d.columns.str.strip()
        if 'Label' in d: d=d.rename(columns={'Label':'label'})
        if 'label' not in d: raise ValueError(f'{file.name}: Label column missing')
        d['source_file']=d.get('source_file',file.name)
        frames.append(d)
    df=pd.concat(frames,ignore_index=True)
    if df.label.isna().any(): raise ValueError('Missing CICIDS2017 labels')
    df['original_label']=df.label.astype(str).str.strip()
    df['label']=np.where(df.original_label.str.upper().eq('BENIGN'),'Normal','Abnormal Traffic')
    excluded={'label','original_label','source_file','Flow ID','Source IP','Destination IP','Src IP','Dst IP',
              'Source Port','Destination Port','Src Port','Dst Port','Timestamp','Unnamed: 0'}
    features=[c for c in df.columns if c not in excluded and not c.startswith('Unnamed')]
    for c in features: df[c]=pd.to_numeric(df[c],errors='coerce')
    df[features]=df[features].replace([np.inf,-np.inf],np.nan)
    if len(features)<5: raise ValueError('Insufficient numeric CIC flow features')
    return df,features,[]
