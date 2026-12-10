#!/usr/bin/env python3
"""Charts for the five-run series. Reads results/ and writes docs/metrics/."""

import csv
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUT = ROOT / "docs" / "metrics"
TURKEY = timezone(timedelta(hours=3))
RUNS = ("paper", "score", "handoff", "onefile", "both")
LABELS = {
    "paper": "Hand-ins",
    "score": "Score checks",
    "handoff": "Handoff",
    "onefile": "One file",
    "both": "Both doors",
}
SERVICE_COLOR = {"exam-api": "#1f4e79", "result-api": "#c47b2b"}


def turkey(dt):
    return dt.astimezone(TURKEY)


def parse_utc(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def run_bounds():
    bounds = []
    current = None
    log = RESULTS / "series.log"
    if not log.exists():
        return bounds
    for line in log.read_text().splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        if parts[0] == "START" and parts[1] in RUNS:
            current = parts[1]
            start = parse_utc(parts[2])
        elif parts[0] == "END" and current == parts[1]:
            bounds.append((current, start, parse_utc(parts[2])))
            current = None
    return bounds


def style_time(ax, bounds):
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=TURKEY))
    ax.grid(True, axis="y", color="#e6e2da", linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ymin, ymax = ax.get_ylim()
    pad = (ymax - ymin) * 0.28 if ymax > ymin else 1
    ax.set_ylim(ymin, ymax + pad)
    for name, start, end in bounds:
        ax.axvspan(turkey(start), turkey(end), color="#f4f1ea", zorder=0)
        mid = turkey(start) + (turkey(end) - turkey(start)) / 2
        ax.text(
            mid,
            ymax + pad * 0.45,
            LABELS[name],
            ha="center",
            va="center",
            fontsize=8,
            color="#5c574e",
        )
    when = turkey(bounds[0][1]) if bounds else datetime.now(TURKEY)
    ax.set_xlabel(f"Turkey time, {when.strftime('%-d %B %Y')}")


def load_samples():
    rows = []
    path = RESULTS / "samples.tsv"
    if not path.exists():
        return rows
    with path.open() as handle:
        sample_rows = list(csv.DictReader(handle, delimiter="\t"))
    for row in sample_rows:
        pods = []
        for piece in row["pods"].split("|"):
            bits = piece.split()
            if len(bits) < 3:
                continue
            cpu = bits[-2]
            mem = bits[-1]
            if not cpu.endswith("m") or not mem.endswith("Mi"):
                continue
            pods.append((bits[0], int(cpu[:-1]), int(mem[:-2])))
        ready_text = row["ready"].strip()
        desired_text = row["desired"].strip()
        rows.append(
            {
                "t": parse_utc(row["time_utc"]),
                "service": row["service"],
                "ready": int(ready_text) if ready_text.isdigit() else 0,
                "desired": int(desired_text) if desired_text.isdigit() else 0,
                "pods": pods,
            }
        )
    return rows


def load_vm():
    rows = []
    path = RESULTS / "vm-samples.tsv"
    if not path.exists():
        return rows
    with path.open() as handle:
        vm_rows = list(csv.DictReader(handle, delimiter="\t"))
    for row in vm_rows:
        try:
            rows.append(
                {
                    "t": parse_utc(row["time_utc"]),
                    "cpu": float(row["cpu_pct"]),
                    "mem": float(row["mem_used_pct"]),
                    "mib": float(row["mem_used_mib"]),
                }
            )
        except ValueError:
            continue
    return rows


def save(fig, filename):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(OUT / filename, dpi=140, bbox_inches="tight")
    plt.close(fig)


def console_medians(run, needle):
    """Median so far, from the Locust console log. The log records milliseconds."""
    path = RESULTS / f"{run}.log"
    points = []
    stamp = None
    stamp_re = re.compile(r"\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
    if not path.exists():
        return points
    for line in path.read_text(errors="replace").splitlines():
        found = stamp_re.search(line)
        if found:
            stamp = datetime.strptime(found.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=TURKEY)
            continue
        if needle not in line or "|" not in line:
            continue
        pieces = [piece.strip() for piece in line.split("|")]
        if len(pieces) < 2:
            continue
        numbers = pieces[1].split()
        if len(numbers) < 4 or stamp is None:
            continue
        points.append((stamp, float(numbers[3]) / 1000))
    return points


def pod_series(samples):
    """Map pod name to (service, times, cpu values, memory values)."""
    times = sorted({row["t"] for row in samples})
    by_time = {}
    for row in samples:
        by_time.setdefault(row["t"], []).extend(
            (pod, cpu, mem, row["service"]) for pod, cpu, mem in row["pods"]
        )
    names = []
    for moment in times:
        for pod, _, _, _ in by_time.get(moment, []):
            if pod not in names:
                names.append(pod)
    series = {}
    for name in names:
        cpu_values = []
        mem_values = []
        service = "exam-api"
        for moment in times:
            found = next((item for item in by_time.get(moment, []) if item[0] == name), None)
            if found is None:
                cpu_values.append(float("nan"))
                mem_values.append(float("nan"))
            else:
                service = found[3]
                cpu_values.append(found[1])
                mem_values.append(found[2])
        series[name] = (service, [turkey(moment) for moment in times], cpu_values, mem_values)
    return series


def main():
    plt.rcParams.update(
        {
            "font.size": 11,
            "axes.titlesize": 13,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#c9c3b8",
        }
    )
    bounds = run_bounds()
    samples = load_samples()
    pods = pod_series(samples)

    fig, ax = plt.subplots(figsize=(11, 4.2))
    seen = set()
    for name, (service, times, cpu_values, _) in pods.items():
        label = service if service not in seen else None
        seen.add(service)
        ax.plot(times, cpu_values, color=SERVICE_COLOR[service], linewidth=1.3, label=label)
    ax.axhline(100, color="#1f6b4a", linestyle="--", linewidth=1, label="100m cap")
    ax.set_ylabel("CPU (millicores)")
    ax.set_title("CPU of each copy")
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    style_time(ax, bounds)
    save(fig, "gke-cpu.png")

    fig, ax = plt.subplots(figsize=(11, 4.2))
    seen = set()
    for name, (service, times, _, mem_values) in pods.items():
        label = service if service not in seen else None
        seen.add(service)
        ax.plot(times, mem_values, color=SERVICE_COLOR[service], linewidth=1.3, label=label)
    ax.axhline(256, color="#1f6b4a", linestyle="--", linewidth=1, label="256Mi cap")
    ax.set_ylabel("Memory (MiB)")
    ax.set_title("Memory of each copy")
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    style_time(ax, bounds)
    save(fig, "gke-memory.png")

    fig, ax = plt.subplots(figsize=(11, 4.2))
    for service, color in SERVICE_COLOR.items():
        rows = [row for row in samples if row["service"] == service]
        times = [turkey(row["t"]) for row in rows]
        ax.step(
            times,
            [row["ready"] for row in rows],
            where="post",
            color=color,
            linewidth=1.6,
            label=f"{service} ready",
        )
        ax.step(
            times,
            [row["desired"] for row in rows],
            where="post",
            color=color,
            linewidth=1.1,
            linestyle="--",
            label=f"{service} wanted",
        )
    ax.set_ylabel("Copies")
    ax.set_ylim(0, 4)
    ax.set_title("Copies of each service")
    ax.legend(frameon=False, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    style_time(ax, bounds)
    save(fig, "gke-replicas.png")

    vm = load_vm()
    vm_times = [turkey(row["t"]) for row in vm]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.plot(vm_times, [row["cpu"] for row in vm], color="#1f6b4a", linewidth=1.6)
    ax.set_ylabel("CPU (%)")
    ax.set_ylim(0, 50)
    ax.set_title("Database CPU, exam-db")
    style_time(ax, bounds)
    save(fig, "vm-cpu.png")

    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.plot(vm_times, [row["mem"] for row in vm], color="#1f6b4a", linewidth=1.6)
    ax.set_ylabel("Memory used (%)")
    ax.set_ylim(0, 100)
    ax.set_title("Database memory, exam-db")
    style_time(ax, bounds)
    save(fig, "vm-memory.png")

    fig, ax = plt.subplots(figsize=(11, 4.6))
    for needle, color, label in (
        ("score-wait", "#c47b2b", "Wait for the score file"),
        ("/attempts/{id}/submit", "#1f4e79", "Hand-in accepted"),
        ("/results/{id}", "#1f6b4a", "Score read"),
    ):
        xs = []
        ys = []
        for run in RUNS:
            series = console_medians(run, needle)
            if not series:
                continue
            if xs:
                xs.append(series[0][0])
                ys.append(float("nan"))
            for stamp, median in series:
                xs.append(stamp)
                ys.append(median)
        ax.plot(xs, ys, color=color, linewidth=1.3, label=label)
    ax.set_ylabel("Median so far (seconds)")
    ax.set_title("Hand-in time, score read, and score-file wait")
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    style_time(ax, bounds)
    save(fig, "score-wait.png")

    summary = OUT / "runs.csv"
    with summary.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["run", "name", "requests", "failures", "median_ms", "p95_ms", "requests_per_s"]
        )
        for run in RUNS:
            path = RESULTS / f"{run}_stats.csv"
            if not path.exists():
                continue
            with path.open() as stats:
                for row in csv.DictReader(stats):
                    writer.writerow(
                        [
                            run,
                            row["Name"] or "aggregated",
                            row["Request Count"],
                            row["Failure Count"],
                            row["Median Response Time"],
                            row["95%"],
                            row["Requests/s"],
                        ]
                    )
    print(f"wrote charts to {OUT}")


if __name__ == "__main__":
    main()
