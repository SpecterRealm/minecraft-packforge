# Glossary

Words that Pack Forge's code and docs use in a narrower sense than usual. Game
and modding terms shown to users (JEI, EMC, Tag, Namespace) are defined in
[glossary/__init__.py](glossary/__init__.py), which the app's Glossary page
reads.

## Terms

### Age

A stage of a pack, such as the Stone Age.
- Source: [tierboard/ages.py](tierboard/ages.py)
- Scope note: stored as the milestones file's `tiers` (`t0`, `t1` and so on), so "tier" in the code and files means an age on screen.
- Related, not the same: [layer](#layer) (a cost figure, not a place in the progression)

### Capture

The game data recorded from a running game: items, recipes, tags, loot and more.
- Source: [docs/capture.md](docs/capture.md)
- Scope note: Pack Forge reads it and never changes it; changes are kept as [edits](#edit).
- Also known as: snapshot

### Edit

A change to a captured recipe or item tag, stored apart from the [capture](#capture).
- Source: [edits/store.py](edits/store.py)
- Scope note: a recipe edit is a replace, an add or a delete.

### Export package

The files built from a pack's [edits](#edit), ready to test in an instance or import into the pack's repository.
- Source: [packexport/__init__.py](packexport/__init__.py)
- Scope note: building it touches only the [workspace](#workspace); deploying and importing are separate steps.

### Layer

The number of steps an item is from raw materials.
- Source: [server.py](server.py), [analysis/layers.py](analysis/layers.py)
- Scope note: raw items are layer 0, and a recipe's result is one more than its deepest input.
- Also known as: Steps
- Related, not the same: [age](#age)

### Opener

An item that opens the [age](#age) it sits in.
- Source: [tierboard/ages.py](tierboard/ages.py)
- Scope note: a `gate` entry in the milestones file.

### Path

One way through the ages, such as Magic or Mechanical.
- Source: [tierboard/ages.py](tierboard/ages.py)
- Scope note: called a lane in the milestones file and the analysis code; "path" in this sense is not a file path.
- Also known as: lane

### Retired recipe

A recipe that the pack ships and an [edit](#edit) deletes.
- Source: [packexport/__init__.py](packexport/__init__.py)
- Scope note: it can be restored. A recipe the user added and then deletes is gone, not retired.

### Workspace

The git-ignored folder that holds everything Pack Forge produces or you edit for one pack.
- Source: [README.md](README.md)
- Scope note: `workspace/<pack>/` by default, moved with `[workspace] root` in `packforge.toml`.
