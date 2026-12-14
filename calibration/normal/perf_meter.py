"""Diagnostic timing lives outside the control path and the input stream."""

from array import array
from time import perf_counter_ns, process_time_ns


class Profile:
    def __init__(self):
        self.since = perf_counter_ns()
        self.cpu = process_time_ns()
        self.rpc = array("Q")
        self.save_ns = 0
        self.control_ns = 0

    def seal(self):
        elapsed = perf_counter_ns() - self.since
        cpu = process_time_ns() - self.cpu
        n = len(self.rpc)
        parts = sorted(self.rpc)
        call = sum(self.rpc)

        def pct(f):
            return parts[round((n - 1) * f)] * 1e-6 if n else None

        # Descriptive only. Shared work with rendering/sensors may affect
        # latency, so phase correlation is not a cost attribution.
        phases = {}
        for gap in (4, 12, 60):
            samples = self.rpc[gap - 1 :: gap]
            if len(samples) > 0:
                phases[str(gap)] = dict(
                    n=len(samples),
                    mean_ms=(sum(samples) / len(samples)) * 1e-6,
                    other_ms=(call - sum(samples)) / max(1, n - len(samples)) * 1e-6,
                )
        return dict(
            cadence=phases,
            ticks=n,
            wall_s=elapsed * 1e-9,
            cpu_s=cpu * 1e-9,
            hz=n * 1e9 / max(1, elapsed),
            step_wall_s=call * 1e-9,
            step_fraction=call / max(1, elapsed),
            step_p50_ms=pct(0.5),
            step_p95_ms=pct(0.95),
            step_p99_ms=pct(0.99),
            python_select_and_account_s=self.control_ns * 1e-9,
            serialize_compress_and_monitor_s=self.save_ns * 1e-9,
            note="Campaign after reset only. Step includes local IPC, engine, sensors and JSON read. CPU time is Python driver only. No simulator benchmark.",
        )
