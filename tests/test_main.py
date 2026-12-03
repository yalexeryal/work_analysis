"""Тесты главного модуля (main.py)."""

import datetime
import json

import pandas as pd
import pytest


# ============================================================
# Fixtures
# ============================================================
@pytest.fixture
def sample_calendar_json(tmp_path):
    """Создает временный calendar.json."""
    data = {
        "holidays": ["2026-01-01", "2026-01-07"],
        "extra_days": [],
    }
    path = tmp_path / "calendar.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def sample_modules_json(tmp_path):
    """Создает временный modules.json."""
    data = {
        "diploma_modules": ["dip-test", "diplom-xyz"],
        "self_assignment_modules": ["tab", "sql", "abd"],
    }
    path = tmp_path / "modules.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def sample_input_file(tmp_path):
    """Создает временный входной Excel-файл."""
    df = pd.DataFrame(
        {
            "БЮ": ["ИТ-профессии - Рескилл", "ИТ-профессии - Апскилл", "Другое БЮ"],
            "Продукт": ["APBI", "APBI", "N/A"],
            "Модуль": ["tab", "dip-test", "sql"],
            "Название задания": ["Задание 1", "Задание 2", "Задание 3"],
            "Отправлена": [
                datetime.date(2026, 7, 20),
                datetime.date(2026, 7, 10),
                datetime.date(2026, 7, 20),
            ],
            "Проверяющий": [None, "Иванов", "Петров"],
            "Возможные проверяющие": ["Все", "Иванов", "Петров"],
            "Ссылка на работу в ЛК эксперта": ["link1", "link2", "link3"],
            "Ссылка на работу в админке": ["admin1", "admin2", "admin3"],
            "Тип задания": ["ДЗ", "Диплом", "ДЗ"],
            "coord_id": [100, 200, 300],
        }
    )
    input_path = tmp_path / "input" / "Непроверенные_работы.xlsx"
    input_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(input_path, index=False)
    return tmp_path


@pytest.fixture
def config_monkeypatch(sample_calendar_json, sample_modules_json, sample_input_file, monkeypatch):
    """Мокает пути конфигурации на временные."""
    import calendar_module
    import config
    import processor

    config.INPUT_DIR = sample_input_file.parent / "input"
    config.OUTPUT_DIR = sample_input_file.parent / "output"
    config.DATA_DIR = sample_input_file.parent / "data"
    config.CALENDAR_JSON = sample_calendar_json
    config.MODULES_JSON = sample_modules_json

    calendar_module.CALENDAR_JSON = sample_calendar_json
    processor.MODULES_JSON = sample_modules_json

    return sample_input_file


# ============================================================
# Tests: should_export_dz_diploma / should_export_kurs
# ============================================================
class TestExportSchedule:
    """Тесты расписания выгрузок по дням недели.

    Логика простая: weekday в {0, 2, 4} → ДЗ/Дипломы, weekday=3 → Курсовые.
    Тестируем Config.CHECK_DAYS_DZ_DIPLOMA и Config.CHECK_DAYS_KURS напрямую.
    """

    def test_dz_diploma_days(self):
        from config import Config

        assert {0, 2, 4} == Config.CHECK_DAYS_DZ_DIPLOMA  # Пн, Ср, Пт

    def test_kurs_days(self):
        from config import Config

        assert {3} == Config.CHECK_DAYS_KURS  # Чт

    def test_dz_diploma_weekday(self):
        """Проверка: Пн(0), Ср(2), Пт(4) должны входить в CHECK_DAYS_DZ_DIPLOMA."""
        from config import Config

        assert 0 in Config.CHECK_DAYS_DZ_DIPLOMA
        assert 2 in Config.CHECK_DAYS_DZ_DIPLOMA
        assert 4 in Config.CHECK_DAYS_DZ_DIPLOMA

    def test_kurs_weekday(self):
        """Проверка: Чт(3) должно входить в CHECK_DAYS_KURS."""
        from config import Config

        assert 3 in Config.CHECK_DAYS_KURS

    def test_weekdays_not_in_dz_diploma(self):
        """Вт(1), Чт(3), Сб(5), Вс(6) НЕ должны входить в CHECK_DAYS_DZ_DIPLOMA."""
        from config import Config

        for d in [1, 3, 5, 6]:
            assert d not in Config.CHECK_DAYS_DZ_DIPLOMA


# ============================================================
# Tests: _clean_directory
# ============================================================
class TestCleanDirectory:
    """Тесты очистки директорий."""

    def test_clean_directory_removes_files(self, tmp_path):
        from main import _clean_directory

        # Создаем файлы
        (tmp_path / "file1.txt").write_text("data")
        (tmp_path / "file2.xlsx").write_text("data")

        _clean_directory(tmp_path)

        assert len(list(tmp_path.iterdir())) == 0

    def test_clean_directory_keeps_exclusions(self, tmp_path):
        from main import _clean_directory

        (tmp_path / "keep.txt").write_text("keep")
        (tmp_path / "remove.txt").write_text("remove")

        _clean_directory(tmp_path, keep_files=["keep.txt"])

        files = [f.name for f in tmp_path.iterdir()]
        assert files == ["keep.txt"]

    def test_clean_directory_nonexistent(self, tmp_path):
        from main import _clean_directory

        # Не должно вызвать ошибку
        _clean_directory(tmp_path / "nonexistent")


# ============================================================
# Примечание: ensure_directories тестируется через integration-тесты.
# Unit-тест не работает, т.к. INPUT_DIR/OUTPUT_DIR импортируются
# в main.py при импорте модуля, до мокинга.
# ============================================================
