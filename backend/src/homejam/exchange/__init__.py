"""Files for and from other apps: everything becomes a `Collection` (`model.py`), whatever the format is.

`reading.py` finds out what a file is, `playlist_files.py`, `dj.py`, `services.py`, `listens.py` and
`archive.py` (the format of Homejam, docs/homejam-format.md) know the formats in both directions.
`importing.py` compares a collection with the library and adds it, `review.py` finishes what had to be
searched for, `exporting.py` makes the files, and `hub.py` runs the imports of all users."""
