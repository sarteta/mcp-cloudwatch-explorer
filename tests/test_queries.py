"""Test queries against moto-mocked CloudWatch."""
import os
import datetime as dt

import pytest

from mcp_cloudwatch_explorer.queries import (
    list_alarms_in_alarm,
    get_metric_stats,
    summarize_health,
)


@pytest.fixture
def mock_cw():
    boto3 = pytest.importorskip("boto3")
    pytest.importorskip("moto")
    from moto import mock_aws
    with mock_aws():
        os.environ["AWS_ACCESS_KEY_ID"] = "test"
        os.environ["AWS_SECRET_ACCESS_KEY"] = "test"
        os.environ["AWS_DEFAULT_REGION"] = "us-east-1"
        yield boto3.client("cloudwatch", region_name="us-east-1")


def test_list_alarms_in_alarm_returns_alarms_with_alarm_state(mock_cw):
    # Create one alarm and force it to ALARM state
    mock_cw.put_metric_alarm(
        AlarmName="test-cpu-alarm",
        MetricName="CPUUtilization",
        Namespace="AWS/EC2",
        Statistic="Average",
        ComparisonOperator="GreaterThanThreshold",
        Threshold=80.0,
        Period=300,
        EvaluationPeriods=1,
    )
    mock_cw.set_alarm_state(
        AlarmName="test-cpu-alarm",
        StateValue="ALARM",
        StateReason="manual test",
    )
    alarms = list_alarms_in_alarm(mock_cw)
    assert len(alarms) == 1
    a = alarms[0]
    assert a.name == "test-cpu-alarm"
    assert a.state == "ALARM"
    assert a.namespace == "AWS/EC2"
    assert a.metric == "CPUUtilization"


def test_list_alarms_returns_empty_when_no_alarms_in_alarm_state(mock_cw):
    # Create an alarm but leave it in OK state
    mock_cw.put_metric_alarm(
        AlarmName="ok-alarm",
        MetricName="X",
        Namespace="AWS/EC2",
        Statistic="Average",
        ComparisonOperator="GreaterThanThreshold",
        Threshold=999.0,
        Period=300,
        EvaluationPeriods=1,
    )
    alarms = list_alarms_in_alarm(mock_cw)
    assert alarms == []


def test_get_metric_stats_returns_shape_even_when_no_data(mock_cw):
    out = get_metric_stats(
        mock_cw,
        namespace="AWS/EC2",
        metric="CPUUtilization",
        dimensions=[{"Name": "InstanceId", "Value": "i-0123"}],
        period_min=5,
        hours=1,
    )
    assert out["namespace"] == "AWS/EC2"
    assert out["metric"] == "CPUUtilization"
    assert "datapoints" in out
    assert isinstance(out["datapoints"], list)


def test_summarize_health_groups_by_namespace(mock_cw):
    # 2 alarms in ALARM in different namespaces
    for i, ns in enumerate(["AWS/EC2", "AWS/RDS"]):
        mock_cw.put_metric_alarm(
            AlarmName=f"a{i}",
            MetricName="m",
            Namespace=ns,
            Statistic="Average",
            ComparisonOperator="GreaterThanThreshold",
            Threshold=0.0,
            Period=300,
            EvaluationPeriods=1,
        )
        mock_cw.set_alarm_state(AlarmName=f"a{i}", StateValue="ALARM", StateReason="t")
    health = summarize_health(mock_cw)
    assert health["alarms_in_alarm"] == 2
    assert health["by_namespace"]["AWS/EC2"] == 1
    assert health["by_namespace"]["AWS/RDS"] == 1
