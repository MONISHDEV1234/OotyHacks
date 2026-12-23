-- Robustness results are reusable: same gold version + same request ⇒ same answer (backend/backendDocs/06, 07 § 4).
ALTER TABLE robustness_results ADD COLUMN cache_key TEXT;
CREATE INDEX IF NOT EXISTS ix_robustness_cache_key ON robustness_results(cache_key);
