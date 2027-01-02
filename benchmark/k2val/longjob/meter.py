"""What the long job costs the host (design/71): load, free disk and the size of the providers'
databases. It reads, and changes nothing."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from benchmark.valfed import valfed

# In a container of the validation federation. Their owner is another user, so the host's own `du`
# does not get in: ONE read-only `docker exec <container> du` for each, and nothing else in them.
IN_CONTAINER = {
    "databases": "/volumes/persistence/opt/couchbase/var/lib/couchbase/data",
    "database logs": "/volumes/persistence/opt/couchbase/var/lib/couchbase/logs",
    "logs": "/volumes/persistence/var/log",
    "storage": "/volumes/storage",
}
DU_TIMEOUT_S = 120.0


@dataclass(frozen=True)
class Limits:
    """When a run stops by itself."""

    load5: float = 17.0
    free_mb: int = 7700  # on the federation's disk
    records_free_mb: int = 6000  # on the disk of the records
    tokens: int = 60_000_000
    failures: int = 6  # calls in a row that the provider did not answer


def free_mb(path: Path) -> int:
    return shutil.disk_usage(path).free // 2**20


def load() -> tuple[float, float]:
    one, five, _ = os.getloadavg()
    return round(one, 2), round(five, 2)


@dataclass
class Meter:
    """`home`: the validation federation's home (its disk is the one that counts); `records`: where
    the run writes."""

    home: Path
    records: Path
    limits: Limits = Limits()
    sites: tuple[str, ...] = ()  # whose databases are measured

    def sample(self, *, databases: bool = False) -> dict[str, Any]:
        one, five = load()
        out: dict[str, Any] = {
            "load1": one,
            "load5": five,
            "free_mb": free_mb(self.home),
            "records_free_mb": free_mb(self.records),
        }
        if databases:
            out["databases_mb"] = self.databases()
        return out

    def databases(self) -> dict[str, dict[str, float] | None]:
        """Megabytes on disk, by site and what they are; None: a container that did not answer."""
        if not self.sites:
            return {}
        try:
            ours = {service: cid for cid, service in valfed.containers()}
        except (valfed.ValfedError, subprocess.SubprocessError, OSError):
            ours = {}
        return {site: _sizes(ours[site]) if site in ours else None for site in self.sites}

    def up_since(self) -> dict[str, str]:
        """When each container was started: another time later means that it was started again."""
        ours = valfed.containers() if self.sites else []
        return {s: valfed.inspect(c)["State"]["StartedAt"] for c, s in ours if s in self.sites}

    def busy(self, sample: dict[str, Any]) -> bool:
        return sample["load5"] >= self.limits.load5

    def stop(self, sample: dict[str, Any], tokens: int, failures: int, *, load: bool = True) -> str:
        """Why the run has to stop now, or "". `load=False`: it waits for the load instead."""
        limits = self.limits
        if load and self.busy(sample):
            return f"the host's 5-minute load is {sample['load5']}"
        if sample["free_mb"] < limits.free_mb:
            return f"{sample['free_mb']} MB are free on the federation's disk"
        if sample["records_free_mb"] < limits.records_free_mb:
            return f"{sample['records_free_mb']} MB are free on the disk of the records"
        if tokens >= limits.tokens:
            return f"{tokens} tokens are used"
        if failures >= limits.failures:
            return f"the provider did not answer {failures} calls in a row"
        return ""

    def to_json(self) -> dict[str, Any]:
        return asdict(self.limits)


def _sizes(container: str) -> dict[str, float] | None:
    argv = valfed.docker_cmd("exec", container, "du", "-sk", *IN_CONTAINER.values())
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=DU_TIMEOUT_S)
    except (subprocess.TimeoutExpired, OSError):
        return None
    # a file that goes while it is counted makes du fail, and its numbers are good all the same
    sizes = {}
    for line in out.stdout.splitlines():
        kb, _, path = line.partition("\t")
        for name, known in IN_CONTAINER.items():
            if path == known and kb.isdigit():
                sizes[name] = round(int(kb) / 1024, 1)
    return sizes or None
