"""MCP server exposing CloudWatch tools — read-only."""
from __future__ import annotations

from typing import Any

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:
    raise SystemExit("mcp-server is not installed. `pip install 'mcp[cli]'`") from exc

from .queries import (
    list_alarms_in_alarm,
    get_metric_stats,
    recent_log_errors,
    summarize_health,
)


def _client(service: str, region: str):
    import boto3
    return boto3.client(service, region_name=region)


mcp = FastMCP("cloudwatch-explorer")


@mcp.tool()
def list_alarms_in_alarm_tool(region: str = "us-east-1") -> dict[str, Any]:
    """List all CloudWatch alarms currently in ALARM state in the given region.

    Args:
        region: AWS region (default us-east-1)
    """
    alarms = list_alarms_in_alarm(_client("cloudwatch", region))
    return {"region": region, "count": len(alarms), "alarms": [a.to_dict() for a in alarms]}


@mcp.tool()
def get_metric_stats_tool(
    namespace: str,
    metric: str,
    dimensions: list[dict[str, str]] | None = None,
    region: str = "us-east-1",
    period_min: int = 5,
    hours: int = 1,
    statistic: str = "Average",
) -> dict[str, Any]:
    """Fetch CloudWatch metric datapoints.

    Args:
        namespace: AWS/EC2, AWS/Lambda, AWS/RDS, etc.
        metric: e.g. CPUUtilization
        dimensions: list of {"Name": "DimName", "Value": "DimValue"}
        region: AWS region
        period_min: aggregation period in minutes (default 5)
        hours: lookback window in hours (default 1)
        statistic: Average | Sum | Maximum | Minimum
    """
    return get_metric_stats(
        _client("cloudwatch", region),
        namespace=namespace,
        metric=metric,
        dimensions=dimensions,
        period_min=period_min,
        hours=hours,
        statistic=statistic,
    )


@mcp.tool()
def recent_log_errors_tool(
    log_group: str,
    region: str = "us-east-1",
    hours: int = 1,
    limit: int = 50,
) -> dict[str, Any]:
    """Filter recent ERROR/Exception lines from a CloudWatch log group.

    Args:
        log_group: e.g. /aws/lambda/api-prod
        region: AWS region
        hours: lookback window in hours
        limit: max events returned (default 50)
    """
    return recent_log_errors(
        _client("logs", region),
        log_group=log_group,
        hours=hours,
        limit=limit,
    )


@mcp.tool()
def summarize_health_tool(region: str = "us-east-1", hours: int = 1) -> dict[str, Any]:
    """One-shot account health snapshot.

    Returns alarms in ALARM state grouped by namespace. Use this when
    the user says "is anything wrong with prod?" — gives the agent a
    single place to start its triage.

    Args:
        region: AWS region
        hours: lookback window
    """
    return summarize_health(_client("cloudwatch", region), hours=hours)


if __name__ == "__main__":
    mcp.run()
