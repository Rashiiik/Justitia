"""Milestone 2.3 verification gate: fp16 default, 8-bit & 4-bit fidelity, VRAM, and BN->EN."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np

from backend.rag.embedding.bge_m3 import EMBEDDING_DIM, BGEM3Embedder

STATUTES_PATH = Path("data/chunks/statute_chunks.jsonl")
BD_PATH = Path("data/chunks/judgment_chunks_bd.jsonl")


def _load_bilingual_sample(total: int = 50) -> list[dict]:
    statutes: list[dict] = []
    bd_en: list[dict] = []
    bd_bn: list[dict] = []

    with STATUTES_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("provision_id") == "penal_code_1860:s300":
                statutes.append(r)
            elif len(statutes) < 25 and r.get("chunk_role") == "statute_main":
                statutes.append(r)

    with BD_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("language") in ("bn", "mixed") and len(bd_bn) < 15:
                bd_bn.append(r)
            elif r.get("language") == "en" and len(bd_en) < 10:
                bd_en.append(r)
            if len(bd_bn) >= 15 and len(bd_en) >= 10:
                break

    sample = (statutes[:25] + bd_bn[:15] + bd_en[:10])[:total]
    assert len(sample) == total, f"Expected {total} bilingual samples, got {len(sample)}"
    return sample


def _load_cross_lingual_pool() -> list[dict]:
    s300: list[dict] = []
    distractors: list[dict] = []
    with STATUTES_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("provision_id") == "penal_code_1860:s300":
                s300.append(r)
            elif (
                len(distractors) < 40
                and r.get("chunk_role") == "statute_main"
                and r.get("jurisdiction") == "BD"
                and r.get("citation_meta", {}).get("act_key") != "penal_code_1860"
            ):
                distractors.append(r)
    assert len(s300) == 7, f"Expected 7 penal_code_1860:s300 chunks, got {len(s300)}"
    assert len(distractors) == 40, f"Expected 40 distractors, got {len(distractors)}"
    return s300 + distractors


def _compare_to_ref(ref_fp32: np.ndarray, cand_fp16: np.ndarray) -> tuple[float, float, float]:
    vc = cand_fp16.astype(np.float32)
    vr = ref_fp32.astype(np.float32)
    row_cos = np.sum(vc * vr, axis=1) / (
        np.linalg.norm(vc, axis=1) * np.linalg.norm(vr, axis=1)
    )
    sim_c = vc @ vc.T
    sim_r = vr @ vr.T
    np.fill_diagonal(sim_c, -np.inf)
    np.fill_diagonal(sim_r, -np.inf)
    overlaps = [
        len(set(np.argsort(-sim_c[i])[:5].tolist()) & set(np.argsort(-sim_r[i])[:5].tolist())) / 5.0
        for i in range(len(vr))
    ]
    return float(np.mean(row_cos)), float(np.min(row_cos)), float(np.mean(overlaps))


class TestBGEM3Embedder(unittest.TestCase):
    def test_fp16_default_and_quantized_fidelity(self) -> None:
        sample = _load_bilingual_sample(50)
        sample_texts = [r["embed_text"] for r in sample]
        cl_pool = _load_cross_lingual_pool()
        cl_texts = [r["embed_text"] for r in cl_pool]
        bn_query = "খুনের ব্যতিক্রম / আকস্মিক উত্তেজনা"

        # 1. Primary default: native fp16
        emb_fp16 = BGEM3Embedder(precision="fp16")
        try:
            emb_fp16.reset_peak_vram()
            vecs_fp16 = emb_fp16.encode(sample_texts, return_fp32=False)
            peak_fp16 = emb_fp16.peak_vram_gb()

            self.assertEqual(vecs_fp16.shape, (50, EMBEDDING_DIM))
            self.assertEqual(vecs_fp16.dtype, np.float16)
            self.assertTrue(np.isfinite(vecs_fp16).all(), "fp16 embeddings contain NaN/Inf")
            norms_16 = np.linalg.norm(vecs_fp16.astype(np.float32), axis=1)
            self.assertTrue(np.all((norms_16 >= 0.99) & (norms_16 <= 1.01)))
            self.assertLess(peak_fp16, 6.5, f"fp16 peak VRAM {peak_fp16:.2f} GB >= 6.5 GB")

            cl_vecs = emb_fp16.encode(cl_texts, return_fp32=True)
            q_vec = emb_fp16.encode_query(bn_query)
            sims = cl_vecs @ q_vec
            top_idx = np.argsort(-sims)[:3]
            top3 = [cl_pool[i] for i in top_idx]
            print(
                f"  [fp16] peak_vram={peak_fp16:.2f} GB "
                f"top3_bn_query={[(r['passage_id'], r['chunk_role'], round(float(sims[i]), 4)) for i, r in zip(top_idx, top3)]}"
            )
            self.assertTrue(
                any(r.get("provision_id") == "penal_code_1860:s300" for r in top3),
                f"Expected penal_code_1860:s300 in top-3, got {[r['passage_id'] for r in top3]}",
            )
        finally:
            emb_fp16.unload()

        ref = vecs_fp16.astype(np.float32)

        # 2. Optional 8-bit mode
        emb_8 = BGEM3Embedder(precision="8bit")
        try:
            emb_8.reset_peak_vram()
            vecs_8 = emb_8.encode(sample_texts, return_fp32=False)
            peak_8 = emb_8.peak_vram_gb()
        finally:
            emb_8.unload()

        mean_c8, min_c8, ov_8 = _compare_to_ref(ref, vecs_8)
        print(
            f"  [8bit] peak_vram={peak_8:.2f} GB mean_cos={mean_c8:.4f} "
            f"min_cos={min_c8:.4f} top5_overlap={ov_8 * 100:.1f}%"
        )
        self.assertLess(peak_8, 6.5)
        self.assertGreater(mean_c8, 0.98)
        self.assertGreaterEqual(ov_8, 0.90)

        # 3. Optional 4-bit NF4 mode
        emb_4 = BGEM3Embedder(precision="4bit")
        try:
            emb_4.reset_peak_vram()
            vecs_4 = emb_4.encode(sample_texts, return_fp32=False)
            peak_4 = emb_4.peak_vram_gb()
        finally:
            emb_4.unload()

        mean_c4, min_c4, ov_4 = _compare_to_ref(ref, vecs_4)
        print(
            f"  [4bit] peak_vram={peak_4:.2f} GB mean_cos={mean_c4:.4f} "
            f"min_cos={min_c4:.4f} top5_overlap={ov_4 * 100:.1f}%"
        )
        self.assertLess(peak_4, 6.5)
        self.assertGreater(mean_c4, 0.95)
        self.assertGreaterEqual(ov_4, 0.90)


if __name__ == "__main__":
    unittest.main()
