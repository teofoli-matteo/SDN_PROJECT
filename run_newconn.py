import argparse, csv, os, sys, time, subprocess
from mininet.log import setLogLevel

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_experiment import (build, attacker_port, wait_for_control_plane,
                            wait_for_rest_stable, wait_for_onos_idle,
                            apply_defense, clean_defenses, RESULTS, PY)
from onoslib import Onos

SERVER = "10.0.0.1"
FWD_APP = "org.onosproject.fwd"


def purge_pair_flows(o, dev, h2_mac):
    n = 0
    for f in o.get(f"/flows/{dev}").get("flows", []):
        if f.get("appId") != FWD_APP:
            continue
        for c in f.get("selector", {}).get("criteria", []):
            if c.get("type", "").startswith("ETH_") and str(c.get("mac", "")).lower() == h2_mac:
                try:
                    o.delete(f"/flows/{dev}/{f['id']}")
                    n += 1
                except Exception:
                    pass
                break
    return n


def probe_once(h2, o, dev, h2_mac, timeout=2):
    purge_pair_flows(o, dev, h2_mac)      
    h2.cmd("ip neigh flush all")          
    t0 = time.monotonic()
    out = h2.cmd(f"LC_ALL=C ping -c1 -W{timeout} {SERVER}")
    dt = (time.monotonic() - t0) * 1000.0
    ok = ("time=" in out) or ("1 received" in out) or ("1 packets received" in out)
    return (round(dt, 1) if ok else float(timeout * 1000), 1 if ok else 0)


def run_scenario(h2, h3, s1, ctrl, o, dev, h2_mac, name, rate, defense,
                 duration, interval, writer):
    print(f"\n=== {name} (rate={rate}, defense={defense}) ===")
    wait_for_onos_idle("onos", threshold=12.0, timeout=120)
    port = attacker_port(h3, s1)
    if defense != "none":
        apply_defense(ctrl, port, defense, rate)
    atk = None
    flog = None
    if rate > 0:
        flog = open(f"{RESULTS}/flood_newconn_{name}.log", "w")
        atk = h3.popen([PY, f"{HERE}/flood.py", "--iface", h3.defaultIntf().name,
                        "--dst-ip", SERVER, "--rate", str(rate),
                        "--duration", str(duration + 10)],
                       stdout=flog, stderr=subprocess.STDOUT)
        time.sleep(2) 
    vals = []
    start = time.monotonic()
    try:
        while time.monotonic() - start < duration:
            ms, ok = probe_once(h2, o, dev, h2_mac)
            elapsed = round(time.monotonic() - start, 1)
            writer.writerow([f"{time.time():.1f}", name, rate, defense, elapsed, ms, ok])
            vals.append((ms, ok))
            print(f"[newconn] t={elapsed:5.1f}s  setup {ms:7.1f} ms  {'ok' if ok else 'TIMEOUT'}")
            time.sleep(interval)
    finally:
        if atk is not None:
            atk.terminate()
            try: atk.wait(timeout=5)
            except Exception: atk.kill()
        if flog is not None:
            flog.close()
        if defense != "none":
            clean_defenses(ctrl, port)
    oks = [m for m, k in vals if k]
    nfail = sum(1 for _, k in vals if not k)
    mean = sum(oks) / len(oks) if oks else float("nan")
    print(f"[newconn] {name}: mean(ok) {mean:.1f} ms over {len(oks)} probes, "
          f"{nfail} timeouts / {len(vals)}")
    return name, rate, defense, mean, len(oks), nfail, len(vals)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--controller", default="127.0.0.1")
    ap.add_argument("--of-port", type=int, default=6653)
    ap.add_argument("--rates", default="500,1000")
    ap.add_argument("--duration", type=int, default=18, help="probe seconds per scenario")
    ap.add_argument("--interval", type=float, default=1.5)
    a = ap.parse_args()
    rates = [int(x) for x in a.rates.split(",") if x.strip()]
    setLogLevel("warning")

    os.makedirs(RESULTS, exist_ok=True)
    wait_for_control_plane(a.controller)
    net, h2, h3, s1 = build(a.controller, a.of_port)
    o = Onos(host=a.controller)
    dev = o.first_device()
    h2_mac = h2.MAC().lower()
    try:
        wait_for_rest_stable(a.controller)
        h2.cmd(f"ping -c2 -W1 {SERVER}")   
        h3.cmd(f"ping -c2 -W1 {SERVER}")
        f = open(f"{RESULTS}/newconn.csv", "w", newline="")
        w = csv.writer(f)
        w.writerow(["ts", "scenario", "rate", "defense", "elapsed", "newconn_ms", "ok"])
        summary = []
        summary.append(run_scenario(h2, h3, s1, a.controller, o, dev, h2_mac,
                                    "baseline", 0, "none", a.duration, a.interval, w))
        for r in rates:
            for defense in ("none", "block", "ratelimit"):
                tag = {"none": f"attack{r}", "block": f"block{r}", "ratelimit": f"ratelimit{r}"}[defense]
                summary.append(run_scenario(h2, h3, s1, a.controller, o, dev, h2_mac,
                                            tag, r, defense, a.duration, a.interval, w))
        f.close()
        print("\n==== NEW-CONNECTION SETUP TIME (full flow re-install) ====")
        print(f"{'scenario':16} {'mean ms':>9} {'ok':>4} {'timeouts':>9}")
        for name, rate, defense, mean, nok, nfail, ntot in summary:
            print(f"{name:16} {mean:9.1f} {nok:4d} {nfail:9d}")
        print(f"\n-> {RESULTS}/newconn.csv")
    finally:
        net.stop()


if __name__ == "__main__":
    main()