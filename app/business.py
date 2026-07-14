"""Deterministic employee lookup business logic."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .models import Employee


EMPLOYEE_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "employees.json"


class EmployeeNotFoundError(LookupError):
    """Raised when an employee lookup has no matching record."""


def load_employees(data_path: Path = EMPLOYEE_DATA_PATH) -> list[Employee]:
    """Load and validate the local mock employee directory."""
    with data_path.open("r", encoding="utf-8") as data_file:
        raw_employees = json.load(data_file)
    return [Employee.model_validate(item) for item in raw_employees]


def find_employee(question: str) -> Employee:
    """Find an employee whose complete name appears in the user's question.

    This action is deterministic and remains authoritative even when an LLM is
    enabled to summarize the result.
    """
    for employee in load_employees():
        if re.search(rf"\b{re.escape(employee.name)}\b", question, flags=re.IGNORECASE):
            return employee
    raise EmployeeNotFoundError("No employee matched the request")
