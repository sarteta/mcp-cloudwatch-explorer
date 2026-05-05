"""Read-only CloudWatch query helpers used by the MCP tools."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, asdict
from typing import Any


@dataclass
class Alarm:
    name: str
    state: str
    metric: str
    namespace: str
    state_reason: str
    state_changed_at: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def list_alarms_in_alarm(cw_client) -> list[Alarm]:
    """All CloudWatch alarms currently in ALARM state."""
    out: list[Alarm] = []
    paginator = cw_client.get_paginator("describe_alarms")
    for page in paginator.paginate(StateValue="ALARM"):
        for a in page.get("MetricAlarms", []):
            out.append(Alarm(
                name=a.get("AlarmName", "?"),
                state=a.get("StateValue", "?"),
                metric=a.get("MetricName", "?"),
                namespace=a.get("Namespace", "?"),
                state_reason=a.get("StateReason", "")[:200],
                state_changed_at=str(a.get("StateUpdatedTimestamp", "")),
            ))
    return out


def get_metric_stats(
    cw_client,
    namespace: str,
    metric: str,
    dimensions: list[dict[str, str]] | None = None,
    period_min: int = 5,
    hours: int = 1,
    statistic: str = "Average",
) -> dict[str, Any]:
    """Fetch datapoints for a metric over the last `hours`."""
    end = dt.datetime.now(dt.timezone.utc)
    start = end - dt.timedelta(hours=hours)
    resp = cw_client.get_metric_statistics(
        Namespace=namespace,
        MetricName=metric,
        Dimensions=dimensions or [],
        StartTime=start,
        EndTime=end,
        Period=period_min * 60,
        Statistics=[statistic],
    )
    datapoints = sorted(
        resp.get("Datapoints", []),
        key=lambda d: d.get("Timestamp", dt.datetime.min),
    )
    return {
        "namespace": namespace,
        "metric": metric,
        "dimensions": dimensions or [],
        "period_minutes": period_min,
        "statistic": statistic,
        "window_hours": hours,
        "count": len(datapoints),
        "datapoints": [
            {
                "ts": str(d.get("Timestamp")),
                "value": d.get(statistic),
                "unit": d.get("Unit"),
            }
            for d in datapoints
        ],
    }


def recent_log_errors(
    logs_client,
    log_group: str,
    hours: int = 1,
    pattern: str = "?ERROR ?Exception ?error ?exception ?Traceback",
    limit: int = 50,
) -> dict[str, Any]:
    """Filter recent ERROR/Exception lines from a CloudWatch log group."""
    end_ms = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
    start_ms = end_ms - (hours * 3600 * 1000)
    try:
        resp = logs_client.filter_log_events(
            logGroupName=log_group,
            startTime=start_ms,
            endTime=end_ms,
            filterPattern=pattern,
            limit=limit,
        )
    except Exception as e:
        return {"log_group": log_group, "error": str(e), "events": []}
    events = resp.get("events", [])
    return {
        "log_group": log_group,
        "window_hours": hours,
        "pattern": pattern,
        "count": len(events),
        "events": [
            {
                "ts": str(dt.datetime.fromtimestamp(
                    e.get("timestamp", 0) / 1000, dt.timezone.utc)),
                "message": (e.get("message", "") or "")[:300],
            }
            for e in events
        ],
    }


def summarize_health(cw_client, hours: int = 1) -> dict[str, Any]:
    """One-shot health snapshot: alarms in ALARM + count by namespace."""
    alarms = list_alarms_in_alarm(cw_client)
    by_ns: dict[str, int] = {}
    for a in alarms:
        by_ns[a.namespace] = by_ns.get(a.namespace, 0) + 1
    return {
        "alarms_in_alarm": len(alarms),
        "by_namespace": by_ns,
        "alarms": [a.to_dict() for a in alarms[:20]],  # top 20 for token budget
        "window_hours": hours,
    }
