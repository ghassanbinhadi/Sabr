"""Writes eval/questions.json: question, expected dataset, tool and measurement."""
import json
from pathlib import Path

M, I, S, T, L, E = "microcontrollers", "iot_devices", "sensor_failures", "temperature_log", "lab_equipment", "embedded_systems"
P, EX, V = "power_consumption_mw", "execution_time_ms", "response_time_ms"
Q = [
 ("Analyze the performance of different microcontrollers", M, "performance", None),
 ("How well does each MCU perform overall?", M, "performance", None),
 ("Give me an overview of the microcontroller results", M, "performance", None),
 ("Which microcontroller is the best?", M, "performance", None),
 ("Average execution time of each microcontroller", M, "aggregate", EX),
 ("Which MCU has the highest benchmark score?", M, "aggregate", "benchmark_score"),
 ("Compare the power consumption of these IoT devices", I, "aggregate", P),
 ("Which IoT device drains the most power?", I, "aggregate", P),
 ("Which gadget is the most energy hungry?", I, "aggregate", P),
 ("Average battery life per device", I, "aggregate", "battery_life_hours"),
 ("How long do the batteries last on each IoT node?", I, "aggregate", "battery_life_hours"),
 ("What is the mean voltage of the IoT devices?", I, "aggregate", "voltage_v"),
 ("Identify the sensors with the highest failure rates", S, "failure_rate", None),
 ("Which sensor is least reliable?", S, "failure_rate", None),
 ("Which sensors keep breaking?", S, "failure_rate", None),
 ("Show defect percentages for every sensor", S, "failure_rate", None),
 ("Top 3 sensors by failure rate", S, "failure_rate", None),
 ("Generate a graph showing temperature variations", T, "trend", "temperature_c"),
 ("Plot how the temperature changed over time", T, "trend", "temperature_c"),
 ("Show me the temperature history for each location", T, "trend", "temperature_c"),
 ("Did the server room get hotter?", T, "trend", "temperature_c"),
 ("Average temperature per location", T, "aggregate", "temperature_c"),
 ("Find unusual temperature readings", T, "anomalies", "temperature_c"),
 ("Are there any temperature spikes?", T, "anomalies", "temperature_c"),
 ("Detect outliers in the response time of the embedded systems", E, "anomalies", V),
 ("Find the laboratory equipment that requires maintenance", L, "maintenance", None),
 ("What lab instruments are overdue for service?", L, "maintenance", None),
 ("Which equipment needs calibration?", L, "maintenance", None),
 ("Is anything in the lab due for a check-up?", L, "maintenance", None),
 ("What should I repair this month?", L, "maintenance", None),
 ("Calculate the average response time of each embedded system", E, "aggregate", V),
 ("Which embedded system responds the fastest?", E, "aggregate", V),
 ("Mean latency per system", E, "aggregate", V),
 ("How quick is each embedded system on average?", E, "aggregate", V),
 ("Average CPU load of the embedded systems", E, "aggregate", "cpu_load_percent"),
 ("احسب متوسط زمن الاستجابة لكل نظام مدمج", E, "aggregate", V),
 ("قارن استهلاك الطاقة لأجهزة إنترنت الأشياء", I, "aggregate", P),
 ("ما هي الحساسات الأكثر في معدل الفشل", S, "failure_rate", None),
 ("ارسم تغير درجات الحرارة", T, "trend", "temperature_c"),
 ("ما هي المعدات التي تحتاج الى تصليح", L, "maintenance", None),
]
out = [{"question": q, "dataset": d, "tool": t, "metric": m} for q, d, t, m in Q]
(Path(__file__).parent / "questions.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
