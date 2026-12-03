"""Тесты экспорта данных."""
import datetime

import pandas as pd
import pytest

from exporter import DataExporter


def test_save_excel_creates_file(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    import exporter
    monkeypatch.setattr(exporter, "OUTPUT_DIR", tmp_path)

    df = pd.DataFrame({"a": [1, 2, 3]})
    today = datetime.date(2026, 7, 24)
    DataExporter.save_excel(df, "test", today)

    assert (tmp_path / f"test_{today}.xlsx").exists()


def test_save_excel_empty_df(caplog):
    import logging
    df = pd.DataFrame()
    with caplog.at_level(logging.WARNING, logger="work_analysis"):
        DataExporter.save_excel(df, "empty", datetime.date.today())

    assert any("Нет данных для выгрузки" in r.message for r in caplog.records)
