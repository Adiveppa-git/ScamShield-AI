"""Read-only context assembly evaluation across 8 representative query domains (Task 10.11).

Measures:
    - Real Task 10.10 `HybridRetrievalService` -> `ContextAssemblyService` pipeline.
    - Assembly latency, token-counting latency, chunks considered/selected/excluded,
      token usage, duplicates/redundancy removed, source count, and peak memory.
    - Strictly does NOT claim LLM answer-quality improvements.
"""

from __future__ import annotations

import json
import sys
import tracemalloc
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.context_assembly import ContextAssemblyService, ContextBudgetConfig
from app.services.semantic_retrieval import HybridRetrievalService, QdrantSemanticRetriever

REPRESENTATIVE_QUERIES: list[tuple[str, str]] = [
    ("phishing", "I received an urgent phishing email asking me to verify my bank login credentials."),
    ("upi_fraud", "Someone sent a UPI collect request claiming I will get cashback if I enter my PIN."),
    ("qr_code_fraud", "A buyer asked me to scan a QR code to receive money for my online listing."),
    ("malicious_urls", "How can I spot a typosquatting or spoofed look-alike URL before clicking it?"),
    ("account_security", "Someone hacked my Instagram account and changed my recovery email."),
    ("social_engineering", "A fake police officer called on video claiming I have a parcel with illegal drugs."),
    ("cybersecurity_prevention", "How does two-factor authentication protect against password theft?"),
    ("out_of_domain", "How do I bake sourdough bread at home?"),
]


def main() -> None:
    sem = QdrantSemanticRetriever()
    hyb = HybridRetrievalService(semantic_retriever=sem)
    assembler = ContextAssemblyService(config=ContextBudgetConfig())
    try:
        # Warm up model + lexical index once
        _ = hyb.search("UPI scam", top_k=3, mode="hybrid")

        tracemalloc.start()
        rows = []
        for domain, query in REPRESENTATIVE_QUERIES:
            h_res = hyb.search(query, top_k=10, mode="hybrid")
            pkg = assembler.assemble(h_res)
            rows.append({
                "domain": domain,
                "status": pkg.retrieval_status,
                "mode": pkg.retrieval_mode,
                "considered": pkg.diagnostics.chunks_considered,
                "selected": pkg.selected_chunk_count,
                "excluded": pkg.excluded_chunk_count,
                "dupes": pkg.diagnostics.duplicates_removed,
                "redundant": pkg.diagnostics.redundant_removed,
                "sources": len(pkg.source_references),
                "tokens_used": pkg.estimated_token_usage,
                "budget_status": pkg.diagnostics.token_budget_status,
                "tok_ms": pkg.diagnostics.token_counting_ms,
                "assembly_ms": pkg.diagnostics.assembly_ms,
                "top_title": pkg.selected_chunks[0].title if pkg.selected_chunks else None,
            })
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        print(json.dumps({
            "peak_memory_kb": round(peak_bytes / 1024.0, 2),
            "budget_config": {
                "max_context_tokens": assembler.config.max_context_tokens,
                "available_evidence_tokens": assembler.config.available_evidence_tokens,
                "max_chunks": assembler.config.max_chunks,
                "max_tokens_per_chunk": assembler.config.max_tokens_per_chunk,
            },
            "results": rows,
        }, indent=2))
    finally:
        sem.close()


if __name__ == "__main__":
    main()
