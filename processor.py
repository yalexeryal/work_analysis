"""
Модуль обработки данных.
Отвечает за загрузку из input/, фильтрацию, обогащение и разделение на категории.
Списки модулей загружаются из data/modules.json.
"""
import datetime
import json
import re
from pathlib import Path

import pandas as pd

from calendar_module import RussianCalendar
from config import Config, MODULES_JSON
from logger import logger


class ModulesConfigError(Exception):
    """Ошибка конфигурации модулей."""
    pass


class DataProcessor:
    """
    Процессор данных: загрузка, фильтрация, обогащение флагами.

    Использует векторные операции pandas для высокой производительности.
    Списки модулей загружаются из JSON при инициализации.
    """

    def __init__(self, calendar: RussianCalendar, modules_json_path: Path = None):
        """
        Args:
            calendar: Экземпляр производственного календаря РФ.
            modules_json_path: Путь к JSON со списками модулей.
                               По умолчанию — из config.MODULES_JSON.
        """
        self.calendar = calendar
        self.today = datetime.datetime.today().date()

        # Загружаем списки модулей из JSON
        self.diploma_modules, self.self_assignment_modules = self._load_modules(
            modules_json_path or MODULES_JSON
        )

        # Предкомпилированные regex для быстрого матчинга модулей
        dip_pattern = (
            r"^("
            + "|".join(re.escape(m) for m in self.diploma_modules)
            + r")(-.*)?$"
        )
        self.diploma_regex = re.compile(dip_pattern, re.IGNORECASE)

        self_pattern = (
            r"^("
            + "|".join(re.escape(m) for m in self.self_assignment_modules)
            + r")(-.*)?$"
        )
        self.self_assign_regex = re.compile(self_pattern, re.IGNORECASE)

        logger.info(
            "Модули загружены: %d дипломных, %d self-assignment.",
            len(self.diploma_modules), len(self.self_assignment_modules),
        )

    @staticmethod
    def _load_modules(json_path: Path) -> tuple:
        """
        Загружает списки модулей из JSON-файла.

        Raises:
            ModulesConfigError: Если файл не найден или имеет неверный формат.
        """
        if not json_path.exists():
            raise ModulesConfigError(
                f"Файл со списками модулей не найден: {json_path}\n"
                f"Создайте файл и укажите в нём diploma_modules и self_assignment_modules."
            )

        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise ModulesConfigError(f"Ошибка чтения JSON: {e}")

        diploma = data.get("diploma_modules")
        self_assign = data.get("self_assignment_modules")

        if not isinstance(diploma, list) or not isinstance(self_assign, list):
            raise ModulesConfigError(
                "В JSON должны быть массивы 'diploma_modules' и 'self_assignment_modules'."
            )

        for name, lst in [
            ("diploma_modules", diploma),
            ("self_assignment_modules", self_assign),
        ]:
            if not all(isinstance(item, str) for item in lst):
                raise ModulesConfigError(
                    f"Все элементы в '{name}' должны быть строками."
                )

        return diploma, self_assign

    def load_and_filter_base(self) -> pd.DataFrame:
        """
        Загружает Excel из папки input/ и применяет базовую фильтрацию.

        Raises:
            FileNotFoundError: Если исходный файл не найден в input/.
        """
        input_path = Config.INPUT_FILE

        if not input_path.exists():
            raise FileNotFoundError(
                f"Входной файл не найден: {input_path}\n"
                f"Пожалуйста, поместите файл в папку: {Config.INPUT_DIR}"
            )

        df = pd.read_excel(input_path)

        # Фильтр по БЮ
        mask_byu = df["БЮ"].isin(Config.VALID_BYU)

        # Фильтр по Продукту (для Апскилла)
        mask_upskill_product = (
            (df["БЮ"] == "ИТ-профессии - Апскилл")
            & (df["Продукт"].isin(Config.ALLOWED_PRODUCTS_UPSKILL))
        )
        mask_reskill = df["БЮ"] == "ИТ-профессии - Рескилл"

        final_mask = mask_reskill | mask_upskill_product
        df_filtered = df[mask_byu & final_mask].copy()

        # Оставляем только нужные колонки
        existing_cols = [
            col for col in Config.COLUMNS_TO_KEEP if col in df_filtered.columns
        ]
        return df_filtered[existing_cols]

    def add_module_flags(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Добавляет булевы флаги: дипломный модуль / self-assignment модуль.
        Использует векторный regex (в разы быстрее, чем apply).
        """
        df = df.copy()
        modules_str = df["Модуль"].astype(str)
        df["is_diploma_module"] = modules_str.str.match(self.diploma_regex, na=False)
        df["is_self_assign_module"] = modules_str.str.match(
            self.self_assign_regex, na=False
        )
        return df

    def add_sla_flags(self, df: pd.DataFrame) -> pd.DataFrame:
        """Считает рабочие дни ожидания и проставляет флаги прохождения SLA."""
        df = df.copy()
        df["Отправлена_date"] = pd.to_datetime(
            df["Отправлена"], errors="coerce"
        ).dt.date

        # Оптимизация: векторизованный подсчёт рабочих дней
        # Генерируем диапазон дат и пред-compute рабочие дни
        min_date = df["Отправлена_date"].min()
        max_date = df["Отправлена_date"].max()
        if pd.isna(min_date) or pd.isna(max_date):
            df["wait_days"] = 0
        else:
            # Векторизованный подсчёт: генерируем все даты от min до max
            # и маркируем рабочие дни как 1, нерабочие как 0
            date_range = pd.date_range(start=min_date, end=self.today, freq="D")
            working_mask = pd.Series(
                [1 if self.calendar.is_working_day(d.date()) else 0 for d in date_range],
                index=date_range,
            )
            cumulative_working = working_mask.cumsum()

            # Для каждой строки: разница кумулятивных сумм
            def _count_working(start_date: datetime.date) -> int:
                if pd.isna(start_date):
                    return 0
                # Рабочие дни с start_date+1 по today
                start_next = start_date + datetime.timedelta(days=1)
                if start_next > self.today:
                    return 0
                # cumulative_working[today] - cumulative_working[start_date]
                # Ключи в Series — Timestamp, конвертируем date → Timestamp
                today_cum = cumulative_working.get(
                    pd.Timestamp(self.today), 0
                )
                start_cum = cumulative_working.get(
                    pd.Timestamp(start_date), 0
                )
                return int(today_cum - start_cum)

            df["wait_days"] = df["Отправлена_date"].apply(_count_working)

        df["sla_dz_passed"] = df["wait_days"] >= Config.SLA_DZ_DAYS
        df["sla_kurs_passed"] = df["wait_days"] >= Config.SLA_KURS_DAYS

        return df

    def get_datasets(self, df: pd.DataFrame) -> dict:
        """
        Разделяет обогащённый DataFrame на категории.
        """
        drop_cols = [
            "is_diploma_module",
            "is_self_assign_module",
            "Отправлена_date",
            "wait_days",
            "sla_dz_passed",
            "sla_kurs_passed",
        ]

        # 1. Дипломы (Тип=Диплом И модуль из списка дипломных)
        mask_diploma = (df["Тип задания"] == "Диплом") & df["is_diploma_module"]
        diploma_df = df[mask_diploma].drop(columns=drop_cols, errors="ignore")

        # 2. ДЗ (Тип=ДЗ И прошло >= SLA_DZ_DAYS рабочих дней)
        mask_dz = (df["Тип задания"] == "ДЗ") & df["sla_dz_passed"]
        dz_df = df[mask_dz].drop(columns=drop_cols, errors="ignore")

        # 3. Курсовые: базовый датасет (Тип=Диплом, НО модуль НЕ из дипломных)
        mask_kurs_base = (df["Тип задания"] == "Диплом") & (~df["is_diploma_module"])

        # Для TXT: оставляем флаг is_self_assign_module, убираем только лишнее
        cols_to_drop_for_txt = [
            "is_diploma_module",
            "Отправлена_date",
            "wait_days",
            "sla_dz_passed",
            "sla_kurs_passed",
        ]
        kurs_base_df = df[mask_kurs_base].drop(columns=cols_to_drop_for_txt, errors="ignore").copy()

        # Для Excel: базовый датасет + фильтр по SLA
        mask_kurs_overdue = mask_kurs_base & df["sla_kurs_passed"]
        kurs_overdue_df = df[mask_kurs_overdue].drop(columns=drop_cols, errors="ignore")

        # 🔍 DEBUG: количество строк по датасетам
        logger.debug(
            "Датасеты: Всего=%d, Дипломы=%d, ДЗ=%d, Курсовые(база)=%d, Курсовые(SLA)=%d",
            len(df), len(diploma_df), len(dz_df), len(kurs_base_df), len(kurs_overdue_df),
        )

        return {
            "diploma": diploma_df,
            "dz": dz_df,
            "kurs": kurs_overdue_df,
            "kurs_base": kurs_base_df,
        }
