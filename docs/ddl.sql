-- =======================================================
-- GRAVLENS-MMA DATABASE DDL
-- =======================================================

-- 1. Enable pgSphere extension
CREATE EXTENSION IF NOT EXISTS pg_sphere;

-- 2. Drop existing tables in dependency order
DROP TABLE IF EXISTS ingestion_checkpoint CASCADE;
DROP TABLE IF EXISTS retrospective CASCADE;
DROP TABLE IF EXISTS observation_schedule CASCADE;
DROP TABLE IF EXISTS candidate CASCADE;
DROP TABLE IF EXISTS event CASCADE;
DROP TABLE IF EXISTS galaxy CASCADE;

-- 3. Galaxy table
CREATE TABLE galaxy (
    galaxy_id                       SERIAL PRIMARY KEY,
    ra                              DOUBLE PRECISION NOT NULL,
    dec                             DOUBLE PRECISION NOT NULL,
    coords                          spoint,
    redshift                        DOUBLE PRECISION,
    redshift_type                   CHAR(1),
    luminosity_distance_mpc         DOUBLE PRECISION,
    luminosity_distance_err_mpc     DOUBLE PRECISION,
    dist_flag                       INT2,
    b_band_luminosity_solar         DOUBLE PRECISION,
    b_band_luminosity_missing       INT2 NOT NULL DEFAULT 0,
    stellar_mass_proxy_solar        DOUBLE PRECISION,
    healpix_nside64                 INT4 NOT NULL,
    healpix_nside512                INT4 NOT NULL,
    completeness_fraction           DOUBLE PRECISION,
    completeness_uncertainty        DOUBLE PRECISION,
    high_completeness_uncertainty_flag INT2 DEFAULT 0,
    extinction_flag                 INT2 DEFAULT 0,
    local_group_imputed             INT2 NOT NULL DEFAULT 0,
    imputation_confidence           VARCHAR(16),
    source_survey                   VARCHAR(32)
);

-- 4. Event table
CREATE TABLE event (
    event_id                        VARCHAR(16) PRIMARY KEY,
    alert_received_utc              TIMESTAMP WITH TIME ZONE NOT NULL,
    skymap_file_path                VARCHAR(512) NOT NULL,
    skymap_nside                    INT4 NOT NULL,
    distance_mode_mpc               DOUBLE PRECISION NOT NULL,
    distance_sigma_mpc              DOUBLE PRECISION NOT NULL,
    localization_area_a90_deg2      DOUBLE PRECISION,
    localization_area_a95_deg2      DOUBLE PRECISION,
    p_bns                           DOUBLE PRECISION NOT NULL,
    p_nsbh                          DOUBLE PRECISION NOT NULL,
    p_bbh                           DOUBLE PRECISION NOT NULL,
    p_terrestrial                   DOUBLE PRECISION NOT NULL,
    pipeline_status                 VARCHAR(16) NOT NULL DEFAULT 'received',
    credible_level_used             DOUBLE PRECISION,
    candidates_matched              INT4,
    literature_context              TEXT
);

-- 5. Candidate table
CREATE TABLE candidate (
    candidate_id                    SERIAL PRIMARY KEY,
    event_id                        VARCHAR(16) REFERENCES event(event_id) ON DELETE CASCADE,
    galaxy_id                       INTEGER REFERENCES galaxy(galaxy_id) ON DELETE CASCADE,
    gw_pixel_probability            DOUBLE PRECISION NOT NULL,
    distance_likelihood_score       DOUBLE PRECISION NOT NULL,
    joint_localization_score        DOUBLE PRECISION NOT NULL,
    luminosity_dominance            DOUBLE PRECISION NOT NULL,
    distance_ratio                  DOUBLE PRECISION NOT NULL,
    local_galaxy_number_density     DOUBLE PRECISION NOT NULL,
    classical_score                 DOUBLE PRECISION,
    classical_rank                  INT4,
    xgboost_score                   DOUBLE PRECISION,
    xgboost_rank                    INT4,
    hgnn_score                      DOUBLE PRECISION,
    hgnn_rank                       INT4,
    true_host_flag                  INT2 DEFAULT 0
);

-- 6. Observation schedule table
CREATE TABLE observation_schedule (
    schedule_id                     SERIAL PRIMARY KEY,
    event_id                        VARCHAR(16) REFERENCES event(event_id) ON DELETE CASCADE,
    galaxy_id                       INTEGER REFERENCES galaxy(galaxy_id) ON DELETE CASCADE,
    observatory_id                  VARCHAR(32) NOT NULL,
    scheduled_start_utc             TIMESTAMP WITH TIME ZONE NOT NULL,
    airmass_at_scheduled_time       DOUBLE PRECISION NOT NULL,
    slew_time_from_previous_seconds DOUBLE PRECISION NOT NULL,
    recommended_exposure_time_seconds DOUBLE PRECISION NOT NULL,
    model_tier_used                 VARCHAR(16) NOT NULL,
    ranking_score_used              DOUBLE PRECISION NOT NULL
);

-- 7. Retrospective table
CREATE TABLE retrospective (
    retrospective_id                SERIAL PRIMARY KEY,
    event_id                        VARCHAR(16) REFERENCES event(event_id) ON DELETE CASCADE,
    matched_galaxy_id               INTEGER REFERENCES galaxy(galaxy_id) ON DELETE SET NULL,
    counterpart_reported            INT2 NOT NULL DEFAULT 0,
    counterpart_ra                  DOUBLE PRECISION,
    counterpart_dec                 DOUBLE PRECISION,
    classical_rank_of_host          INT4,
    xgboost_rank_of_host            INT4,
    hgnn_rank_of_host               INT4,
    ground_truth_source             VARCHAR(256),
    report_text                     TEXT,
    human_reviewed                  BOOLEAN NOT NULL DEFAULT FALSE
);

-- 8. Ingestion checkpoint table
CREATE TABLE ingestion_checkpoint (
    chunk_index                     INT4 PRIMARY KEY,
    rows_written                    INT4 NOT NULL,
    completed_at                    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- 9. Indices on galaxy table
CREATE INDEX idx_galaxy_nside512 ON galaxy(healpix_nside512);
CREATE INDEX idx_galaxy_nside64 ON galaxy(healpix_nside64);
CREATE INDEX idx_galaxy_coords_gist ON galaxy USING GIST(coords);

-- 10. Indices on candidate table
CREATE UNIQUE INDEX idx_candidate_event_galaxy ON candidate(event_id, galaxy_id);
CREATE INDEX idx_candidate_event_classical ON candidate(event_id, classical_rank);
CREATE INDEX idx_candidate_event_hgnn ON candidate(event_id, hgnn_rank);
