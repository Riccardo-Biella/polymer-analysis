"""Error types for the user.

A ``UserError`` tells the user what is wrong and how to correct it.
When the error comes from a sheet, the message gives the sheet and the Excel row.
"""

from __future__ import annotations


class PolyError(Exception):
    """Base class for all errors of the package."""


class UserError(PolyError):
    """An error that the user can correct.

    Parameters
    ----------
    message
        What is wrong.
    sheet, row
        The sheet and the Excel row (first data row = 2), if the error comes from a sheet.
    id
        The measurement id or the material id, if applicable.
    hint
        How to correct the error.
    """

    def __init__(self, message: str, *, sheet: str | None = None, row: int | None = None,
                 id: str | None = None, hint: str | None = None):
        self.message = message
        self.sheet = sheet
        self.row = row
        self.id = id
        self.hint = hint
        super().__init__(self._format())

    def short(self) -> str:
        """Return the message without the id (for tables that show the id already)."""
        return self._format(with_id=False)

    def _format(self, with_id: bool = True) -> str:
        parts = []
        if self.id and with_id:
            parts.append(f"{self.id}: ")
        parts.append(self.message)
        where = []
        if self.sheet:
            where.append(f"sheet '{self.sheet}'")
        if self.row is not None:
            where.append(f"row {self.row}")
        if where:
            parts.append(f" ({', '.join(where)})")
        if self.hint:
            parts.append(f". {self.hint}")
        return "".join(parts)


class ConfigError(UserError):
    """An error in ``project.yaml``."""


class SheetError(UserError):
    """An error in ``project.xlsx`` or in the CSV sheets."""


class StepError(UserError):
    """An error in a step call: unknown step, unknown parameter, missing value."""


class InputMissing(UserError):
    """A step cannot find an input: a file or an upstream result."""
