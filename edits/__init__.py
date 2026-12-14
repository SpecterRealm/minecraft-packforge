"""Recipe edits: changes made in the UI, kept apart from the captured snapshot.

The snapshot (capture/current.json) is never rewritten. Edits live in <pack>/forge/recipe-edits.json as
    {"version": 1, "recipes": {"<recipe id>": {"op": "replace" | "add" | "delete", "recipe": {...}}}}
and are applied over the snapshot's recipes when a pack loads.
"""
from .store import EditStore, new_recipe_id, validate_recipe  # noqa: F401
