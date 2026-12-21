-- migrate: deferred
-- migrate: no-transaction
-- 002_vector_hnsw_index.sql
-- Apply AFTER Stage B embeddings are bulk-loaded into passages.embedding (Milestone 2.3):
--   python -m backend.db.migrate --include-deferred
-- Building HNSW after bulk load is 3-5x faster and yields a cleaner graph.

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_passages_embedding_hnsw
    ON passages USING hnsw (embedding halfvec_cosine_ops)
    WITH (m = 16, ef_construction = 64);
