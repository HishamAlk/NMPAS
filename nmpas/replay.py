"""Feed synthetic metric samples at a fixed interval to demonstrate continuous ingestion."""
import argparse,time
import pandas as pd
from .schema import ROOT
from .service import Engine

def main():
    p=argparse.ArgumentParser();p.add_argument('--interval',type=float,default=1);p.add_argument('--cycles',type=int,default=1);a=p.parse_args()
    if a.interval<.1 or a.cycles<1:p.error('interval >= 0.1 seconds and cycles >= 1 required')
    df=pd.read_csv(ROOT/'data/custom/demo.csv');engine=Engine()
    try:
        for _ in range(a.cycles):
            for i in range(len(df)):
                row=df.iloc[[i]].copy();row['timestamp']=pd.Timestamp.now(tz='UTC').isoformat()
                r=engine.predict(row,source='synthetic_stream');print(r['records'][0]['prediction'],flush=True);time.sleep(a.interval)
    except KeyboardInterrupt:print('Replay stopped.')
if __name__=='__main__':main()
