"""E2E tests that invoke MCP tools through the FastMCP server.

These catch wiring bugs (e.g. broken placeholder code in a function path)
that unit tests of the underlying queries don't exercise.
"""
import asyncio
import json
import os

import pytest


@pytest.fixture
def cw_with_alarm():
    """Spin up moto CloudWatch with one alarm in ALARM state."""
    boto3 = pytest.importorskip("boto3")
    pytest.importorskip("moto")
    from moto import mock_aws

    with mock_aws():
        os.environ["AWS_ACCESS_KEY_ID"] = "test"
        os.environ["AWS_SECRET_ACCESS_KEY"] = "test"
        os.environ["AWS_DEFAULT_REGION"] = "us-east-1"
        cw = boto3.client("cloudwatch", region_name="us-east-1")
        cw.put_metric_alarm(
            AlarmName="test-cpu",
            MetricName="CPUUtilization",
            Namespace="AWS/EC2",
            Statistic="Average",
            ComparisonOperator="GreaterThanThreshold",
            Threshold=80.0,
            Period=300,
            EvaluationPeriods=1,
        )
        cw.set_alarm_state(
            AlarmName="test-cpu", StateValue="ALARM", StateReason="manual"
        )
        yield


def _extract_data(result):
    if isinstance(result, tuple) and len(result) == 2:
        return result[1]
    if isinstance(result, list) and result and hasattr(result[0], "text"):
        return json.loads(result[0].text)
    raise AssertionError(f"unexpected result shape: {type(result)}")


def test_list_alarms_in_alarm_mcp_tool_dispatches(cw_with_alarm):
    from mcp_cloudwatch_explorer.server import mcp
    result = asyncio.run(
        mcp.call_tool("list_alarms_in_alarm_tool", {"region": "us-east-1"})
    )
    assert result
    data = _extract_data(result)
    assert data["count"] >= 1
    assert any(a["name"] == "test-cpu" for a in data["alarms"])


def test_summarize_health_mcp_tool_dispatches(cw_with_alarm):
    from mcp_cloudwatch_explorer.server import mcp
    result = asyncio.run(
        mcp.call_tool("summarize_health_tool", {"region": "us-east-1"})
    )
    assert result
    data = _extract_data(result)
    assert data["alarms_in_alarm"] >= 1
    assert "AWS/EC2" in data["by_namespace"]


def test_get_metric_stats_mcp_tool_dispatches(cw_with_alarm):
    from mcp_cloudwatch_explorer.server import mcp
    result = asyncio.run(
        mcp.call_tool(
            "get_metric_stats_tool",
            {
                "namespace": "AWS/EC2",
                "metric": "CPUUtilization",
                "region": "us-east-1",
                "period_min": 5,
                "hours": 1,
            },
        )
    )
    assert result


def test_recent_log_errors_mcp_tool_dispatches(cw_with_alarm):
    """Even if the log group doesn't exist, the tool should return error gracefully (not crash)."""
    from mcp_cloudwatch_explorer.server import mcp
    result = asyncio.run(
        mcp.call_tool(
            "recent_log_errors_tool",
            {"log_group": "/aws/lambda/nonexistent", "region": "us-east-1"},
        )
    )
    assert result
