"""Structured schema representations for the World Happiness dataset.

These dataclasses give the LLM layer (Task B) a compact, structured
description of the dataset's shape -- column names, types, null counts,
cardinality, and representative sample values -- without exposing raw rows.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class ColumnProfile:
    """Profile of a single column, suitable for LLM prompt context."""

    name: str
    dtype: str
    null_count: int
    null_percentage: float
    unique_count: int
    sample_values: list = field(default_factory=list)
    min_value: float | str | None = None
    max_value: float | str | None = None
    note: str | None = None

    def to_dict(self) -> dict:
        """Return a JSON-serializable dict representation."""
        return asdict(self)


@dataclass
class DatasetSchema:
    """Full schema profile of the dataset."""

    table_name: str
    row_count: int
    column_count: int
    columns: list[ColumnProfile]

    def to_dict(self) -> dict:
        """Return a JSON-serializable dict representation."""
        return {
            "table_name": self.table_name,
            "row_count": self.row_count,
            "column_count": self.column_count,
            "columns": [col.to_dict() for col in self.columns],
        }
