# -*- coding: utf-8 -*-
"""归一化（PROTOCOL §9 冻结，与平台 skill_service.normalize 逐字一致）。"""
from __future__ import annotations

import re
import unicodedata


def normalize(s: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s)).casefold()
