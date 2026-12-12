"""Download public mirrors with provenance; no accounts or credentials required."""
import argparse,concurrent.futures,json,urllib.request
import pandas as pd
from .schema import ROOT
from .datasets import sha256
CIC_FILES=['Tuesday-WorkingHours.pcap_ISCX.csv','Wednesday-workingHours.pcap_ISCX.csv','Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv']
def download(url,path):
    if path.exists(): return path
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.part')
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url,timeout=90) as r,open(tmp,'wb') as out:
                expected=r.headers.get('Content-Length');total=0
                while True:
                    b=r.read(1024*1024)
                    if not b:break
                    out.write(b);total+=len(b)
                if expected and total!=int(expected):raise IOError('Incomplete download')
            tmp.replace(path);print('Downloaded',path.name,total,flush=True);return path
        except Exception:
            tmp.unlink(missing_ok=True)
            if attempt==2:raise

def main():
    p=argparse.ArgumentParser();p.add_argument('dataset',choices=['nsl_kdd','cicids2017']);p.add_argument('--cap-per-class',type=int,default=6000)
    args=p.parse_args();manifest=[]
    if args.dataset=='nsl_kdd':
        for name in ['KDDTrain+.txt','KDDTest+.txt']:
            url='https://raw.githubusercontent.com/defcom17/NSL_KDD/master/'+name.replace('+','%2B')
            path=download(url,ROOT/'data/raw/nsl_kdd'/name)
            manifest.append(dict(file=name,url=url,sha256=sha256(path),bytes=path.stat().st_size))
    else:
        def get(name):
            url='https://huggingface.co/datasets/c01dsnap/CIC-IDS2017/resolve/main/'+name+'?download=true'
            path=download(url,ROOT/'data/raw/cicids2017'/name)
            df=pd.read_csv(path,low_memory=False);df.columns=df.columns.str.strip()
            sampled=pd.concat([g.sample(n=min(len(g),args.cap_per_class),random_state=42) for _,g in df.groupby('Label')])
            sampled['source_file']=name
            provenance=dict(file=name,url=url,sha256=sha256(path),bytes=path.stat().st_size,original_rows=len(df),
                original_class_counts=df.Label.value_counts().to_dict(),sampled_rows=len(sampled),sampled_class_counts=sampled.Label.value_counts().to_dict())
            return sampled,provenance
        with concurrent.futures.ThreadPoolExecutor(3) as pool: outputs=list(pool.map(get,CIC_FILES))
        prepared=ROOT/'data/cicids2017_subset.csv.gz'
        pd.concat([x[0] for x in outputs],ignore_index=True).to_csv(prepared,index=False,compression='gzip')
        manifest=[x[1] for x in outputs]
        manifest.append(dict(prepared_file=prepared.name,sha256=sha256(prepared),sampling=f'Seed 42, at most {args.cap_per_class} rows per ORIGINAL class per capture file. Three-capture subset; not full CICIDS2017.'))
    (ROOT/f'data/{args.dataset}_provenance.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
if __name__=='__main__':main()
