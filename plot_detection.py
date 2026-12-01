import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")

TEAL = "#1aa39a"
RED = "#c0392b"

matplotlib.rcParams.update({
    "figure.figsize": (10.24, 6.08),
    "figure.dpi": 100,
    "savefig.dpi": 100,
    "font.size": 15,
    "axes.labelsize": 15,
    "legend.fontsize": 14,
})


def style_ax(ax):
    ax.grid(True, axis="y", color="#dcdcdc", linewidth=0.9)
    ax.set_axisbelow(True)
    for sp in ax.spines.values():
        sp.set_color("#b4b4b4")
    ax.tick_params(colors="#333333")


def main():
    path = os.path.join(R, "detection.csv")
    if not os.path.exists(path):
        raise SystemExit(
            f"{path} is missing. Run eval_detection.py first, "
            "or pass --out to detector.py.")
    df = pd.read_csv(path)
    for c in ("threshold", "triggered", "detect_s", "mitigate_s", "verified"):
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    fp = df[df["label"].astype(str).str.startswith("fp")]
    sweep = df[~df["label"].astype(str).str.startswith("fp")].copy()

    agg = sweep.groupby("threshold").agg(
        detect_rate=("triggered", "mean"),
        mitigate_s=("mitigate_s", "mean"),
        verified=("verified", "mean"),
        runs=("triggered", "size"),
    ).reset_index().sort_values("threshold")

    ax = plt.figure().add_subplot(111)
    xs = list(range(len(agg)))
    for x, (_, row) in zip(xs, agg.iterrows()):
        if row["detect_rate"] >= 0.5:
            ax.bar(x, row["mitigate_s"], 0.6, color=TEAL)
        else:
            ax.scatter(x, 0.9, marker="x", color=RED, s=90, linewidths=2.5)
            ax.annotate("never\ntriggered", (x, 0.9), textcoords="offset points",
                        xytext=(0, 12), ha="center", color=RED, fontsize=12)
    ax.set_xticks(xs)
    ax.set_xticklabels([str(int(t)) for t in agg["threshold"]])
    ax.set_xlabel("Detection threshold (pkt/s)")
    ax.set_ylabel("Mean time to mitigation (s)")
    ax.set_ylim(bottom=0)
    style_ax(ax)
    plt.tight_layout()
    plt.savefig(os.path.join(R, "fig_detection.png"))
    print("wrote fig_detection.png\n")
    print(agg.to_string(index=False))

    if len(fp):
        print("\nFalse-positive control (legitimate burst, no attack):")
        print(fp[["label", "threshold", "triggered", "mitigate_s", "verified", "port"]].to_string(index=False))
        if (fp["triggered"] == 1).any():
            print(">> the detector triggered on legitimate traffic: a false positive, "
                  "because it keys on port packet rate, not Packet-In rate.")


if __name__ == "__main__":
    main()