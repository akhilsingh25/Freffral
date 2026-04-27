"""Freffral — Shared Utilities"""
from datetime import datetime
from typing import Optional


def normalize_company(name: str) -> str:
    """Normalize company name for matching."""
    if not name:
        return ""
    return name.strip().lower().replace(",", "").replace(".", "").replace(" inc", "").replace(" llc", "").replace(" ltd", "")


def parse_date(date_str: str) -> Optional[datetime]:
    """Parse LinkedIn CSV date formats."""
    if not date_str or not date_str.strip():
        return None
    formats = ["%d %b %Y", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y"]
    for fmt in formats:
        try:
            return datetime.strptime(date_str.strip(), fmt)
        except ValueError:
            continue
    return None
