from pathlib import Path

import pytest

from finance import ReportConfig, build_report

GOLDEN = Path(__file__).parent / "golden"


@pytest.fixture
def golden_bytes() -> bytes:
    return (GOLDEN / "sales.csv").read_bytes()


@pytest.fixture
def report_from():
    def build(text: str, **config):
        config.setdefault("currency", "USD")
        return build_report(text.encode(), "data.csv", ReportConfig(**config))
    return build
