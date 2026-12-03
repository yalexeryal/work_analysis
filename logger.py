"""
Модуль логирования приложения.
Единая конфигурация logging для всех компонентов.
"""

import logging
import sys

__all__ = ["logger", "setup_logging"]

_DEFAULT_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(level: str = "INFO") -> logging.Logger:
    """
    Настраивает корневой логгер приложения.
    Вызывается один раз при старте main.py.

    Args:
        level: Уровень логирования (DEBUG, INFO, WARNING, ERROR, CRITICAL).

    Returns:
        Корневой логгер приложения.
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(numeric_level)
    formatter = logging.Formatter(_DEFAULT_FORMAT, datefmt=_DEFAULT_DATE_FORMAT)
    handler.setFormatter(formatter)

    if not root_logger.handlers:
        root_logger.addHandler(handler)

    return root_logger


# Готовый логгер для импорта
logger = logging.getLogger("work_analysis")
