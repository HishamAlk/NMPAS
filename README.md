<p align="center"><img src="web/icons/nmpas-192.png" width="110" alt="NMPAS logo"></p>
<h1 align="center">NMPAS</h1>
<p align="center"><strong>Network Monitoring and Performance Analysis System</strong></p>
<p align="center">Network monitoring · Machine learning · Explainable alerts · PWA</p>

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![ML](https://img.shields.io/badge/ML-scikit--learn-F7931E?logo=scikitlearn&logoColor=white) ![Database](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white) ![PWA](https://img.shields.io/badge/Web-PWA-5A0FC8)

## Overview
NMPAS is a team-developed King Saud University graduation project combining live connectivity checks with a controlled-environment machine-learning dashboard. It helps users inspect network performance records, classify abnormal conditions and understand the measured deviations behind alerts.

## Features
- Live host ICMP round-trip time, packet loss and reachability checks every 10 seconds.
- Browser-to-server response-time measurement.
- Interactive dashboards, alert evidence, persistent SQLite history and CSV import/export.
- Random Forest classification, Decision Tree and KNN comparisons, and Isolation Forest novelty scoring.
- Responsive PWA interface, configurable themes and Pingy, a contextual in-app guide.
- Local administration and restricted invitation-based exhibition mode.

## Architecture
```mermaid
flowchart LR
    A[Simulated or benchmark records] --> B[Preprocessing]
    B --> C[Random Forest classification]
    C --> D[Deviation evidence and alerts]
    D --> E[(SQLite history)]
    E --> F[Web dashboard]
    G[Host ICMP live checks] --> F
    H[Browser response timing] --> F
```
Live connectivity measurements are separate from the simulated and benchmark model-evaluation pipeline. No production SNMP polling or live-network classification accuracy is claimed.

## Evaluation
Stored held-out Random Forest results from the experiment artifacts:

| Dataset | Test records | Accuracy | Macro F1 | Abnormal recall |
|---|---:|---:|---:|---:|
| Custom synthetic scenarios | 840 | 99.64% | 99.64% | 99.86% |
| CICIDS2017 subset (Friday held out) | 11,881 | 80.94% | 80.34% | 62.72% |
| NSL-KDD (filtered test set) | 21,884 | 77.62% | 77.48% | 62.13% |

High synthetic accuracy does not establish real-network accuracy. The traffic benchmarks use a binary normal/abnormal task; neither is an unmodified full-dataset evaluation. See [User guide](docs/USER_GUIDE.md) for split design and provenance.

## Quick start
Install Python **3.12**. Extract the project to a writable directory.

- **Windows:** Double-click `start_windows.bat`.
- **Linux/macOS:** Run `bash start_linux_mac.sh`.

Open `http://127.0.0.1:8765` after startup. Select **Data sources → Run demonstration** to load synthetic readings. The live network page performs separate connectivity checks. The history database is created automatically. Stop with Ctrl+C.

See [User guide](docs/USER_GUIDE.md), [API reference](docs/API.md) and [Citations](docs/CITATIONS.md) for manual setup, training and reproduction.

## Project layout
| Path | Purpose |
|---|---|
| `nmpas/` | Backend, preprocessing, training and inference |
| `web/` | Dashboard, PWA and icons |
| `data/` | Synthetic and benchmark data, provenance |
| `models/` | Trained model bundles |
| `results/` | Recorded metrics and plots |
| `tests/` | Automated tests |
| `docs/` | Documentation and citations |

## Security and limitations
The laboratory server binds to loopback. Do not expose the local admin port to the internet. Exhibition invitations are bearer secrets; never commit a generated invite, private QR or local history. This academic prototype is not a production network management or intrusion detection system. Load only trusted model bundles.

## Team
College of Applied Computer Sciences, King Saud University.

- Hisham Mousa Alkathiri
- Ahmad Saleem Lubbad
- Yazeed Muter Alshammari
- Abdullah Khaled Alshathry
- Rakan Abdulaziz Almutairi

Supervisor: Awais Mahmood.

## Acknowledgements
See [Citations and dataset acknowledgements](docs/CITATIONS.md). Publication and licensing are subject to team, university and third-party dataset permissions. No open-source license has been granted in this staging copy.
