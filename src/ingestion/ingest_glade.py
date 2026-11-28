import os
import time
import io
from pathlib import Path
import psycopg2
from astropy.cosmology import FlatLambdaCDM
from astropy.coordinates import SkyCoord
import astropy.units as u
from astropy_healpix import HEALPix
import pandas as pd
import numpy as np

from src.ingestion.local_group_imputer import impute_local_group
from src.database.connection import get_db_connection, release_db_connection


# ======================================================
# Configuration
# ======================================================

# Resolves raw catalog path from environment variables, defaulting to the local folder structure
GLADE_FILE = Path(os.getenv("GLADE_PATH", "data/raw/GLADE+.txt"))
CHUNK_SIZE = 100_000

# Instantiate reusable astropy objects once at the global level to avoid recreation overhead per chunk
COSMO = FlatLambdaCDM(H0=67.4, Om0=0.315)
HP64 = HEALPix(nside=64, order='ring', frame='icrs')
HP512 = HEALPix(nside=512, order='ring', frame='icrs')

# ======================================================
# GLADE+ Column Names (The layout structure of the input raw file)
# ======================================================

glade_columns = [
    'GLADE_no', 'PGC_no', 'GWGC_name', 'HyperLEDA_name', '2MASS_name',
    'WISExSCOS_name', 'SDSS_DR16Q_name', 'object_type', 'RA', 'dec',
    'm_B', 'm_B_err', 'B_flag', 'M_B', 'm_J', 'm_J_err', 'm_H', 'm_H_err',
    'm_K', 'm_K_err', 'W1', 'W1_err', 'W2', 'W2_err', 'W1_flag',
    'B_J', 'B_J_err', 'z_helio', 'z_CMB', 'z_flag', 'v_err', 'z_err',
    'd_L', 'd_L_err', 'dist_flag', 'M_star', 'M_star_err',
    'M_star_flag', 'BNS_merger_rate', 'BNS_merger_rate_err'
]

# ======================================================
# Cleaning Helpers (Filter out data we do not need)
# ======================================================

def clean_chunk(chunk):
    """
    Applies initial row filter criteria:
    Keeps only regular galaxies ('G') and removes active black holes / Quasars ('Q').
    Distance filtering is done later in the pipeline, after missing distances are resolved.
    """
    return chunk[chunk["object_type"] == "G"]

# ======================================================
# Modular Transformation Steps (Calculate derived physical properties)
# ======================================================

def compute_missing_distances(df, cosmo):
    """
    Calculates distances for regular galaxies that have a valid redshift 
    (moving away from us) but are missing their distance value in the catalog.
    """
    # Identify galaxies with positive redshift (z > 0) but missing distance (NaN)
    distance_mask = (
        df["d_L"].isna()
        & df["z_helio"].notna()
        & (df["z_helio"] > 0)
    )        

    # Compute their luminosity distance using standard cosmological equations
    if distance_mask.any():
        df.loc[distance_mask, "d_L"] = (
            cosmo.luminosity_distance(df.loc[distance_mask, "z_helio"]).value
        )
    return df

def impute_local_group_galaxies(df):
    """
    Looks up distances for local galaxies moving towards us (negative redshift)
    that are also missing their distance value in the catalog.
    These local systems (like Andromeda) cannot use redshift equations. We look up
    their exact direct measurements in our Local Group dictionary instead.
    """
    # Initialize default values
    df["local_group_imputed"] = 0
    df["imputation_confidence"] = "low"
    df["matched_galaxy_name"] = None

    # Only target blueshifted galaxies that are ALSO missing their distance.
    # Galaxies with z < 0 but an existing d_L don't need imputation.
    local_group_mask = (df["z_helio"] < 0) & df["d_L"].isna()
    local_group_indices = df[local_group_mask].index

    # Perform a dictionary lookup for each local group candidate
    for idx in local_group_indices:
        row = df.loc[idx]
        names = []
        # Collect catalog names (PGC, GWGC, etc.)
        for name_col in ['PGC_no', 'GWGC_name', 'HyperLEDA_name', '2MASS_name', 'WISExSCOS_name', 'SDSS_DR16Q_name']:
            val = row[name_col]
            if pd.notna(val):
                if name_col == 'PGC_no':
                    names.append(f"PGC{int(val)}")
                else:
                    names.append(str(val))

        # Query our imputer dictionary
        imputed_result = impute_local_group(names, ra=row["RA"], dec=row["dec"])
        
        # Save results back to the row
        df.at[idx, "d_L"] = imputed_result["distance_mpc"]
        df.at[idx, "local_group_imputed"] = imputed_result["local_group_imputed"]
        df.at[idx, "imputation_confidence"] = imputed_result["imputation_confidence"]
        df.at[idx, "matched_galaxy_name"] = imputed_result["matched_galaxy_name"]
    return df

def reconstruct_absolute_magnitudes(df):
    """
    Reconstructs the absolute magnitude (absolute brightness 'M_B') 
    of a galaxy if its absolute brightness is missing, but its apparent 
    brightness ('m_B') and distance ('d_L') are known.
    """
    # Mask rows with missing M_B, but having apparent brightness and distance
    M_B_mask = (
        df["M_B"].isna() &
        df["m_B"].notna() &
        (df["d_L"] > 0)
    )

    # Apply the standard distance modulus equation
    if M_B_mask.any():
        df.loc[M_B_mask, "M_B"] = (
            df.loc[M_B_mask, "m_B"]
            - 5 * np.log10(df.loc[M_B_mask, "d_L"])
            - 25
        )
    return df

def compute_b_band_luminosity(df):
    """
    Calculates the galaxy's total light output (luminosity) compared to 
    our Sun, based on its absolute brightness.
    """
    # Initialize default columns
    df["b_band_luminosity_solar"] = np.nan
    df["b_band_luminosity_missing"] = 1

    # Calculate light output only for galaxies with valid absolute magnitude
    M_B_valid = df["M_B"].notna()
    if M_B_valid.any():
        df.loc[M_B_valid, "b_band_luminosity_solar"] = (
            10 ** (0.4 * (5.36 - df.loc[M_B_valid, "M_B"]))
        )
        df.loc[M_B_valid, "b_band_luminosity_missing"] = 0
    return df

def compute_stellar_mass_proxy(df):
    """
    Estimates the total mass of all the stars in the galaxy. 
    This proxy helps predict how likely the galaxy is to contain merging stars.
    """
    df["stellar_mass_proxy_solar"] = df["b_band_luminosity_solar"] * 1.4
    return df

def compute_healpix_indices(df, hp64, hp512):
    """
    Assigns sky coordinates (RA/Dec) to standardized grid pixels on the sky.
    Think of these as postal codes for the sky, allowing rapid spatial searches.
    """
    sky_coords = SkyCoord(
        ra=df["RA"].values * u.deg,
        dec=df["dec"].values * u.deg,
        frame='icrs'
    )
    # Assign each coordinate to a pixel index
    df["healpix_nside64"] = hp64.skycoord_to_healpix(sky_coords)
    df["healpix_nside512"] = hp512.skycoord_to_healpix(sky_coords)
    return df

def compute_galactic_coordinates_and_extinction(df):
    """
    Checks if a galaxy lies behind the thick dust lane of our own 
    Milky Way galaxy (Zone of Avoidance). Dust blocks our view, 
    so we flag galaxies inside this zone (|latitude| < 10 degrees).
    """
    sky_coords = SkyCoord(
        ra=df["RA"].values * u.deg,
        dec=df["dec"].values * u.deg,
        frame='icrs'
    )
    # Extract Galactic Latitude (b)
    galactic_lat = sky_coords.galactic.b.deg
    
    # Flag as 1 if latitude is close to the galactic equator (|b| < 10 deg)
    df["extinction_flag"] = (np.abs(galactic_lat) < 10).astype(int)
    return df

def compute_survey_provenance(df):
    """
    Identifies which underlying astronomical survey catalog the galaxy data was sourced from.
    Assigns the FIRST matched identifier in this priority order:
      HyperLEDA (PGC_no) → GWGC → 2MASS → WISExSCOS → SDSS → GLADE+ (fallback)
    By starting from lowest priority and overwriting upwards, higher-priority catalogs
    win without touching rows that are already assigned to a more specific catalog.
    """
    # Start with the fallback value for all galaxies
    df["source_survey"] = "GLADE+"
    # Overwrite in ascending priority: last written wins
    df.loc[df["PGC_no"].notna(), "source_survey"] = "HyperLEDA"
    df.loc[df["GWGC_name"].notna(), "source_survey"] = "GWGC"
    df.loc[df["2MASS_name"].notna(), "source_survey"] = "2MASS"
    df.loc[df["WISExSCOS_name"].notna(), "source_survey"] = "WISE"
    df.loc[df["SDSS_DR16Q_name"].notna(), "source_survey"] = "SDSS"
    return df

def compute_redshift_type(df):
    """
    Maps GLADE+ dist_flag values (1=photometric, 2=direct, 3=spectroscopic) to
    the Data Dictionary's redshift_type CHAR(1) codes ('s', 'p', or NaN/NULL).
    """
    df["redshift_type"] = df["dist_flag"].map({3: "s", 1: "p"})
    return df


# ======================================================
# Transformation Orchestrator (Coordinates the pipeline)
# ======================================================

def transform_chunk(cleaned_chunk):
    """
    Pipes the chunk of galaxies through all the clean calculation functions step-by-step.
    By resolving distances first, we can filter out distant (>1000 Mpc) galaxies before running
    costly spatial conversions (HEALPix and Galactic coordinates) on the remainder.
    """
    if cleaned_chunk.empty:
        return cleaned_chunk

    cleaned_chunk = cleaned_chunk.copy()

    # 1. First, compute missing distances (Cosmology redshift lookup)
    cleaned_chunk = compute_missing_distances(cleaned_chunk, COSMO)
    
    # 2. Next, impute local group distances (blueshifted galaxies)
    cleaned_chunk = impute_local_group_galaxies(cleaned_chunk)

    # 3. Apply the 1000 Mpc volume distance filter on the resolved distances.
    # This prevents galaxies whose distance calculates to >1000 Mpc from polluting our database.
    cleaned_chunk = cleaned_chunk[cleaned_chunk['d_L'] <= 1000].copy()
    
    if cleaned_chunk.empty:
        return cleaned_chunk

    # 4. Perform the remaining astrophysical properties calculations on our targeted local volume
    cleaned_chunk = reconstruct_absolute_magnitudes(cleaned_chunk)
    cleaned_chunk = compute_b_band_luminosity(cleaned_chunk)
    cleaned_chunk = compute_stellar_mass_proxy(cleaned_chunk)
    cleaned_chunk = compute_healpix_indices(cleaned_chunk, HP64, HP512)
    cleaned_chunk = compute_galactic_coordinates_and_extinction(cleaned_chunk)
    cleaned_chunk = compute_survey_provenance(cleaned_chunk)
    cleaned_chunk = compute_redshift_type(cleaned_chunk)

    # Set placeholders required by the database table structure
    cleaned_chunk["coords"] = np.nan
    cleaned_chunk["completeness_fraction"] = np.nan
    cleaned_chunk["completeness_uncertainty"] = np.nan
    cleaned_chunk["high_completeness_uncertainty_flag"] = 0

    return cleaned_chunk


def run_ingestion(glade_file: Path = GLADE_FILE, chunk_size: int = CHUNK_SIZE) -> None:
    """Execute checkpointed bulk ingestion of GLADE+ into PostgreSQL."""
    conn = get_db_connection()
    if conn is None:
        raise RuntimeError("Fatal Error: Could not establish database connection.")

    cur = conn.cursor()
    cur.execute("SELECT MAX(chunk_index) FROM ingestion_checkpoint;")
    last_chunk_index = cur.fetchone()[0]
    last_checkpoint = 0 if last_chunk_index is None else last_chunk_index
    print(f"Resuming ingestion from chunk checkpoint: {last_checkpoint}")

    start_time = time.time()
    total_rows = 0

    print(f"Starting GLADE+ ingestion at {time.ctime(start_time)}")
    print(f"Source File : {glade_file}\n")

    try:
        for chunk_idx, chunk in enumerate(
            pd.read_csv(
                glade_file,
                sep=" ",
                names=glade_columns,
                na_values=["null"],
                chunksize=chunk_size,
                engine="c",
            ),
            start=1,
        ):
            if chunk_idx <= last_checkpoint:
                continue

            raw_count = len(chunk)
            total_rows += raw_count

            # 1. Basic cleaning (keeps only Galaxies, filters out Quasars)
            cleaned_chunk = clean_chunk(chunk)
            galaxies_count = len(cleaned_chunk)

            # 2. Distance computation and local volume filtering (d_L <= 1000 Mpc)
            transformed_chunk = transform_chunk(cleaned_chunk)
            ingested_count = len(transformed_chunk)

            if ingested_count > 0:
                buffer = io.StringIO()

                # Define explicit mapping between DataFrame and Database columns
                db_column_mapping = {
                    'RA': 'ra',
                    'dec': 'dec',
                    'coords': 'coords',
                    'z_helio': 'redshift',
                    'redshift_type': 'redshift_type',
                    'd_L': 'luminosity_distance_mpc',
                    'd_L_err': 'luminosity_distance_err_mpc',
                    'dist_flag': 'dist_flag',
                    'b_band_luminosity_solar': 'b_band_luminosity_solar',
                    'b_band_luminosity_missing': 'b_band_luminosity_missing',
                    'stellar_mass_proxy_solar': 'stellar_mass_proxy_solar',
                    'healpix_nside64': 'healpix_nside64',
                    'healpix_nside512': 'healpix_nside512',
                    'completeness_fraction': 'completeness_fraction',
                    'completeness_uncertainty': 'completeness_uncertainty',
                    'high_completeness_uncertainty_flag': 'high_completeness_uncertainty_flag',
                    'extinction_flag': 'extinction_flag',
                    'local_group_imputed': 'local_group_imputed',
                    'imputation_confidence': 'imputation_confidence',
                    'source_survey': 'source_survey'
                }

                # Keep only the target columns and rename them to match the database schema
                upload_df = transformed_chunk[list(db_column_mapping.keys())].rename(columns=db_column_mapping)

                # Cast integer columns to pandas Int64 so they are formatted without decimal points (.0) in the CSV
                int_cols = [
                    'dist_flag',
                    'b_band_luminosity_missing',
                    'healpix_nside64',
                    'healpix_nside512',
                    'high_completeness_uncertainty_flag',
                    'extinction_flag',
                    'local_group_imputed'
                ]
                for col in int_cols:
                    if col in upload_df.columns:
                        upload_df[col] = upload_df[col].astype('Int64')

                # Write data to StringIO buffer as Tab-Separated Values (TSV)
                upload_df.to_csv(buffer, index=False, header=False, sep="\t", na_rep="\\N")
                buffer.seek(0)

                # Execute bulk copy within the active transaction
                try:
                    db_columns = list(db_column_mapping.values())
                    columns_str = ", ".join(db_columns)
                    copy_sql = f"COPY galaxy ({columns_str}) FROM STDIN WITH CSV DELIMITER E'\\t' NULL '\\N'"

                    # Perform the fast bulk copy
                    cur.copy_expert(copy_sql, buffer)

                    # Save a checkpoint so ingestion can resume if interrupted
                    cur.execute(
                        """
                        INSERT INTO ingestion_checkpoint (chunk_index, rows_written)
                        VALUES (%s, %s)
                        ON CONFLICT (chunk_index) DO UPDATE
                        SET rows_written = EXCLUDED.rows_written, completed_at = NOW();
                        """,
                        (chunk_idx, ingested_count)
                    )

                    # Commit this chunk's data and checkpoint together atomically
                    conn.commit()
                    print(
                        f"Chunk {chunk_idx:03d} | "
                        f"Raw: {raw_count:,} | "
                        f"After quasar filter: {galaxies_count:,} (removed {raw_count - galaxies_count:,}) | "
                        f"After 1000 Mpc filter: {ingested_count:,} (removed {galaxies_count - ingested_count:,}) | "
                        f"Loaded to DB: {ingested_count:,}"
                    )

                except Exception as e:
                    conn.rollback()
                    print(f"Chunk {chunk_idx:03d} | Ingestion failed: {e}")
                    raise e

    finally:
        # Run the spatial coords update ONCE after all chunks are loaded.
        # Doing this per-chunk would scan the entire growing galaxy table every iteration
        # (O(n^2) total work). Running it once here is O(n) and far more efficient.
        try:
            print("\nRunning one-time spatial coords update (spoint) on all loaded galaxies...")
            cur.execute(
                """
                UPDATE galaxy
                SET coords = spoint(radians(ra), radians(dec))
                WHERE coords IS NULL;
                """
            )
            conn.commit()
            print("Spatial coords update complete.")
        except Exception as e:
            conn.rollback()
            print(f"Spatial coords update failed: {e}")
        finally:
            # Cleanup database connection and cursor safely
            cur.close()
            release_db_connection(conn)
            print("Database connection returned to pool.")

    print("\nIngestion finished.")
    print(f"Total raw rows processed : {total_rows:,}")
    print(f"Elapsed time             : {time.time() - start_time:.2f} seconds")


if __name__ == "__main__":
    run_ingestion()