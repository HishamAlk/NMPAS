from pathlib import Path
import numpy as np
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
FEATURES = ['round_trip_time_ms','packet_loss_rate_percent','jitter_average_ms',
            'interface_utilization_percent','bytes_per_second','response_time_ms',
            'device_reachability_status','throughput_mbps','packets_per_second']
LABELS = ['Normal','Congestion','High Latency','Packet Loss Event','Jitter Instability',
          'Device Unavailable','Suspicious Abnormal Traffic']
NSL_COLUMNS = ('duration protocol_type service flag src_bytes dst_bytes land wrong_fragment urgent hot '
 'num_failed_logins logged_in num_compromised root_shell su_attempted num_root num_file_creations '
 'num_shells num_access_files num_outbound_cmds is_host_login is_guest_login count srv_count serror_rate '
 'srv_serror_rate rerror_rate srv_rerror_rate same_srv_rate diff_srv_rate srv_diff_host_rate dst_host_count '
 'dst_host_srv_count dst_host_same_srv_rate dst_host_diff_srv_rate dst_host_same_src_port_rate '
 'dst_host_srv_diff_host_rate dst_host_serror_rate dst_host_srv_serror_rate dst_host_rerror_rate '
 'dst_host_srv_rerror_rate label difficulty').split()

def validate_custom(df, labels=False):
    df = df.copy()
    df.columns = df.columns.str.strip()
    required = FEATURES + (['label'] if labels else [])
    missing = sorted(set(required) - set(df.columns))
    if missing: raise ValueError('Missing columns: ' + ', '.join(missing))
    if df.empty: raise ValueError('Dataset is empty')
    status = df['device_reachability_status'].replace({'Reachable':1,'Unreachable':0,'reachable':1,'unreachable':0})
    df['device_reachability_status'] = pd.to_numeric(status, errors='raise')
    if not df.device_reachability_status.isin([0,1]).all(): raise ValueError('Reachability must be 0 or 1')
    for col in FEATURES:
        df[col] = pd.to_numeric(df[col], errors='raise')
        if np.isinf(df[col]).any(): raise ValueError(f'{col}: infinite values are invalid')
        if (df[col].dropna() < 0).any(): raise ValueError(f'{col}: negative values are invalid')
    for col in ['packet_loss_rate_percent','interface_utilization_percent']:
        if (df[col].dropna()>100).any(): raise ValueError(f'{col}: values must be within 0 to 100')
    # Missing response timing on an unreachable device is meaningful; preserve NaN.
    if df[FEATURES].isna().sum(axis=1).gt(5).any(): raise ValueError('Too many missing metrics in a record')
    if labels and (df.label.isna().any() or not df.label.isin(LABELS).all()):
        raise ValueError('Unknown or missing performance label')
    if 'timestamp' in df:
        df['timestamp'] = pd.to_datetime(df.timestamp, utc=True, errors='raise').astype(str)
    return df
