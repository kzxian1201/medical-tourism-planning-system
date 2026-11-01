# ai_service/test/agentic/test_models_common.py
import pytest
from datetime import datetime, timedelta, timezone
from pydantic import ValidationError

from ai_service.src.agentic.models.common import (
    Money,
    MoneyRange,
    DataProvenance,
    KnowledgeEntity,
    KnowledgeUpdateEvent,
    OperationResult,
    OperationStatus,
)


def test_money_normalizes_currency():
    money = Money(
        amount=150.5,
        currency="myr",
    )

    assert money.currency == "MYR"
    assert float(money) == 150.5


@pytest.mark.parametrize(
    "amount",
    [-1, -0.01],
)
def test_money_rejects_negative_amount(amount):
    with pytest.raises(ValidationError):
        Money(
            amount=amount,
            currency="USD",
        )


def test_money_rejects_invalid_currency_length():
    with pytest.raises(ValidationError):
        Money(
            amount=100,
            currency="US",
        )


def test_money_assignment_is_validated():
    money = Money(
        amount=100,
        currency="USD",
    )

    with pytest.raises(ValidationError):
        money.amount = -10

    money.currency = "myr"

    assert money.currency == "MYR"


def test_money_range_normalization_and_properties():
    value = MoneyRange(
        min=100,
        max=500,
        currency="usd",
    )

    assert value.currency == "USD"
    assert value.midpoint == 300
    assert value.is_exact is False


def test_money_range_exact():
    value = MoneyRange(
        min=500,
        max=500,
        currency="MYR",
    )

    assert value.midpoint == 500
    assert value.is_exact is True


def test_money_range_rejects_min_greater_than_max():
    with pytest.raises(
        ValidationError,
        match="Minimum value cannot exceed maximum value",
    ):
        MoneyRange(
            min=500,
            max=100,
            currency="USD",
        )


def test_money_range_rejects_negative_values():
    with pytest.raises(ValidationError):
        MoneyRange(
            min=-1,
            max=100,
            currency="USD",
        )

    with pytest.raises(ValidationError):
        MoneyRange(
            min=0,
            max=-1,
            currency="USD",
        )


def test_provenance_defaults():
    provenance = DataProvenance(
        source="Hospital Website",
    )

    assert provenance.confidence_score == 1.0
    assert provenance.authority_score == 1.0
    assert provenance.is_mock_data is False

    assert provenance.timestamp.tzinfo is not None
    assert provenance.timestamp.utcoffset() == timedelta(0)


def test_provenance_normalizes_naive_timestamp():
    naive = datetime(
        2026,
        8,
        1,
        12,
        0,
        0,
    )

    provenance = DataProvenance(
        source="Test Source",
        timestamp=naive,
    )

    assert provenance.timestamp.tzinfo == timezone.utc
    assert provenance.timestamp.hour == 12


def test_provenance_normalizes_timezone():
    local_time = datetime(
        2026,
        8,
        1,
        20,
        0,
        0,
        tzinfo=timezone(timedelta(hours=8)),
    )

    provenance = DataProvenance(
        source="Test Source",
        timestamp=local_time,
    )

    assert provenance.timestamp.tzinfo == timezone.utc
    assert provenance.timestamp.hour == 12


@pytest.mark.parametrize(
    "field,value",
    [
        ("confidence_score", -0.01),
        ("confidence_score", 1.01),
        ("authority_score", -0.01),
        ("authority_score", 1.01),
    ],
)
def test_provenance_score_boundaries(field, value):
    with pytest.raises(ValidationError):
        DataProvenance(
            source="Test Source",
            **{field: value},
        )


def test_knowledge_entity_requires_provenance():
    entity = KnowledgeEntity(
        entity_id="hospital-001",
        category="hospital",
        name="Example Hospital",
        data={
            "city": "Kuala Lumpur",
        },
        provenance=DataProvenance(
            source="Official Website",
        ),
    )

    assert entity.entity_id == "hospital-001"
    assert entity.data["city"] == "Kuala Lumpur"
    assert entity.provenance.source == "Official Website"


def test_knowledge_update_event():
    event = KnowledgeUpdateEvent(
        entity_type="hospital",
        entity_id="hospital-001",
        operation="update",
        payload={
            "city": "Kuala Lumpur",
        },
        source_id="source-001",
    )

    assert event.operation == "update"
    assert event.payload["city"] == "Kuala Lumpur"
    assert event.timestamp.tzinfo is not None


def test_operation_result_success():
    result = OperationResult(
        status=OperationStatus.SUCCESS,
        message="Completed",
        data={
            "count": 2,
        },
    )

    assert result.status == OperationStatus.SUCCESS
    assert result.data["count"] == 2


def test_operation_result_failure():
    result = OperationResult(
        status=OperationStatus.FAILED,
        message="Failed",
        error="Database unavailable",
    )

    assert result.status == OperationStatus.FAILED
    assert result.error == "Database unavailable"

# pytest -q ai_service/test/agentic/test_models_common.py