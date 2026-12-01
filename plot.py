import os, re
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")

NAVY = "#15466b"
ORANGE = "#e08214"
TEAL = "#1aa39a"
GRAY = "#8a8a8a"
DEF_COLOR = {"attack": NAVY, "block": ORANGE, "ratelimit": TEAL}
DEF_MARK = {"attack": "o", "block": "s", "ratelimit": "^"}
RATE_COLOR = {200: TEAL, 500: ORANGE, 1000: NAVY}

matplotlib.rcParams.update({
    "figure.figsize": (10.24, 6.08),
    "figure.dpi": 100,
    "savefig.dpi": 100,
    "font.size": 15,
    "axes.titlesize": 15,
    "axes.labelsize": 15,
    "legend.fontsize": 14,
    "lines.linewidth": 2.4,
    "lines.markersize": 8,
})


def style_ax(ax):
    ax.grid(True, color="#dcdcdc", linewidth=0.9)
    ax.set_axisbelow(True)
    for sp in ax.spines.values():
        sp.set_color("#b4b4b4")
    ax.tick_params(colors="#333333")


def parse(scn):
    m = re.match(r"(transblock|transratelimit|baseline|attack|block|ratelimit)(\d*)", str(scn))
    if not m:
        return ("other", 0)
    return (m.group(1), int(m.group(2)) if m.group(2) else 0)


def load():
    for name in ("onos.csv", "legit.csv"):
        if not os.path.exists(os.path.join(R, name)):
            raise SystemExit(
                f"Missing results/{name}. Run run_experiment.py before plot.py.")
    onos = pd.read_csv(os.path.join(R, "onos.csv"))
    legit = pd.read_csv(os.path.join(R, "legit.csv"))
    for c in ("cpu_pct", "mem_mb", "rest_ms", "elapsed"):
        if c in onos:
            onos[c] = pd.to_numeric(onos[c], errors="coerce")
    for c in ("steady_rtt_ms", "loss", "elapsed"):
        if c in legit:
            legit[c] = pd.to_numeric(legit[c], errors="coerce")
    onos[["kind", "rate"]] = onos["scenario"].apply(lambda s: pd.Series(parse(s)))
    legit[["kind", "rate"]] = legit["scenario"].apply(lambda s: pd.Series(parse(s)))
    return onos, legit


def save(fig_name):
    plt.tight_layout()
    plt.savefig(os.path.join(R, fig_name))
    plt.clf()
    print(f"  wrote {fig_name}")


def series_by_rate(df, kind, col):
    return df[df["kind"] == kind].groupby("rate")[col].mean().sort_index()


def timeline(df, mask):
    g = df[mask].copy()
    g["t"] = g["elapsed"].round(0)
    return g.groupby("t")["cpu_pct"].mean()


def main():
    onos, legit = load()

    o = onos.groupby("scenario").agg(
        cpu_pct=("cpu_pct", "mean"), mem_mb=("mem_mb", "mean"),
        rest_ms=("rest_ms", "mean")).round(1)
    l = legit.groupby("scenario").agg(
        steady_rtt_ms=("steady_rtt_ms", "mean"),
        loss_pct=("loss", lambda x: 100 * x.mean())).round(2)
    summary = o.join(l, how="outer")
    summary.to_csv(os.path.join(R, "summary.csv"))
    print(summary.to_string(), "\n")

    steady = onos[~onos["kind"].str.startswith("trans")]
    base = steady[steady["kind"] == "baseline"]["cpu_pct"].mean()

    ax = plt.figure().add_subplot(111)
    for kind, label in [("attack", "No defense"), ("block", "Blocking"),
                        ("ratelimit", "Rate limiting")]:
        s = series_by_rate(steady, kind, "cpu_pct")
        if not len(s):
            continue
        xs = [0] + list(s.index)
        ys = [base] + list(s.values)
        ax.plot(xs, ys, marker=DEF_MARK[kind], color=DEF_COLOR[kind], label=label)
    ax.set_xlabel("Attack rate (pkt/s)")
    ax.set_ylabel("ONOS CPU (% of one core)")
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False)
    style_ax(ax)
    save("fig_cpu_curve.png")

    atk = steady[steady["kind"] == "attack"]
    if len(atk):
        ax = plt.figure().add_subplot(111)
        for rate in sorted(atk["rate"].unique()):
            ts = timeline(atk, atk["rate"] == rate)
            ax.plot(ts.index, ts.values, color=RATE_COLOR.get(rate),
                    label=f"{rate} pkt/s")
        ax.set_xlabel("Time since attack start (s)")
        ax.set_ylabel("ONOS CPU (% of one core)")
        ax.set_ylim(bottom=0)
        ax.legend(title="Attack rate", frameon=False)
        style_ax(ax)
        save("fig_cpu_timeseries.png")

    rates = sorted(steady[steady["kind"] == "attack"]["rate"].unique())
    if rates:
        import numpy as np
        x = np.arange(len(rates)); w = 0.26
        ax = plt.figure().add_subplot(111)
        for i, (kind, label) in enumerate([("attack", "No defense"),
                                           ("block", "Blocking"),
                                           ("ratelimit", "Rate limiting")]):
            s = series_by_rate(steady, kind, "cpu_pct")
            vals = [s.get(r, 0) for r in rates]
            ax.bar(x + (i - 1) * w, vals, w, label=label, color=DEF_COLOR[kind])
        ax.set_xticks(x); ax.set_xticklabels([str(r) for r in rates])
        ax.set_xlabel("Attack rate (pkt/s)")
        ax.set_ylabel("ONOS CPU (% of one core)")
        ax.legend(frameon=False)
        style_ax(ax); ax.grid(axis="x", visible=False)
        save("fig_defense_bars.png")

        atk_s = series_by_rate(steady, "attack", "cpu_pct")
        ax = plt.figure().add_subplot(111)
        for i, (kind, label) in enumerate([("block", "Blocking"),
                                           ("ratelimit", "Rate limiting")]):
            s = series_by_rate(steady, kind, "cpu_pct")
            red = [100 * (atk_s.get(r, 0) - s.get(r, 0)) / atk_s.get(r, 1)
                   if atk_s.get(r, 0) else 0 for r in rates]
            ax.bar(x + (i - 0.5) * w, red, w, label=label,
                   color=(ORANGE if kind == "block" else TEAL))
        ax.set_xticks(x); ax.set_xticklabels([str(r) for r in rates])
        ax.set_xlabel("Attack rate (pkt/s)")
        ax.set_ylabel("CPU reduction vs no defense (%)")
        ax.legend(frameon=False)
        style_ax(ax); ax.grid(axis="x", visible=False)
        save("fig_defense_effectiveness.png")

    s = series_by_rate(steady, "attack", "rest_ms")
    if len(s) and s.notna().any():
        ax = plt.figure().add_subplot(111)
        ax.plot(s.index, s.values, "o-", color=NAVY)
        ax.set_xlabel("Attack rate (pkt/s)")
        ax.set_ylabel("REST API latency (ms)")
        ax.set_ylim(bottom=0)
        style_ax(ax)
        save("fig_rest_latency.png")

    ls = legit[~legit["kind"].str.startswith("trans")]
    s = series_by_rate(ls, "attack", "steady_rtt_ms")
    if len(s) and s.notna().any():
        ax = plt.figure().add_subplot(111)
        ax.plot(s.index, s.values, "o-", color=TEAL)
        ax.set_xlabel("Attack rate (pkt/s)")
        ax.set_ylabel("Legit ping RTT (ms)")
        ax.set_ylim(bottom=0)
        style_ax(ax)
        save("fig_ping_health.png")

    s = series_by_rate(steady, "attack", "mem_mb")
    if len(s) and s.notna().any():
        ax = plt.figure().add_subplot(111)
        ax.plot(s.index, s.values, "o-", color=ORANGE)
        ax.set_xlabel("Attack rate (pkt/s)")
        ax.set_ylabel("ONOS memory (MB)")
        ax.set_ylim(bottom=0)
        style_ax(ax)
        save("fig_memory.png")

    trans = onos[onos["kind"].str.startswith("trans")]
    if len(trans):
        events = {}
        ev_path = os.path.join(R, "events.csv")
        if os.path.exists(ev_path):
            for _, row in pd.read_csv(ev_path).iterrows():
                events[row["scenario"]] = row["applied_elapsed"]
        label_of = {"transblock1000": "Blocking applied at 20 s",
                    "transratelimit1000": "Rate limiting applied at 20 s"}
        color_of = {"transblock1000": ORANGE, "transratelimit1000": TEAL}
        ax = plt.figure().add_subplot(111)
        for scn in sorted(trans["scenario"].unique()):
            ts = timeline(trans, trans["scenario"] == scn)
            col = color_of.get(scn, NAVY)
            ax.plot(ts.index, ts.values, color=col, label=label_of.get(scn, str(scn)))
            if scn in events:
                ax.axvline(events[scn], ls="--", color=col, alpha=.6)
        ax.set_xlabel("Time since attack start (s)")
        ax.set_ylabel("ONOS CPU (% of one core)")
        ax.set_ylim(bottom=0)
        ax.legend(frameon=False)
        style_ax(ax)
        save("fig_transition.png")

    print("\nAll figures written to results/.")


if __name__ == "__main__":
    main()