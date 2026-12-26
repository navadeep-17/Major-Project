# Restoring the model

Git holds no weights, student data or secrets. A Mac with Apple Silicon rebuilds the served ranker from the public O*NET 31.0 archive. Other computers train a near-identical copy with `--local`, or install the exact model from a pack made on such a Mac.

## Mac with Apple Silicon

```sh
python -m scripts.restore_model
```

The command downloads the archive if needed, imports it, fits the graph embeddings and the selected model, and compares every file with the committed [lock](sk10/lock.json). It never edits a lock. Any difference stops it and nothing is kept. A file that already matches is left alone.

The catalogue identity includes its acquisition date, so the import reuses the recorded date, 2026-12-23. The archive on this machine was downloaded again on 2026-12-25 and has the same digest.

`--baseline` also rebuilds CC-SK4, which only the comparison study and `python -m evaluation.parity` need.

## Evidence search

Ranking and local explanations work without this step. Free-text evidence search, and choosing tasks by meaning, need MiniLM and Chroma.

```sh
python -m scripts.fetch_encoder
python -m scripts.ingest_evidence
python -m scripts.build_evidence_index
```

## Windows, Linux and Intel Macs

Processors round some sums differently. The graph and catalogue rebuild identically everywhere, but the trained weights do not, so `restore_model` stops and says so. Use the pack instead.

On a Mac where `restore_model` succeeds, write the pack:

```sh
python -m scripts.model_assets
```

It writes `artifacts/Career-Compass-CC-SK10-offline-assets.zip` (18 MB) with the catalogue, context graph, mapping, model, attribution and checksums. It uploads nothing and holds no student data. 

On the other computer, do not unzip it. Run:

```sh
python -m scripts.restore_model --pack Career-Compass-CC-SK10-offline-assets.zip
```

This works offline. Every file is compared with this repository before it is written. A changed file is refused, and a different model already in place is never replaced.

**No pack?** Train the same recipe on that computer. It needs the internet once and a few minutes:

```sh
python -m scripts.restore_model --local
```

The result is kept only if it ranks the development careers within .005 of the published model. The order can differ slightly from the documented examples, and *How matches are calculated* then says that the model was trained on this computer. Published measurements describe the published model only.

The earlier CC-SK4 pack does not match this version.
