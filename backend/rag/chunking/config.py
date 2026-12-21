from dataclasses import dataclass, field
from pathlib import Path
from typing import Tuple


@dataclass
class ChunkingConfig:
    data_dir: Path = Path("data")
    out_dir: Path = Path("data/chunks")
    include_jurisdictions: Tuple[str, ...] = ("BD", "IN")

    # BGE-M3 chunk sizing targets (estimated tokens)
    target_tokens: int = 420
    max_tokens: int = 620
    min_tokens: int = 60
    overlap_tokens: int = 60
    overlap_para_max_tokens: int = 120

    # Quality gate
    ocr_quality_min: float = 0.70

    # Statute corpus files by jurisdiction
    statute_files_by_jurisdiction: dict = field(
        default_factory=lambda: {
            "BD": (
                "penal_code_1860.jsonl",
                "crpc_1898.jsonl",
                "evidence_act_1872.jsonl",
            ),
            "IN": (
                "in_bns_2023.jsonl",
                "in_bnss_2023.jsonl",
                "in_bsa_2023.jsonl",
            ),
            "PK": (
                "pk_ppc_1860.jsonl",
                "pk_crpc_1898.jsonl",
                "pk_qso_1984.jsonl",
            ),
        }
    )

    concordance_files: Tuple[str, ...] = (
        "ipc_bns.jsonl",
        "crpc_bnss.jsonl",
        "iea_bsa.jsonl",
    )

    @property
    def statutes_dir(self) -> Path:
        return self.data_dir / "statutes"

    @property
    def concordance_dir(self) -> Path:
        return self.data_dir / "concordance"

    @property
    def judgments_enriched_dir(self) -> Path:
        return self.data_dir / "judgments_enriched"

    def active_statute_files(self) -> list[Path]:
        files: list[Path] = []
        for jur in self.include_jurisdictions:
            for name in self.statute_files_by_jurisdiction.get(jur, ()):
                path = self.statutes_dir / name
                if path.exists():
                    files.append(path)
        return files
