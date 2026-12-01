import argparse, time
from onoslib import Onos

APP = "org.saturation.block"
PRIORITY = 60000


def flow_body(device_id, port):
    return {
        "priority": PRIORITY, "isPermanent": True, "deviceId": device_id,
        "treatment": {"instructions": []},
        "selector": {"criteria": [{"type": "IN_PORT", "port": int(port)}]},
    }


def _wait_added(o, dev, app, tries=60, delay=0.5):
    for _ in range(tries):
        for f in o.get(f"/flows/{dev}").get("flows", []):
            if f.get("appId") == app and f.get("state") == "ADDED":
                return True
        time.sleep(delay)
    return False


def install(o, dev, port):
    o.post(f"/flows/{dev}?appId={APP}", flow_body(dev, port))
    if _wait_added(o, dev, APP):
        print(f"[block] DROP rule ADDED on {dev} in_port={port}")
        return
    raise SystemExit("[block] rule never reached ADDED state on the switch")


def remove(o, dev):
    n = 0
    for f in o.get(f"/flows/{dev}").get("flows", []):
        if f.get("appId") == APP:
            o.delete(f"/flows/{dev}/{f['id']}")
            n += 1
    print(f"[block] removed {n} rules")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1", help="ONOS REST host")
    ap.add_argument("--port", type=int, required=True, help="attacker SWITCH port")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--remove", action="store_true")
    a = ap.parse_args()

    o = Onos(host=a.host)
    dev = o.first_device()

    if a.remove:
        remove(o, dev); return
    if a.install:
        install(o, dev, a.port); return


if __name__ == '__main__':
    main()