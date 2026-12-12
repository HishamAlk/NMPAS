# NMPAS

Network Monitoring and Performance Analysis System. A working, local web application implementing the controlled-environment scope of NMPAS V28. It includes three separate trained Random Forest pipelines, Decision Tree and KNN comparisons, a normal-only Isolation Forest comparison, structured alerts, SQLite history, CSV ingestion/export, and a browser dashboard. All dashboard assets work offline after Python dependencies are installed.

## Start on Windows

1. Install **Python 3.12**, including the Python launcher.
2. Extract the entire ZIP into a folder. Do not run files from inside the ZIP viewer.
3. Open the extracted NMPAS folder in a location you can write to. Double-click `start_windows.bat`. The first start installs the pinned dependencies and needs internet access.
4. Open **http://127.0.0.1:8765** in a browser. Keep the terminal open.
5. Select **Data sources → Run demonstration**. The default performance readings are explicitly synthetic.
6. Select CICIDS2017 or NSL-KDD at the top to inspect their real benchmark models and stored evaluations.

On Linux/macOS, with Python 3.12 installed, run `bash start_linux_mac.sh`.

For a successful first run, wait for the terminal to show "NMPAS running", then open the address above. After Run demonstration, open Network overview to see the records. Stop the server with Ctrl+C. The models and demo data are included. No training or dataset download is required.

If Windows cannot find the Python launcher, install Python 3.12 with the launcher or use the manual Windows steps below with a working Python 3.12 interpreter. Run these commands inside the extracted NMPAS folder. Verify that the first command prints 3.12.x.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m nmpas.server
```

Manual setup on Linux/macOS (from the extracted NMPAS folder):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m nmpas.server
```

Use `python -m nmpas.server --port 8766` if the default port is occupied. Open the matching port in your browser. If also using exhibition mode, leave 8766 free for that mode. The server binds only to 127.0.0.1. It is a laboratory server, not an internet deployment. No login service, email delivery, SNMP credentials or production network probing is included.

## Optional live and exhibition views

Live Network Monitoring uses the host computer's ping command. Live external readings depend on network access and ICMP availability. Run demonstration uses bundled data independently of these readings. For a Windows exhibition, start start_exhibit_windows.bat and use the presenter link printed in its terminal. Regular local use only needs start_windows.bat. A public exhibition link additionally requires a configured Tailscale Funnel and a QR invitation for the presenting computer.

## Included datasets and honesty of results

- **Custom performance:** 4,200 simulated records, seven balanced scenarios, 140 independent episodes. The train/validation/test split is by episode, stratified by scenario (2,520/840/840 records). `demo.csv` uses an independent random seed and is not the test set. This is not a real SNMP or ICMP capture.
- **CICIDS2017:** a real-data, three-capture subset of Tuesday, Wednesday and Friday DDoS, capped at 6,000 rows per original class per file with seed 42. Friday is a held-out capture. Full source capture files are downloadable, but omitted from the compact submission archive. The exact prepared subset, file hashes, original counts and sampling policy are included. This is **not full-dataset evaluation**. The public mirror has not been cryptographically verified against an original publisher checksum.
- **NSL-KDD:** original-format KDDTrain+ and KDDTest+ from a public mirror. Training source cleaning, a validation split, and removal of feature-identical train/test overlaps are recorded. Consequently the final test count differs from the unmodified official test set. Do not call this an unmodified official benchmark score.
- CICIDS2017 and NSL-KDD classify **Normal vs Abnormal Traffic**, not latency/congestion labels. Direct RTT, loss, jitter and reachability are only available in the custom performance track.
- Random Forest is deployed per the design, even if another model has a better held-out score. Model selection uses validation data. No hyperparameter search on the test set is performed.
- Results are actual completed runs. High synthetic accuracy is not evidence of real-network accuracy. There is no demonstrated future-outage prediction, universal false-positive reduction, or production scalability claim.

## Reproduce training

Run commands from this folder with the virtual environment activated. Included models use the pinned scikit-learn version; retrain after changing dependency versions.

```bash
python -m nmpas.simulate
python -m nmpas.train custom --path data/custom/performance.csv
python -m nmpas.train nsl_kdd --path data/raw/nsl_kdd/KDDTrain+.txt --test-path data/raw/nsl_kdd/KDDTest+.txt
python -m nmpas.train cicids2017 --path data/cicids2017_subset.csv.gz --test-file Friday
python -m unittest discover -s tests -v
```

Downloading the selected source captures again is optional and requires several hundred MB:

```bash
python -m nmpas.download cicids2017
python -m nmpas.download nsl_kdd
```

The download command will reuse existing source files. A new mirror version could differ; compare the included provenance hashes before comparing new results. To use all CIC CSVs, put them in a directory and pass that directory to training, with `--test-file` naming the intended held-out capture(s). Do not mix test captures back into training.

The `experiments.ipynb` notebook provides the same workflow for a notebook environment (Jupyter installation is optional).

## Demonstration stream

With the dashboard server running, open another terminal in the same environment:

```bash
python -m nmpas.replay --interval 1 --cycles 1
```

Enable **Auto 5s** in the dashboard. The stream inserts a synthetic sample per second into SQLite; its displayed timestamps are replay timestamps. Ctrl+C stops replay. No network devices are contacted.

## Upload contract

Performance CSV headers:

```text
timestamp,device_id,round_trip_time_ms,packet_loss_rate_percent,jitter_average_ms,interface_utilization_percent,bytes_per_second,response_time_ms,device_reachability_status,throughput_mbps,packets_per_second
```

The nine metric columns are mandatory. `timestamp`, `device_id` and `label` are optional for prediction. `episode_id` and `label` are required for custom training. Reachability accepts 0/1 or Reachable/Unreachable. Missing timing values on unreachable devices are preserved and imputed inside the fitted pipeline. Percentages must be 0–100. Infinity and negative custom measurements are rejected. A missing measurement is not interpreted as a physical zero. Throughput is Mbps; bytes/s × 8 / 1,000,000 converts to Mbps. Utilization needs known interface capacity and must not be inferred from flow rate alone.

NSL-KDD upload: original 43-field TXT/CSV, no header. CIC upload: original machine-learning CSV headers; nonnumeric/invalid numeric cells are treated as missing. Neither upload path accepts model/pickle files. Limit: 25 MB and 20,000 records per request; training is a CLI operation.

## Alerts and evidence

Every non-Normal Random Forest prediction creates an alert. Device Unavailable is critical; other abnormal classes are warnings. The alert shows device, timestamp, predicted class, probability estimate and up to four deviations from the training normal 5th–95th percentile ranges. These ranges are contextual evidence, **not SHAP or proof of causation**. Global impurity feature importance is displayed separately. Isolation Forest novelty scores are stored with the prediction payload but do not override Random Forest labels. Acknowledgement persists across restarts. Repeated replays create additional records; this version has no incident deduplication/cooldown.

The mean latency KPI omits missing measurements; reachability uses the latest record for each displayed device. A filtered/history-limited view is not a whole-network availability SLA. The dashboard shows the latest 500 records, and export includes up to the latest 20,000.

## Project layout

- `nmpas/`: schemas, simulation, dataset adapters, training, inference, web API, stream replay.
- `web/`: self-contained HTML/CSS/JavaScript dashboard.
- `models/`: three trusted, trained Random Forest bundles with their fitted preprocessing and Isolation Forest models.
- `data/`: prepared CIC subset, NSL source files, synthetic CSVs and source manifests.
- `results/`: exact model metrics, confusion matrices, feature importance, predictions and test log.
- `tests/`: automated data, service and API tests.
- `docs/`: API reference and citations.

The local database `data/history.sqlite3` is created automatically on first launch. Previous user records are not distributed.

## Academic use

Review the implementation, reproduce its experiments and understand its limitations before submitting. Follow your university's policy on AI-assisted code and writing. Do not copy an originality declaration, supervisor signature or Turnitin score without verification. The included implementation report is a companion to the supplied design report, not a fabricated signed certificate.

## Clear saved history
In Data sources, select **Clear all stored records** and accept the confirmation. This permanently removes saved predictions, alerts and acknowledgements from all datasets. It preserves source datasets, trained models and evaluation results. Cancel leaves history unchanged. Export needed history before clearing.
