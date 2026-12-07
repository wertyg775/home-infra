#!/usr/bin/env python3
"""Export AMD GPU sysfs metrics in Prometheus textfile collector format."""

import argparse
import os
import re
import sys
import time
from pathlib import Path

DRM_ROOT = Path("/sys/class/drm")
AMD_VENDOR_ID = "0x1002"
CARD_RE = re.compile(r"^card(\d+)$")


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def read_int(path: Path) -> int | None:
    val = read_text(path)
    if val is None:
        return None
    try:
        return int(val)
    except ValueError:
        return None


def pci_slot_name(device_dir: Path) -> str:
    uevent = read_text(device_dir / "uevent") or ""
    for line in uevent.splitlines():
        if line.startswith("PCI_SLOT_NAME="):
            return line.split("=", 1)[1].strip()
    return "unknown"


def discover_amd_gpus() -> list[tuple[str, Path, str]]:
    gpus: list[tuple[str, Path, str]] = []
    if not DRM_ROOT.is_dir():
        return gpus

    for entry in DRM_ROOT.iterdir():
        if not CARD_RE.match(entry.name):
            continue
        device_dir = entry / "device"
        if read_text(device_dir / "vendor") != AMD_VENDOR_ID:
            continue
        bdf = pci_slot_name(device_dir)
        gpus.append((entry.name, device_dir, bdf))

    # Sort by PCI BDF so gpu="0", "1", ... matches amd-smi ordering.
    gpus.sort(key=lambda item: (item[2], item[0]))
    return gpus


def find_hwmon_dir(device_dir: Path) -> Path | None:
    hwmon_root = device_dir / "hwmon"
    if not hwmon_root.is_dir():
        return None
    for child in sorted(hwmon_root.iterdir()):
        if child.is_dir() and child.name.startswith("hwmon"):
            return child
    return None


def escape_label(val: str) -> str:
    return val.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def format_labels(labels: dict[str, str]) -> str:
    parts = [f'{k}="{escape_label(v)}"' for k, v in labels.items()]
    return "{" + ",".join(parts) + "}"


def collect_metrics() -> str:
    gpus = discover_amd_gpus()
    sections: dict[str, tuple[str, list[str]]] = {
        "amd_gpu_utilization_percent": (
            "Current GPU engine busy percentage.",
            [],
        ),
        "amd_gpu_vram_used_bytes": (
            "Used GPU VRAM in bytes.",
            [],
        ),
        "amd_gpu_vram_total_bytes": (
            "Total GPU VRAM in bytes.",
            [],
        ),
        "amd_gpu_gtt_used_bytes": (
            "Used GPU GTT memory in bytes.",
            [],
        ),
        "amd_gpu_gtt_total_bytes": (
            "Total GPU GTT memory in bytes.",
            [],
        ),
        "amd_gpu_temperature_celsius": (
            "GPU temperature sensor reading in degrees Celsius.",
            [],
        ),
        "amd_gpu_power_watts": (
            "Current GPU power draw in watts.",
            [],
        ),
        "amd_gpu_power_cap_watts": (
            "Configured GPU power cap in watts.",
            [],
        ),
        "amd_gpu_clock_hz": (
            "Current GPU clock frequency in hertz.",
            [],
        ),
        "amd_gpu_fan_rpm": (
            "Current GPU fan speed in RPM.",
            [],
        ),
        "amd_gpu_fan_pwm_percent": (
            "Current GPU fan PWM duty cycle percentage.",
            [],
        ),
    }

    for idx, (card, device_dir, bdf) in enumerate(gpus):
        base = {"gpu": str(idx), "card": card, "pci_bdf": bdf}
        base_str = format_labels(base)

        busy = read_int(device_dir / "gpu_busy_percent")
        if busy is not None:
            sections["amd_gpu_utilization_percent"][1].append(
                f"amd_gpu_utilization_percent{base_str} {busy}"
            )

        for sysfs_name, metric_name in (
            ("mem_info_vram_used", "amd_gpu_vram_used_bytes"),
            ("mem_info_vram_total", "amd_gpu_vram_total_bytes"),
            ("mem_info_gtt_used", "amd_gpu_gtt_used_bytes"),
            ("mem_info_gtt_total", "amd_gpu_gtt_total_bytes"),
        ):
            val = read_int(device_dir / sysfs_name)
            if val is not None:
                sections[metric_name][1].append(f"{metric_name}{base_str} {val}")

        hwmon = find_hwmon_dir(device_dir)
        if hwmon is None:
            continue

        for temp_input in sorted(hwmon.glob("temp*_input")):
            raw = read_int(temp_input)
            if raw is None:
                continue
            prefix = temp_input.name[: -len("_input")]
            sensor = read_text(hwmon / f"{prefix}_label") or prefix
            lbl = format_labels({**base, "sensor": sensor})
            sections["amd_gpu_temperature_celsius"][1].append(
                f"amd_gpu_temperature_celsius{lbl} {raw / 1000.0:.3f}"
            )

        power_uw = read_int(hwmon / "power1_input")
        if power_uw is None:
            power_uw = read_int(hwmon / "power1_average")
        if power_uw is not None:
            sections["amd_gpu_power_watts"][1].append(
                f"amd_gpu_power_watts{base_str} {power_uw / 1_000_000.0:.3f}"
            )

        power_cap_uw = read_int(hwmon / "power1_cap")
        if power_cap_uw is not None:
            sections["amd_gpu_power_cap_watts"][1].append(
                f"amd_gpu_power_cap_watts{base_str} {power_cap_uw / 1_000_000.0:.3f}"
            )

        for freq_input in sorted(hwmon.glob("freq*_input")):
            raw = read_int(freq_input)
            if raw is None:
                continue
            prefix = freq_input.name[: -len("_input")]
            clock = read_text(hwmon / f"{prefix}_label") or prefix
            lbl = format_labels({**base, "clock": clock})
            sections["amd_gpu_clock_hz"][1].append(
                f"amd_gpu_clock_hz{lbl} {raw}"
            )

        fan_rpm = read_int(hwmon / "fan1_input")
        if fan_rpm is not None:
            sections["amd_gpu_fan_rpm"][1].append(
                f"amd_gpu_fan_rpm{base_str} {fan_rpm}"
            )

        pwm = read_int(hwmon / "pwm1")
        if pwm is not None:
            pct = max(0.0, min(100.0, (pwm / 255.0) * 100.0))
            sections["amd_gpu_fan_pwm_percent"][1].append(
                f"amd_gpu_fan_pwm_percent{base_str} {pct:.2f}"
            )

    lines: list[str] = []
    for metric_name, (help_text, samples) in sections.items():
        if not samples:
            continue
        lines.append(f"# HELP {metric_name} {help_text}")
        lines.append(f"# TYPE {metric_name} gauge")
        lines.extend(samples)

    lines.append(
        "# HELP amd_gpu_collector_timestamp_seconds Unix timestamp of the last AMD GPU sysfs collection."
    )
    lines.append("# TYPE amd_gpu_collector_timestamp_seconds gauge")
    lines.append(f"amd_gpu_collector_timestamp_seconds {time.time():.3f}")
    return "\n".join(lines) + "\n"


def write_atomic(output_path: Path, payload: str) -> None:
    tmp_path = output_path.with_name(f".{output_path.name}.tmp.{os.getpid()}")
    try:
        tmp_path.write_text(payload, encoding="utf-8")
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, output_path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--output", type=Path, help="Destination .prom file path")
    group.add_argument("--stdout", action="store_true", help="Print metrics to stdout")
    args = parser.parse_args()

    payload = collect_metrics()
    if args.stdout:
        sys.stdout.write(payload)
    else:
        write_atomic(args.output, payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
