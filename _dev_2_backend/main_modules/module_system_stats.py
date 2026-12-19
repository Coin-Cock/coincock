"""独立采样系统资源，供底栏展示近期负载。"""

import asyncio
import time

import psutil


class SystemStatsSampler:
    HALF_LIFE_SECONDS = 10.0
    MEMORY_CRITICAL_RATIO = 0.95

    def __init__(self):
        self._last_sample_at = None
        self._snapshot = {
            "cpu": None,
            "mem_used": None,
            "mem_total": None,
            "mem_critical": False,
        }

    def update(self, *, cpu, mem_used, mem_total, sampled_at):
        previous = self._snapshot
        if self._last_sample_at is None or mem_total != previous["mem_total"]:
            averaged_cpu = cpu
            averaged_memory = mem_used
        else:
            elapsed = max(0.0, sampled_at - self._last_sample_at)
            weight = 1.0 - 2.0 ** (-elapsed / self.HALF_LIFE_SECONDS)
            averaged_cpu = previous["cpu"] + weight * (cpu - previous["cpu"])
            averaged_memory = previous["mem_used"] + weight * (mem_used - previous["mem_used"])
        self._last_sample_at = sampled_at
        self._snapshot = {
            "cpu": averaged_cpu,
            "mem_used": averaged_memory,
            "mem_total": mem_total,
            "mem_critical": mem_used >= mem_total * self.MEMORY_CRITICAL_RATIO,
        }

    def snapshot(self):
        return dict(self._snapshot)


_sampler = SystemStatsSampler()


def get_snapshot():
    return _sampler.snapshot()


async def sample_loop():
    global _sampler
    _sampler = SystemStatsSampler()
    # 首次调用只建立 CPU 计时基准，不把无意义的首次零值计入平均。
    psutil.cpu_percent(interval=None)
    while True:
        await asyncio.sleep(1.0)
        cpu = psutil.cpu_percent(interval=None)
        memory = psutil.virtual_memory()
        _sampler.update(
            cpu=cpu,
            mem_used=memory.used,
            mem_total=memory.total,
            sampled_at=time.monotonic(),
        )
