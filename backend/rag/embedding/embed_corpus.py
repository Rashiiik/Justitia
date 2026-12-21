"""Resumable sharded BGE-M3 corpus embedder + PostgreSQL halfvec(1024) loader.

Stage A (fast verification):
    python -m backend.rag.embedding.embed_corpus --corpora statutes,bd
Stage B (full Indian Supreme Court corpus, resumable per 10k shard):
    python -m backend.rag.embedding.embed_corpus --corpora in --skip-db
    python -m backend.rag.embedding.embed_corpus --corpora in --db-only

Logs only IDs, counts, VRAM, throughput, and timings (zero case text per NFR-05).
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
from pgvector import HalfVector
from pgvector.psycopg import register_vector

from backend.db.connection import admin_connection
from backend.rag.embedding.bge_m3 import (
    DEFAULT_DEVICE,
    DEFAULT_MODEL,
    DEFAULT_PRECISION,
    EMBEDDING_DIM,
    VALID_PRECISIONS,
    BGEM3Embedder,
)

DEFAULT_DATA_DIR = Path("data/chunks")
DEFAULT_OUT_DIR = Path("data/embeddings")
DEFAULT_SHARD_SIZE = 10_000
DEFAULT_MAX_TOKENS = 16_384
VACUUM_EVERY_SHARDS = 5

CORPUS_FILES: dict[str, str] = {
    "statutes": "statute_chunks.jsonl",
    "bd": "judgment_chunks_bd.jsonl",
    "in": "judgment_chunks_in.jsonl",
}
VALID_CORPORA = tuple(CORPUS_FILES.keys())


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_name(f"{path.name}.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _atomic_save_npy(path: Path, arr: np.ndarray) -> None:
    tmp = path.with_name(f"{path.name}.tmp")
    # Open as binary file handle so np.save does NOT append an extra ".npy" suffix.
    with tmp.open("wb") as f:
        np.save(f, arr)
    os.replace(tmp, path)


def _iter_shard_records(
    jsonl_path: Path, shard_size: int
) -> Iterable[tuple[int, list[str], list[str], list[str]]]:
    shard_idx = 0
    passage_ids: list[str] = []
    text_sha256s: list[str] = []
    embed_texts: list[str] = []

    with jsonl_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            passage_ids.append(r["passage_id"])
            text_sha256s.append(r.get("text_sha256") or "")
            embed_texts.append(r.get("embed_text") or r.get("text") or "")
            if len(passage_ids) >= shard_size:
                yield shard_idx, passage_ids, text_sha256s, embed_texts
                shard_idx += 1
                passage_ids = []
                text_sha256s = []
                embed_texts = []

    if passage_ids:
        yield shard_idx, passage_ids, text_sha256s, embed_texts


def _shard_paths(corpus_dir: Path, shard_idx: int) -> tuple[Path, Path]:
    stem = f"shard_{shard_idx:04d}"
    return corpus_dir / f"{stem}.npy", corpus_dir / f"{stem}.ids.json"


def _is_valid_shard(npy_path: Path, ids_path: Path, expected_ids: Sequence[str]) -> bool:
    if not npy_path.exists() or not ids_path.exists():
        return False
    try:
        meta = json.loads(ids_path.read_text(encoding="utf-8"))
        if meta.get("passage_ids") != list(expected_ids):
            return False
        arr = np.load(npy_path, mmap_mode="r")
        return arr.shape == (len(expected_ids), EMBEDDING_DIM) and arr.dtype == np.float16
    except Exception:
        return False


def _load_manifest(
    manifest_path: Path, corpus: str, shard_size: int, model_name: str, precision: str
) -> dict[str, Any]:
    if manifest_path.exists():
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("shards"), dict):
                return data
        except Exception:
            pass
    return {
        "corpus": corpus,
        "model": model_name,
        "precision": precision,
        "dim": EMBEDDING_DIM,
        "dtype": "float16",
        "shard_size": shard_size,
        "shards": {},
    }


def _upload_shard_to_db(conn, passage_ids: Sequence[str], arr: np.ndarray) -> tuple[int, float]:
    t0 = time.perf_counter()
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS tmp_embed")
            cur.execute(
                """
                CREATE TEMP TABLE tmp_embed (
                    passage_id TEXT PRIMARY KEY,
                    embedding  halfvec(1024) NOT NULL
                ) ON COMMIT DROP
                """
            )
            with cur.copy(
                "COPY tmp_embed (passage_id, embedding) FROM STDIN WITH (FORMAT BINARY)"
            ) as copy:
                copy.set_types(["text", "halfvec"])
                for pid, vec in zip(passage_ids, arr):
                    copy.write_row((pid, HalfVector(vec)))

            cur.execute(
                """
                UPDATE passages p
                SET embedding = t.embedding
                FROM tmp_embed t
                WHERE p.passage_id = t.passage_id
                """
            )
            updated = cur.rowcount
    return updated, time.perf_counter() - t0


def _vacuum_passages(analyze: bool = False) -> None:
    t0 = time.perf_counter()
    stmt = "VACUUM ANALYZE passages" if analyze else "VACUUM passages"
    with admin_connection(autocommit=True) as vconn:
        with vconn.cursor() as cur:
            cur.execute(stmt)
    print(f"  [vacuum] {stmt} elapsed={time.perf_counter() - t0:.2f}s", flush=True)


def _parse_corpora(raw: str) -> list[str]:
    tokens = [t.strip().lower() for t in raw.split(",") if t.strip()]
    if not tokens or "all" in tokens:
        return list(VALID_CORPORA)
    for t in tokens:
        if t not in VALID_CORPORA:
            raise ValueError(f"Unknown corpus {t!r}; expected one of: all, {', '.join(VALID_CORPORA)}")
    return [c for c in VALID_CORPORA if c in tokens]


def embed_corpora(
    corpora: str | Sequence[str],
    data_dir: Path | str = DEFAULT_DATA_DIR,
    out_dir: Path | str = DEFAULT_OUT_DIR,
    shard_size: int = DEFAULT_SHARD_SIZE,
    max_tokens_per_batch: int = DEFAULT_MAX_TOKENS,
    max_length: int = 1024,
    model_name: str = DEFAULT_MODEL,
    device: str = DEFAULT_DEVICE,
    precision: str = DEFAULT_PRECISION,
    skip_db: bool = False,
    db_only: bool = False,
) -> dict[str, Any]:
    if skip_db and db_only:
        raise ValueError("Cannot set both --skip-db and --db-only.")
    if precision not in VALID_PRECISIONS:
        raise ValueError(f"Unsupported precision {precision!r}; expected one of {VALID_PRECISIONS}")

    selected = _parse_corpora(corpora if isinstance(corpora, str) else ",".join(corpora))
    data_path = Path(data_dir)
    out_path = Path(out_dir)

    embedder: BGEM3Embedder | None = None
    conn_ctx = None
    conn = None
    t_all = time.perf_counter()
    summary: dict[str, Any] = {}
    shards_uploaded_total = 0

    try:
        if not skip_db:
            conn_ctx = admin_connection(autocommit=False)
            conn = conn_ctx.__enter__()
            register_vector(conn)

        for corpus in selected:
            t_corpus = time.perf_counter()
            jsonl_path = data_path / CORPUS_FILES[corpus]
            corpus_dir = out_path / corpus
            corpus_dir.mkdir(parents=True, exist_ok=True)
            manifest_path = corpus_dir / "manifest.json"
            manifest = _load_manifest(manifest_path, corpus, shard_size, model_name, precision)

            encoded_passages = 0
            skipped_shards = 0
            uploaded_passages = 0

            print(
                f"[embed_corpus:{corpus}] start source={jsonl_path} out={corpus_dir} "
                f"precision={precision}",
                flush=True,
            )

            if db_only:
                for shard_key in sorted(manifest["shards"].keys()):
                    entry = manifest["shards"][shard_key]
                    if entry.get("db_loaded"):
                        skipped_shards += 1
                        continue
                    shard_idx = int(shard_key)
                    npy_path, ids_path = _shard_paths(corpus_dir, shard_idx)
                    if not npy_path.exists() or not ids_path.exists():
                        raise FileNotFoundError(f"Missing shard files for {corpus}/{shard_key}")
                    meta = json.loads(ids_path.read_text(encoding="utf-8"))
                    ids = meta["passage_ids"]
                    arr = np.load(npy_path)
                    updated, db_sec = _upload_shard_to_db(conn, ids, arr)
                    entry["db_loaded"] = True
                    entry["db_rows_updated"] = updated
                    _atomic_write_json(manifest_path, manifest)
                    uploaded_passages += updated
                    shards_uploaded_total += 1
                    print(
                        f"  [db_load] {corpus} shard={shard_key} rows={updated} db={db_sec:.2f}s",
                        flush=True,
                    )
                    if shards_uploaded_total % VACUUM_EVERY_SHARDS == 0:
                        _vacuum_passages(analyze=False)
            else:
                for shard_idx, passage_ids, text_sha256s, embed_texts in _iter_shard_records(
                    jsonl_path, shard_size
                ):
                    shard_key = f"{shard_idx:04d}"
                    npy_path, ids_path = _shard_paths(corpus_dir, shard_idx)
                    entry = manifest["shards"].get(shard_key, {})

                    if _is_valid_shard(npy_path, ids_path, passage_ids):
                        arr = None
                        skipped_shards += 1
                        print(
                            f"  [skip] {corpus} shard={shard_key} rows={len(passage_ids)} (already encoded)",
                            flush=True,
                        )
                    else:
                        if embedder is None:
                            print(
                                f"[embed_corpus] loading {model_name} (precision={precision}, "
                                f"device={device}, max_tokens={max_tokens_per_batch}, max_len={max_length})",
                                flush=True,
                            )
                            embedder = BGEM3Embedder(
                                model_name=model_name,
                                device=device,
                                precision=precision,
                                max_length=max_length,
                                max_tokens_per_batch=max_tokens_per_batch,
                            )
                        t_enc = time.perf_counter()
                        arr = embedder.encode(embed_texts, return_fp32=False, show_progress=True)
                        enc_sec = time.perf_counter() - t_enc
                        rate = len(passage_ids) / enc_sec if enc_sec > 0 else 0.0
                        vram_gb = embedder.peak_vram_gb()
                        embedder.clear_cache()

                        _atomic_save_npy(npy_path, arr)
                        _atomic_write_json(
                            ids_path,
                            {"passage_ids": passage_ids, "text_sha256s": text_sha256s},
                        )
                        entry = {
                            "shard_index": shard_idx,
                            "rows": len(passage_ids),
                            "precision": precision,
                            "npy_file": npy_path.name,
                            "ids_file": ids_path.name,
                            "enc_sec": round(enc_sec, 2),
                            "passages_per_sec": round(rate, 2),
                            "peak_vram_gb": round(vram_gb, 3),
                            "db_loaded": False,
                        }
                        manifest["shards"][shard_key] = entry
                        _atomic_write_json(manifest_path, manifest)
                        encoded_passages += len(passage_ids)
                        print(
                            f"  [shard] {corpus} shard={shard_key} rows={len(passage_ids)} "
                            f"enc={enc_sec:.2f}s ({rate:.1f} p/s) peak_vram={vram_gb:.2f}GB",
                            flush=True,
                        )

                    if not skip_db and not entry.get("db_loaded"):
                        if arr is None:
                            arr = np.load(npy_path)
                        updated, db_sec = _upload_shard_to_db(conn, passage_ids, arr)
                        entry["db_loaded"] = True
                        entry["db_rows_updated"] = updated
                        manifest["shards"][shard_key] = entry
                        _atomic_write_json(manifest_path, manifest)
                        uploaded_passages += updated
                        shards_uploaded_total += 1
                        print(
                            f"  [db_load] {corpus} shard={shard_key} rows={updated} db={db_sec:.2f}s",
                            flush=True,
                        )
                        if shards_uploaded_total % VACUUM_EVERY_SHARDS == 0:
                            _vacuum_passages(analyze=False)

            corpus_sec = time.perf_counter() - t_corpus
            summary[corpus] = {
                "encoded_passages": encoded_passages,
                "uploaded_passages": uploaded_passages,
                "skipped_shards": skipped_shards,
                "total_shards": len(manifest["shards"]),
                "elapsed_sec": round(corpus_sec, 2),
            }
            print(
                f"[embed_corpus:{corpus}] done encoded={encoded_passages} "
                f"uploaded={uploaded_passages} skipped_shards={skipped_shards} "
                f"elapsed={corpus_sec:.2f}s",
                flush=True,
            )

        if not skip_db and shards_uploaded_total > 0:
            _vacuum_passages(analyze=True)
    finally:
        if embedder is not None:
            embedder.unload()
        if conn_ctx is not None:
            conn_ctx.__exit__(None, None, None)

    total_sec = time.perf_counter() - t_all
    summary["total_elapsed_sec"] = round(total_sec, 2)
    print(f"[embed_corpus] complete corpora={','.join(selected)} total={total_sec:.2f}s", flush=True)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Resumable sharded BGE-M3 corpus embedder.")
    parser.add_argument(
        "--corpora",
        type=str,
        required=True,
        help="Comma-separated list of: all, statutes, bd, in",
    )
    parser.add_argument("--shard-size", type=int, default=DEFAULT_SHARD_SIZE)
    parser.add_argument("--max-tokens-per-batch", type=int, default=DEFAULT_MAX_TOKENS)
    parser.add_argument("--max-length", type=int, default=1024)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--model", type=str, default=DEFAULT_MODEL)
    parser.add_argument("--device", type=str, default=DEFAULT_DEVICE)
    parser.add_argument(
        "--precision",
        type=str,
        choices=VALID_PRECISIONS,
        default=DEFAULT_PRECISION,
        help="Model precision: fp16 (default), 8bit, or 4bit.",
    )
    parser.add_argument("--fp16", action="store_true", help="Alias for --precision fp16.")
    parser.add_argument("--skip-db", action="store_true", help="Write shards to disk only.")
    parser.add_argument("--db-only", action="store_true", help="Upload existing disk shards to Postgres only.")
    args = parser.parse_args()

    prec = "fp16" if args.fp16 else args.precision
    embed_corpora(
        corpora=args.corpora,
        data_dir=args.data_dir,
        out_dir=args.out_dir,
        shard_size=args.shard_size,
        max_tokens_per_batch=args.max_tokens_per_batch,
        max_length=args.max_length,
        model_name=args.model,
        device=args.device,
        precision=prec,
        skip_db=args.skip_db,
        db_only=args.db_only,
    )


if __name__ == "__main__":
    main()
