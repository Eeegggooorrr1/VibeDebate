from dataclasses import dataclass


@dataclass(frozen=True)
class AnalysisWorkerSettings:
    concurrency: int = 8
    scan_seconds: float = 5
    pending_grace_seconds: float = 10
    lease_seconds: float = 30
    renew_seconds: float = 10
    stream_heartbeat_seconds: float = 15
    stream_duration_seconds: float = 240
    stream_buffer: int = 64
    listener_retry_seconds: float = 2
