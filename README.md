# SDN Controller Saturation Attacks (Group 2)

Implementation and analysis of a control-plane saturation attack (Packet-In
flooding) against a CPU-limited ONOS controller, with two countermeasures
(port blocking and meter-based rate limiting) and an autonomous detector that
applies a mitigation on its own.

Course: Security of Software Defined Networking.

## Research question

As the Packet-In flooding rate rises against a CPU-limited ONOS controller, at
what rate does the controller start to degrade, what breaks first (CPU, RAM,
control-plane responsiveness or the setup of new flows), and how do blocking and
rate limiting compare at reducing the impact without harming legitimate traffic?

## Technologies used

| Component | Version / setting |
|-----------|-------------------|
| Host OS | Ubuntu 24.04.3 LTS |
| Controller | ONOS 2.7 in Docker (rootless), capped to 1 CPU core / 2 GB RAM |
| Switch | Open vSwitch 3.3.9, OpenFlow 1.3 |
| Network emulation | Mininet 2.3.0 |
| Attack tool | Scapy 2.5.0 |
| Language | Python 3.12.3 (stdlib ONOS REST client, pandas + matplotlib for plots) |

The CPU cap is the key choice: on one core, ONOS saturates at a few hundred
packets per second, a rate a single Scapy script can reach.

## Topology

```
         ONOS (Docker, 1 CPU / 2 GB)
                |  OpenFlow 1.3 (tcp/6653)
             [ s1 ]  Open vSwitch
            /   |   \
         h1    h2    h3
      server  client  attacker
      (port1) (port2) (port3 = s1-eth3)
```

h1 is the server, h2 the legitimate client we measure (steady ping RTT and
loss), and h3 the attacker running the Scapy flood.

## Repository layout

| File | Role |
|------|------|
| `start_onos.sh` | Launch a CPU-limited ONOS in Docker, activate and verify `openflow` + `fwd`. |
| `topology.py` | Mininet network (h1/h2/h3 + s1), used for the live demo. |
| `flood.py` | Scapy attack: random source MAC/IP, one Packet-In per packet. Runs in h3. |
| `legit.py` | Victim workload in h2: steady ping RTT and loss. |
| `monitor.py` | Samples ONOS CPU, RAM and REST-API latency to CSV. |
| `block.py` | Countermeasure 1: DROP everything from the attacker's ingress port. |
| `ratelimit.py` | Countermeasure 2: cap the attacker's port to N pkt/s with an ONOS meter. |
| `detector.py` | Autonomous detector: watches per-port rates and triggers a mitigation by itself. |
| `onoslib.py` | Small ONOS REST helper (standard library only). |
| `run_experiment.py` | Main driver: waits for ONOS, then runs every scenario and repetition. |
| `run_newconn.py` | Measures new-flow setup time under attack and with each defense. |
| `eval_detection.py` | Sweeps detection thresholds and logs the detector's reaction time. |
| `plot.py` | Builds `summary.csv` and the attack/defense figures. |
| `plot_detection.py` | Turns `detection.csv` into the detection figure. |
| `results/` | Generated CSVs and figures from the reference run. |
| `requirements.txt` | Python dependencies for the driver and plotting. |

## Requirements

- Linux host with root access (Mininet needs it).
- Mininet 2.3+ and Open vSwitch (`mn`, `ovs-vsctl`).
- Docker.
- Python 3.9+ and the packages in `requirements.txt`.

```bash
sudo apt install mininet openvswitch-switch python3-pip
python3 -m pip install -r requirements.txt
```

## How to run everything

### 1. Start ONOS

```bash
./start_onos.sh
```

It starts a CPU/RAM-limited ONOS container, activates `openflow` and `fwd`,
waits for HTTP 200 on `/onos/v1/devices`, and checks both apps are `ACTIVE`.
Knobs: `CPU_LIMIT` (default 1.0), `MEM_LIMIT` (default 2g), `ONOS_APPS`.

### 2. Full experiment (the big test, about 20 minutes)

Runs baseline, then every attack rate with no defense, with blocking and with
rate limiting, three times each, plus two mid-attack transition runs.

```bash
sudo python3 run_experiment.py --rates 200,500,1000 --duration 40 --reps 3 --trans-rate 1000 --trans-delay 20
sudo chown -R $USER:$USER results      # the driver writes results/ as root
python3 plot.py                        # builds summary.csv and the figures
```

### 3. Smoke test (the small test, about 3 minutes)

Same chain end to end, but one short run, to check everything works.

```bash
sudo python3 run_experiment.py --rates 500 --duration 15 --reps 1 --trans-rate 500 --trans-delay 8
python3 plot.py
```

### 4. Autonomous detection

Sweeps thresholds against a fixed 500 pkt/s attack; each threshold is attacked
three times and the detector mitigates on its own.

```bash
sudo python3 eval_detection.py --rate 500 --defense ratelimit --thresholds 100,200,300,500,800 --reps 3
python3 plot_detection.py
```

### 5. New-flow setup time

Measures how long a brand new flow takes to install, at rest, under attack, and
with each defense. Deletes the client's flow and ARP entry before each probe so
every measurement pays the full Packet-In path.

```bash
sudo python3 run_newconn.py --rates 500,1000
```

### 6. Live demo (manual)

```bash
sudo python3 topology.py --controller 127.0.0.1
# in the Mininet CLI (run pingall twice; the first pays the reactive setup):
#   pingall
#   pingall
#   h2 python3 legit.py --server 10.0.0.1 --scenario demo &
#   h3 python3 flood.py --iface h3-eth0 --dst-ip 10.0.0.1 --rate 500 --duration 120 &
# in a side terminal, watch the CPU:
#   sudo python3 monitor.py --name onos --scenario demo
# then apply a defense (attacker is port 3):
#   python3 ratelimit.py --port 3 --rate 150 --install     # remove with --remove
#   python3 block.py --port 3 --install                    # remove with --remove
```

Teardown:

```bash
sudo mn -c
sudo docker rm -f onos
```

## Where the results are

Everything the scripts produce lands in `results/`:

| File | Content |
|------|---------|
| `results/onos.csv` | Per-sample controller CPU %, RAM, REST latency. |
| `results/legit.csv` | Per-sample legitimate ping RTT and loss. |
| `results/events.csv` | Time at which a defense was applied in the transition runs. |
| `results/detection.csv` | Per-threshold detector runs: triggered, detect/mitigate time, port, rate. |
| `results/newconn.csv` | New-flow setup time per probe, per scenario. |
| `results/summary.csv` | Per-scenario means (CPU, RAM, REST latency, RTT, loss). |
| `results/fig_*.png` | CPU curve and time series, defenses, REST latency, RTT, memory, transition, detection. |

The full written analysis, tables and interpretation are in the report
(`SDN_Report_Group2.docx`). The CSVs and figures in `results/` are the exact
data that report and the presentation use.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `*** Mininet must run as root` | Run the script with `sudo`. |
| `No OpenFlow device yet` | ONOS not ready, switch not connected, or `fwd` not `ACTIVE`. Re-run `./start_onos.sh`. |
| `could not get a meter id` | The switch does not support OF1.3 meters; use the OVS ingress-policing fallback. |
| 100% loss in `legit.csv` | Localised `ping` output; this version forces `LC_ALL=C`. |
| Hosts fail to ping after re-running the topology | Restart ONOS (`docker rm -f onos` then `./start_onos.sh`) to clear stale host entries. |

## Authors

Group 2, Security of SDN. Repository: https://github.com/teofoli-matteo/SDN_PROJECT