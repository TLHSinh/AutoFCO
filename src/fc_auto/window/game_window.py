from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any


class GameWindowError(ValueError):
    """Raised when game-window discovery input or metadata is invalid."""


@dataclass(frozen=True, slots=True)
class GameWindowRect:
    left: int
    top: int
    right: int
    bottom: int

    def __post_init__(self) -> None:
        values = (self.left, self.top, self.right, self.bottom)
        if not all(isinstance(value, int) and not isinstance(value, bool) for value in values):
            raise GameWindowError("Window rectangle values must be integers.")
        if self.right < self.left or self.bottom < self.top:
            raise GameWindowError("Window rectangle right/bottom must not be less than left/top.")

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    def to_dict(self) -> dict[str, int]:
        return {
            "left": self.left,
            "top": self.top,
            "right": self.right,
            "bottom": self.bottom,
            "width": self.width,
            "height": self.height,
        }


@dataclass(frozen=True, slots=True)
class GameClientBounds:
    rect: GameWindowRect
    origin_x: int
    origin_y: int

    def __post_init__(self) -> None:
        if not isinstance(self.origin_x, int) or isinstance(self.origin_x, bool):
            raise GameWindowError("Client origin_x must be an integer.")
        if not isinstance(self.origin_y, int) or isinstance(self.origin_y, bool):
            raise GameWindowError("Client origin_y must be an integer.")

    @property
    def width(self) -> int:
        return self.rect.width

    @property
    def height(self) -> int:
        return self.rect.height

    def to_dict(self) -> dict[str, Any]:
        return {
            "rect": self.rect.to_dict(),
            "origin": {"x": self.origin_x, "y": self.origin_y},
            "size": {"width": self.width, "height": self.height},
        }


@dataclass(frozen=True, slots=True)
class GameWindowCandidate:
    hwnd: int
    title: str
    class_name: str | None
    process_id: int | None
    process_name: str | None
    window_rect: GameWindowRect
    client_bounds: GameClientBounds
    visible: bool
    minimized: bool | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.hwnd, int) or isinstance(self.hwnd, bool) or self.hwnd < 0:
            raise GameWindowError("Window handle must be a non-negative integer.")
        object.__setattr__(self, "title", _clean_text(self.title, "title"))
        if self.class_name is not None:
            object.__setattr__(self, "class_name", self.class_name.strip() or None)
        if self.process_id is not None and (
            not isinstance(self.process_id, int) or isinstance(self.process_id, bool) or self.process_id < 0
        ):
            raise GameWindowError("Process id must be a non-negative integer when provided.")
        if self.process_name is not None:
            object.__setattr__(self, "process_name", self.process_name.strip() or None)
        if not isinstance(self.visible, bool):
            raise GameWindowError("Visible flag must be a boolean.")
        if self.minimized is not None and not isinstance(self.minimized, bool):
            raise GameWindowError("Minimized flag must be a boolean when provided.")
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def client_origin(self) -> dict[str, int]:
        return {"x": self.client_bounds.origin_x, "y": self.client_bounds.origin_y}

    @property
    def client_size(self) -> dict[str, int]:
        return {"width": self.client_bounds.width, "height": self.client_bounds.height}

    def to_dict(self) -> dict[str, Any]:
        return {
            "hwnd": self.hwnd,
            "title": self.title,
            "class_name": self.class_name,
            "process_id": self.process_id,
            "process_name": self.process_name,
            "window_rect": self.window_rect.to_dict(),
            "client_bounds": self.client_bounds.to_dict(),
            "client_origin": self.client_origin,
            "client_size": self.client_size,
            "visible": self.visible,
            "minimized": self.minimized,
            "metadata": deepcopy(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class GameWindowSearchQuery:
    title_contains: tuple[str, ...] = ("FC ONLINE",)
    case_sensitive: bool = False
    substring: bool = True
    include_hidden: bool = False

    def __post_init__(self) -> None:
        patterns = tuple(_clean_text(value, "title_contains") for value in self.title_contains)
        if not patterns:
            raise GameWindowError("At least one title pattern is required.")
        object.__setattr__(self, "title_contains", patterns)
        if not isinstance(self.case_sensitive, bool):
            raise GameWindowError("case_sensitive must be a boolean.")
        if not isinstance(self.substring, bool):
            raise GameWindowError("substring must be a boolean.")
        if not isinstance(self.include_hidden, bool):
            raise GameWindowError("include_hidden must be a boolean.")

    def matches(self, candidate: GameWindowCandidate) -> bool:
        title = candidate.title if self.case_sensitive else candidate.title.lower()
        for pattern in self.title_contains:
            expected = pattern if self.case_sensitive else pattern.lower()
            if self.substring and expected in title:
                return True
            if not self.substring and expected == title:
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        return {
            "title_contains": self.title_contains,
            "case_sensitive": self.case_sensitive,
            "substring": self.substring,
            "include_hidden": self.include_hidden,
        }


@dataclass(frozen=True, slots=True)
class GameWindowSearchResult:
    query: GameWindowSearchQuery
    candidates: tuple[GameWindowCandidate, ...]
    status: str
    selected: GameWindowCandidate | None = None
    message: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "candidates", tuple(self.candidates))
        status = _clean_text(self.status, "status")
        if status not in {"found", "not_found", "ambiguous"}:
            raise GameWindowError("Search status must be found, not_found, or ambiguous.")
        object.__setattr__(self, "status", status)
        if status == "found" and self.selected is None:
            raise GameWindowError("A found search result requires a selected candidate.")
        if status != "found" and self.selected is not None:
            raise GameWindowError("Only found search results may include selected candidate.")
        object.__setattr__(self, "message", self.message.strip() or _default_message(status, len(self.candidates)))
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    @property
    def is_found(self) -> bool:
        return self.status == "found"

    @property
    def is_ambiguous(self) -> bool:
        return self.status == "ambiguous"

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query.to_dict(),
            "status": self.status,
            "message": self.message,
            "candidate_count": len(self.candidates),
            "selected": self.selected.to_dict() if self.selected is not None else None,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
            "metadata": deepcopy(self.metadata),
        }


def _clean_text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise GameWindowError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _default_message(status: str, candidate_count: int) -> str:
    if status == "found":
        return "Exactly one matching game window was found."
    if status == "ambiguous":
        return f"{candidate_count} matching game windows were found."
    return "No matching game window was found."
