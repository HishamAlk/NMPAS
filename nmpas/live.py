"""ICMP reachability and latency sampled from the NMPAS Windows host.

This is host-side ping, not SNMP and not browser/phone ICMP. Fixed public
reference destinations prevent exposing a server-side arbitrary-host scanner.
The latest samples are kept in memory only, never mixed into ML history.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import platform
import re
import subprocess
import threading
import time

TARGETS = (
    ('cloudflare', '1.1.1.1', 'Cloudflare DNS'),
    ('google', '8.8.8.8', 'Google DNS'),
)

# Windows ping.exe reports time=12ms, time<1ms, or time=12 ms in English.
# On localized Windows, the time field may be localized: TTL is retained but
# an unparseable reply has latency=null rather than an invented measurement.
TIME_PATTERN = re.compile(r'(?:\btime\s*|\bzeit\s*|\btemps\s*|\btiempo\s*|زمن\s*|الوقت\s*)[=<:]\s*(\d+(?:[.,]\d+)?)\s*(?:ms|millisecond|مللي|ملي)?', re.IGNORECASE)


def ping_once(host: str, timeout_ms: int = 1200) -> tuple[bool, float | None]:
    """Attempt a single OS ICMP Echo. No shell, and host is a fixed IP literal."""
    windows = platform.system().lower() == 'windows'
    cmd = (['ping', '-n', '1', '-w', str(timeout_ms), host] if windows else
           ['ping', '-n', '-c', '1', '-W', '2', host])
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=4, check=False)
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return False, None
    text = r.stdout.decode('utf-8', errors='replace')
    if windows and '\ufffd' in text:
        # Windows ping may use OEM encoding; latin-1 preserves ASCII "time=".
        text = r.stdout.decode('latin-1', errors='replace')
    if r.returncode != 0:
        return False, None
    match = TIME_PATTERN.search(text)
    if match:
        try:
            value = float(match.group(1).replace(',', '.'))
            if 0 <= value < 100000:
                return True, 0.5 if '<' in text[max(0, match.start()):match.start()+12] else round(value, 2)
        except ValueError:
            pass
    # A successful command indicates replies, but their RTT is not parseable.
    return True, None


def sample_target(host: str, attempts: int = 4):
    results = [ping_once(host) for _ in range(attempts)]
    rtts = [ms for ok, ms in results if ok and ms is not None]
    received = sum(1 for ok, _ in results if ok)
    jitter = (sum(abs(b-a) for a,b in zip(rtts,rtts[1:]))/(len(rtts)-1)
              if len(rtts) >= 2 else None)
    return {
        'sent': attempts,
        'received': received,
        'loss_percent': round((attempts-received)*100/attempts, 1),
        'latency_ms': round(sum(rtts)/len(rtts), 2) if rtts else None,
        'jitter_ms': round(jitter, 2) if jitter is not None else None,
        'reachable': received > 0,
    }


class LiveMonitor:
    def __init__(self, interval_seconds: int = 10):
        self.interval = interval_seconds
        self.lock = threading.Lock()
        self.sampling_lock = threading.Lock()  # Never overlap automatic/manual batches.
        self.sampling = False
        self.stop_event = threading.Event()
        self.records = {key: deque(maxlen=45) for key, *_ in TARGETS}
        self.last_updated = None
        self.last_error = None
        self.thread = None

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, daemon=True, name='nmpas-icmp')
            self.thread.start()

    def stop(self):
        self.stop_event.set()

    def _collect(self):
        # Serialize foreground clicks and background sampling. If the automatic
        # collector is already measuring, a manual click waits and then makes
        # its *own* new batch instead of merely reloading cached values.
        with self.sampling_lock:
            with self.lock:
                self.sampling = True
            try:
                results = []
                for key, ip, _ in TARGETS:
                    if self.stop_event.is_set():
                        raise RuntimeError('Live collector stopped')
                    data = sample_target(ip)
                    data['timestamp'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
                    results.append((key, data))
                with self.lock:
                    for key, data in results:
                        self.records[key].append(data)
                    self.last_updated = datetime.now(timezone.utc).isoformat(timespec='seconds')
                    self.last_error = None
            except Exception:
                # ICMP may be unavailable/blocked: do not fabricate any values.
                with self.lock:
                    self.last_error = 'ICMP collector unavailable. Check the OS ping command.'
            finally:
                with self.lock:
                    self.sampling = False
            return self.snapshot()

    def measure_now(self):
        """Perform a fresh fixed-target ICMP batch when an authorized user asks."""
        return self._collect()

    def _run(self):
        while not self.stop_event.is_set():
            started = time.monotonic()
            self._collect()
            # 10 seconds is a target START-to-START cadence; a slow/blocked
            # Windows ping can extend it. Never start overlapping batches.
            self.stop_event.wait(max(0.05, self.interval - (time.monotonic() - started)))

    def snapshot(self):
        with self.lock:
            targets = []
            for key, ip, name in TARGETS:
                history = list(self.records[key])
                targets.append({
                    'id': key, 'address': ip, 'name': name,
                    'latest': history[-1] if history else None,
                    'history': history,
                })
            return {
                'source': 'server_laptop_icmp', 'interval_seconds': self.interval,
                'updated_at': self.last_updated, 'error': self.last_error,
                'sampling': self.sampling,
                'targets': targets,
                'limitations': 'ICMP to fixed public endpoints from the laptop; not throughput, router statistics, device traffic, or a phone ICMP test.',
            }
