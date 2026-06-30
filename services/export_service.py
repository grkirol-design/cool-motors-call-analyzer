from __future__ import annotations

import json
from typing import Any

import pandas as pd


def export_to_csv(records: list[dict[str, Any]]) -> bytes:
    dataframe = pd.DataFrame(records)
    return dataframe.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")


def export_to_json(records: list[dict[str, Any]]) -> str:
    return json.dumps(records, ensure_ascii=False, indent=2, default=str)
