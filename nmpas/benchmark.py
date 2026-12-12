"""Local throughput and persistence timings; not a production capacity claim."""
import json,tempfile,time,platform
from pathlib import Path
import numpy as np
import pandas as pd
from .schema import ROOT
from .service import Engine

def main():
    source=pd.read_csv(ROOT/'data/custom/performance.csv');results=[]
    with tempfile.TemporaryDirectory() as tmp:
        engine=Engine(Path(tmp)/'benchmark.sqlite');engine.predict(source.head(5),persist=False)
        for n in [1,100,1000,5000]:
            df=pd.concat([source]*((n//len(source))+1),ignore_index=True).head(n)
            durations=[];processing=[]
            for _ in range(3):
                start=time.perf_counter();r=engine.predict(df,source='system_test');durations.append((time.perf_counter()-start)*1000);processing.append(r['processing_ms'])
            results.append(dict(rows=n,repeats=3,median_end_to_end_ms=float(np.median(durations)),
                median_processing_ms=float(np.median(processing)),records_per_second=n/(np.median(durations)/1000)))
    out={'environment':platform.platform(),'note':'Warm model, local SQLite, median of three runs; includes inference, evidence and committed storage. Processing excludes storage. No browser render or network time.', 'measurements':results}
    (ROOT/'results/system_benchmark.json').write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
