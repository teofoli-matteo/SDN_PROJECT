# SDN Controller Saturation Attacks (Group 2)

Implementation and analysis of a control-plane saturation attack (Packet-In
flooding) against a CPU-limited ONOS controller, with two countermeasures
(port blocking and meter-based rate limiting) and an autonomous detector that
applies a mitigation on its own.


## Technologies used

| Component | Version / setting |
|-----------|-------------------|
| Host OS | Ubuntu 24.04 (WSL2) |
| Controller | ONOS 2.7 in Docker (rootless), capped to 1 CPU core / 2 GB RAM |
| Switch | Open vSwitch 3.3.9, OpenFlow 1.3 |
| Network emulation | Mininet 2.3.0 |
| Attack tool | Scapy 2.5.0 |
| Language | Python 3.12.3 (stdlib ONOS REST client, pandas + matplotlib for plots) |

The CPU cap is the key choice: on one core, ONOS saturates at a few hundred
packets per second, a rate a single Scapy script can reach.

## Requirements

- Linux host with root access (Mininet needs it).
- Mininet 2.3+ and Open vSwitch (`mn`, `ovs-vsctl`).
- Docker.
- Python 3.9+ and the packages in `requirements.txt`.

```bash
sudo apt install mininet openvswitch-switch python3-pip
python3 -m pip install -r requirements.txt
```

## Reproducing the results in the report

These are the exact commands we ran to produce every table and figure in the
report. Start ONOS once, then run the three measurement steps. Each writes its
CSVs and figures to `results/`.

### 0. Start ONOS

```bash
./start_onos.sh
```

It starts a CPU/RAM-limited ONOS container (1 core, 2 GB), activates `openflow`
and `fwd`, waits for HTTP 200 on `/onos/v1/devices`, and checks both apps are
`ACTIVE`.

### 1. Full attack and defense sweep (about 20 minutes)

Produces **Table 2** and **Figures 2, 3, 4 and 5**.

```bash
sudo python3 run_experiment.py --rates 200,500,1000 --duration 40 --reps 3 --trans-rate 1000 --trans-delay 20
sudo chown -R $USER:$USER results      
python3 plot.py                        
```

### 2. New-flow setup time

Produces **Table 3** (`results/newconn.csv`).

```bash
sudo python3 run_newconn.py --rates 500,1000
```

### 3. Autonomous detection sweep

Produces **Table 4** and **Figure 6**.

```bash
sudo python3 eval_detection.py --rate 500 --defense ratelimit --thresholds 100,200,300,500,800 --reps 3
python3 plot_detection.py              
```


## Where the results are

Everything the scripts produce lands in `results/`:

| File | Content | Used for |
|------|---------|----------|
| `results/summary.csv` | Per-scenario means (CPU, RAM, REST latency, RTT, loss) | Table 2 |
| `results/onos.csv` | Per-sample controller CPU, RAM, REST latency | Figures 2, 3 |
| `results/legit.csv` | Per-sample legitimate ping RTT and loss | Table 2 |
| `results/events.csv` | Time a defense was applied in the transition runs | Figure 5 |
| `results/newconn.csv` | New-flow setup time per probe, per scenario | Table 3 |
| `results/detection.csv` | Per-threshold detector runs (triggered, times, verified) | Table 4 |
| `results/fig_*.png` | CPU curve and time series, defenses, transition, detection | Figures 2 to 6 |


## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `*** Mininet must run as root` | Run the script with `sudo`. |
| `No OpenFlow device yet` | ONOS not ready, switch not connected, or `fwd` not `ACTIVE`. Re-run `./start_onos.sh`. |
| `could not get a meter id` | The switch does not support OF1.3 meters; use the OVS ingress-policing fallback. |
| 100% loss in `legit.csv` | Localised `ping` output; this version forces `LC_ALL=C`. |
| Hosts fail to ping after re-running the topology | Restart ONOS (`docker rm -f onos` then `./start_onos.sh`) to clear stale host entries. |

## Repo
https://github.com/teofoli-matteo/SDN_PROJECT