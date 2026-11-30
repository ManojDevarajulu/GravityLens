-- Additive migration for warehouses created before Phase 2 review fixes. Safe to re-run.
ALTER TABLE event ADD COLUMN IF NOT EXISTS credible_level_used DOUBLE PRECISION;
ALTER TABLE event ADD COLUMN IF NOT EXISTS candidates_matched INT4;
