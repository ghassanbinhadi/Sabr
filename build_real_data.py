"""Rebuilds the REAL datasets in data/ from public sources.
usage: python build_real_data.py SUMMARY.csv MACHINE_TEMP.csv OFFICE_TEMP.csv
  SUMMARY      https://github.com/mlcommons/tiny_results_v1.2  summary.csv            (Apache 2.0)
  *_TEMP       https://github.com/numenta/NAB  data/realKnownCause/*_system_failure.csv (see its LICENSE)
"""
import sys
from pathlib import Path
import pandas as pd

OUT = Path(__file__).parent / "data"
summary = pd.read_csv(sys.argv[1])
boards = summary[summary.BoardName.isin(["NUCLEO-H7A3ZI-Q", "NUCLEO-L4R5ZI", "NUCLEO-U575ZI-Q", "EK-RA8D1"])
                 & summary.Organization.isin(["STMicroelectronics", "Renesas"])].copy()
tasks = {"ad": "anomaly detection", "ic": "image classification", "kws": "keyword spotting", "vww": "visual wake words"}
table = pd.DataFrame({
    "microcontroller": boards.BoardName,
    "task": boards.Model.map(tasks),
    "clock_speed_mhz": boards.HostProcessorFrequency.str.extract(r"([\d.]+)")[0].astype(float),
    "latency_ms": (1000 / boards.Result).round(3),
    "throughput_inf_per_s": boards.Result,
    "energy_uj_per_inference": boards.Power.where(boards.HasPower),
}).sort_values(["microcontroller", "task"])
assert len(table) == 16, len(table)
table.to_csv(OUT / "microcontrollers.csv", index=False)
table[["microcontroller", "task", "latency_ms"]].rename(
    columns={"microcontroller": "system", "latency_ms": "response_time_ms"}).to_csv(OUT / "embedded_systems.csv", index=False)

parts = []
for path, place in [(sys.argv[2], "Industrial machine"), (sys.argv[3], "Office")]:
    frame = pd.read_csv(path, parse_dates=["timestamp"])
    hourly = frame.set_index("timestamp")["value"].resample("1h").mean().dropna().round(2)
    parts.append(pd.DataFrame({"timestamp": hourly.index, "location": place, "temperature": hourly.values}))
pd.concat(parts).to_csv(OUT / "temperature_log.csv", index=False)
