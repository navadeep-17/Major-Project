# Restoring the model

Git holds no weights, student data or secrets. The served ranker is rebuilt from the public O*NET 31.0 archive.

```sh
python -m scripts.restore_model
```

The command downloads the archive if needed, imports it, fits the graph embeddings and the selected model, and compares every file with the committed [lock](sk10/lock.json). It never edits a lock. Any difference stops it. A file that already matches is kept.

The catalogue identity includes its acquisition date, so the import reuses the recorded date, 2026-12-23. The archive on this machine was downloaded again on 2026-12-25 and has the same digest.

`--baseline` also rebuilds CC-SK4, which only the comparison study and `python -m evaluation.parity` need.

## Evidence search

Ranking and local explanations work without this step. Free-text evidence search, and choosing tasks by meaning, need MiniLM and Chroma.

```sh
python -m scripts.ingest_evidence
python -m scripts.build_evidence_index --allow-download
```

## A machine that cannot rebuild

Floating-point results can differ between processors, and then the digests will not match. On a machine where `restore_model` succeeds, run

```sh
python -m scripts.model_assets
```

This writes a local archive of the catalogue, context graph, mapping and checkpoint with attribution and checksums. It uploads nothing. Unzip it over the repository root on the other machine and run `python -m scripts.restore_model` to verify it.

The earlier CC-SK4 pack does not match this version.
