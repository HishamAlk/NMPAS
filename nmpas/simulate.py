"""Reproducible synthetic monitoring scenarios; these are NOT measured device data."""
import numpy as np
import pandas as pd
from .schema import LABELS,ROOT

def generate(seed=42, episodes=140, points=30):
    rng=np.random.default_rng(seed); rows=[]
    start=pd.Timestamp('2026-01-01',tz='UTC')
    for ep in range(episodes):
        label=LABELS[ep%len(LABELS)]
        capacity=float(rng.choice([100,1000]))
        base_rtt=rng.uniform(8,45); base_util=rng.uniform(15,65)
        for tick in range(points):
            rtt=max(0.2,rng.normal(base_rtt,5)); util=np.clip(rng.normal(base_util,8),0,100)
            loss=max(0,rng.normal(.25,.45)); jitter=max(.05,rng.normal(3,1.8)); reachable=1
            # Variable severity, overlap and device offsets prevent a single exact rule boundary.
            severity=rng.uniform(.55,1.2)
            if label=='Congestion': util=np.clip(rng.normal(91,7),0,100); rtt+=60*severity; loss+=rng.uniform(0,3)
            if label=='High Latency': rtt+=rng.uniform(90,250)*severity
            if label=='Packet Loss Event': loss+=rng.uniform(4,30)*severity; rtt+=rng.uniform(0,35)
            if label=='Jitter Instability': jitter+=rng.uniform(15,65)*severity; rtt+=rng.uniform(0,30)
            if label=='Device Unavailable': reachable=0; loss=100; rtt=np.nan; jitter=np.nan; util=0
            throughput=capacity*util/100*rng.uniform(.82,1)
            pps=throughput*1e6/8/rng.uniform(500,1450)
            if label=='Suspicious Abnormal Traffic':
                pps*=rng.uniform(6,16); util=np.clip(util+rng.uniform(10,30),0,100)
            if not reachable: throughput=0; pps=0
            rows.append(dict(timestamp=(start+pd.Timedelta(seconds=ep*points*5+tick*5)).isoformat(),
                device_id=f'lab-device-{ep%8+1:02d}',episode_id=f'episode-{ep:04d}',
                source='synthetic_scenario',round_trip_time_ms=rtt,packet_loss_rate_percent=min(loss,100),
                jitter_average_ms=jitter,interface_utilization_percent=util,bytes_per_second=throughput*1e6/8,
                response_time_ms=rtt+rng.uniform(1,15) if reachable else np.nan,
                device_reachability_status=reachable,throughput_mbps=throughput,packets_per_second=pps,label=label))
    return pd.DataFrame(rows)

def main():
    path=ROOT/'data/custom/performance.csv'; path.parent.mkdir(parents=True,exist_ok=True)
    generate().to_csv(path,index=False)
    # Different RNG and independent episodes for demonstration, excluded from evaluation.
    generate(seed=2026,episodes=14,points=12).to_csv(ROOT/'data/custom/demo.csv',index=False)
    print(path)
if __name__=='__main__': main()
