"""Edits to a milestones file (age x path grid) from the Ages page."""
from .ages import add_age, coverage, edit_age, paths, remove_age, set_entry
from .ops import MoveError, move_item

__all__ = ["MoveError", "add_age", "coverage", "edit_age", "move_item", "paths", "remove_age", "set_entry"]
