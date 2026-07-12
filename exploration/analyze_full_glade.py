import pandas as pd
import numpy as np
from pathlib import Path
import time

# ─────────────────────────────────────────────
# FILE & COLUMN SETUP
# ─────────────────────────────────────────────
galaxy_file = Path(r"E:\new downloads\Projects\intern react\Astronomy\Gravity Lens\data\raw\GLADE+.txt")

glade_columns = [
    'GLADE_no','PGC_no','GWGC_name','HyperLEDA_name','2MASS_name',
    'WISExSCOS_name','SDSS_DR16Q_name','object_type','RA','dec',
    'm_B','m_B_err','B_flag','M_B','m_J','m_J_err','m_H','m_H_err',
    'm_K','m_K_err','W1','W1_err','W2','W2_err','W1_flag','B_J','B_J_err',
    'z_helio','z_CMB','z_flag','v_err','z_err','d_L','d_L_err','dist_flag',
    'M_star','M_star_err','M_star_flag','BNS_merger_rate','BNS_merger_rate_err'
]

# Added z_helio to enable negative redshift and null-dL-valid-z analyses
cols_to_use = ['object_type', 'm_B', 'M_B', 'd_L', 'dist_flag', 'z_helio']

# ─────────────────────────────────────────────
# ACCUMULATORS — Previous (kept exactly as-is)
# ─────────────────────────────────────────────
total_rows = 0
type_count = {}

joint_missing = {
    'both_mb_MB_missing': 0,
    'MB_missing_mb_present': 0,
    'MB_present': 0,
}

dist_gt_2000_count = 0
dist_gt_2000_types = {}
dist_gt_2000_flags = {}

count_le_300 = 0
count_le_600 = 0

# ─────────────────────────────────────────────
# ACCUMULATORS — New (four additions)
# ─────────────────────────────────────────────

# Analysis 1: B-band missingness stratified by distance
# Tracks how many sub-300 Mpc and 300-600 Mpc galaxies
# have BOTH m_B and M_B missing — the real feature quality
# check for our working volume
b_band_missing_sub300   = 0   # d_L <= 300 AND both null
b_band_missing_300_600  = 0   # 300 < d_L <= 600 AND both null

# Analysis 2: Negative redshift inventory across full catalog
negative_z_count          = 0  # rows where z_helio < 0
negative_z_with_distance  = 0  # rows where z_helio < 0 AND d_L is not null

# Analysis 3: Null d_L but valid (non-negative) redshift available
# These are the rows where ingestion must compute d_L from z_helio
null_dL_valid_z = 0

# Analysis 4: dist_flag distribution restricted to sub-600 Mpc working volume
# Tells us what fraction of our actual working galaxies have
# high-confidence distances vs Hubble-flow-only estimates
dist_flag_sub600 = {}

# ─────────────────────────────────────────────
# CHUNK SCAN
# ─────────────────────────────────────────────
chunk_size = 2_000_000
start_time = time.time()
print(f"Starting full diagnostic scan of GLADE+ at: {start_time:.2f}")
print(f"File: {galaxy_file}\n")

for chunk_idx, chunk in enumerate(pd.read_csv(
    galaxy_file,
    sep=' ',
    names=glade_columns,
    usecols=cols_to_use,
    na_values=['null'],
    chunksize=chunk_size,
    engine='c'
)):
    total_rows += len(chunk)

    # ── Pre-compute boolean masks once per chunk ──────────────────────────────
    # Distance masks
    dL         = chunk['d_L']
    dL_valid   = dL.notna()
    mask_le300 = dL_valid & (dL <= 300)
    mask_le600 = dL_valid & (dL <= 600)
    mask_300_600 = dL_valid & (dL > 300) & (dL <= 600)
    mask_gt2000  = dL_valid & (dL > 2000)

    # B-band masks
    m_B_null = chunk['m_B'].isna()
    M_B_null = chunk['M_B'].isna()
    both_band_null = m_B_null & M_B_null

    # Redshift masks
    z         = chunk['z_helio']
    z_valid   = z.notna()
    z_neg     = z_valid & (z < 0)
    z_non_neg = z_valid & (z >= 0)

    # ── TASK 1 (existing): Object type distribution ───────────────────────────
    for k, v in chunk['object_type'].value_counts(dropna=False).items():
        type_count[k] = type_count.get(k, 0) + v

    # ── TASK 2 (existing): Joint B-band missingness across full catalog ───────
    joint_missing['both_mb_MB_missing']   += int(np.sum(both_band_null))
    joint_missing['MB_missing_mb_present'] += int(np.sum((~m_B_null) & M_B_null))
    joint_missing['MB_present']            += int(np.sum(~M_B_null))

    # ── TASK 3 (existing): High-distance corridor profile (d_L > 2000 Mpc) ───
    dist_gt_2000_count += int(np.sum(mask_gt2000))
    if np.any(mask_gt2000):
        hd = chunk[mask_gt2000]
        for k, v in hd['object_type'].value_counts().items():
            dist_gt_2000_types[k] = dist_gt_2000_types.get(k, 0) + v
        for k, v in hd['dist_flag'].value_counts().items():
            dist_gt_2000_flags[k] = dist_gt_2000_flags.get(k, 0) + v

    # ── TASK 4 (existing): Target volume galaxy counts ────────────────────────
    count_le_300 += int(np.sum(mask_le300))
    count_le_600 += int(np.sum(mask_le600))

    # ── NEW TASK A: B-band missingness stratified by distance ─────────────────
    # Sub-300 Mpc: how many galaxies in our primary working volume
    # are missing ALL B-band information?
    b_band_missing_sub300  += int(np.sum(mask_le300  & both_band_null))

    # 300–600 Mpc band: secondary working volume
    b_band_missing_300_600 += int(np.sum(mask_300_600 & both_band_null))

    # ── NEW TASK B: Negative redshift inventory ───────────────────────────────
    negative_z_count += int(np.sum(z_neg))
    # Subset: negative-z rows that also have a d_L value
    # These already have usable distances despite the blueshift
    negative_z_with_distance += int(np.sum(z_neg & dL_valid))

    # ── NEW TASK C: Null d_L with valid non-negative redshift ─────────────────
    # These are rows where ingestion must compute d_L from z_helio
    # via astropy cosmology — need to know the volume of this work
    null_dL_valid_z += int(np.sum(~dL_valid & z_non_neg))

    # ── NEW TASK D: dist_flag distribution in sub-600 Mpc working volume ──────
    # Only count dist_flag for rows that will actually enter the warehouse
    # Tells us confidence level of distances we will actually use
    if np.any(mask_le600):
        sub600_flags = chunk.loc[mask_le600, 'dist_flag'].value_counts(dropna=False)
        for k, v in sub600_flags.items():
            dist_flag_sub600[k] = dist_flag_sub600.get(k, 0) + v

    print(f"  Processed chunk {chunk_idx + 1}... cumulative rows: {total_rows:,}")

# ── end_time MUST be outside the loop ─────────────────────────────────────────
end_time = time.time()
print(f"\nScan complete in {end_time - start_time:.2f} seconds.")

# ─────────────────────────────────────────────
# REPORT
# ─────────────────────────────────────────────
SEP = "=" * 60

print(f"\n{SEP}")
print("FULL CATALOG DIAGNOSTIC REPORT — EXTENDED")
print(SEP)
print(f"Total Rows Processed : {total_rows:,}")

# ── Section 1 ─────────────────────────────────────────────────────────────────
print(f"\n{'─'*60}")
print("1. OBJECT TYPE DISTRIBUTION")
print(f"{'─'*60}")
for k, v in sorted(type_count.items(), key=lambda x: -x[1]):
    print(f"  Type {k:>4} : {v:>12,}  ({v / total_rows * 100:.3f}%)")

# ── Section 2 ─────────────────────────────────────────────────────────────────
print(f"\n{'─'*60}")
print("2. B-BAND LUMINOSITY — FULL CATALOG JOINT MISSINGNESS")
print(f"{'─'*60}")
for k, v in joint_missing.items():
    print(f"  {k:<30} : {v:>12,}  ({v / total_rows * 100:.3f}%)")

# ── Section 3 ─────────────────────────────────────────────────────────────────
print(f"\n{'─'*60}")
print("3. HIGH DISTANCE CORRIDOR PROFILE  (d_L > 2000 Mpc)")
print(f"{'─'*60}")
print(f"  Total count : {dist_gt_2000_count:,}  ({dist_gt_2000_count / total_rows * 100:.3f}%)")
print("  Object types inside corridor:")
for k, v in sorted(dist_gt_2000_types.items(), key=lambda x: -x[1]):
    print(f"    {k} : {v:,}")
print("  dist_flag values inside corridor:")
for k, v in sorted(dist_gt_2000_flags.items(), key=lambda x: -x[1]):
    print(f"    flag {k} : {v:,}")

# ── Section 4 ─────────────────────────────────────────────────────────────────
print(f"\n{'─'*60}")
print("4. TARGET VOLUME COUNTS")
print(f"{'─'*60}")
print(f"  Galaxies  d_L <= 300 Mpc : {count_le_300:>12,}")
print(f"  Galaxies  d_L <= 600 Mpc : {count_le_600:>12,}")

# ── Section 5 (NEW) ───────────────────────────────────────────────────────────
print(f"\n{'─'*60}")
print("5. B-BAND MISSINGNESS STRATIFIED BY DISTANCE  [NEW]")
print(f"{'─'*60}")
if count_le_300 > 0:
    pct_sub300 = b_band_missing_sub300 / count_le_300 * 100
    print(f"  Both m_B & M_B null  |  d_L <= 300 Mpc  : "
          f"{b_band_missing_sub300:>10,}  ({pct_sub300:.2f}% of sub-300 galaxies)")
else:
    print("  No galaxies found at d_L <= 300 Mpc")

band_300_600 = count_le_600 - count_le_300
if band_300_600 > 0:
    pct_300_600 = b_band_missing_300_600 / band_300_600 * 100
    print(f"  Both m_B & M_B null  |  300 < d_L <= 600 Mpc : "
          f"{b_band_missing_300_600:>10,}  ({pct_300_600:.2f}% of 300-600 Mpc galaxies)")
else:
    print("  No galaxies found in 300–600 Mpc band")

print(f"\n  DECISION THRESHOLD REFERENCE:")
print(f"    < 10% missing in sub-300 Mpc  →  proceed with three-path ingestion logic")
print(f"    > 20% missing in sub-300 Mpc  →  B-band feature quality problem, reassess")

# ── Section 6 (NEW) ───────────────────────────────────────────────────────────
print(f"\n{'─'*60}")
print("6. NEGATIVE REDSHIFT INVENTORY  [NEW]")
print(f"{'─'*60}")
print(f"  Total z_helio < 0                   : {negative_z_count:>10,}")
print(f"  z_helio < 0  AND  d_L not null      : {negative_z_with_distance:>10,}")
print(f"  z_helio < 0  AND  d_L is null       : {negative_z_count - negative_z_with_distance:>10,}")
print(f"\n  INTERPRETATION:")
if negative_z_count <= 15_000:
    print(f"  ✅ Count is tractable — manual NED crossmatch strategy is viable.")
    print(f"     Flag these rows with local_group_imputed = 1 during ingestion.")
elif negative_z_count <= 100_000:
    print(f"  ⚠️  Count is moderate — consider semi-automated NED batch query.")
else:
    print(f"  ❌ Count is large — manual imputation not feasible, needs new strategy.")

# ── Section 7 (NEW) ───────────────────────────────────────────────────────────
print(f"\n{'─'*60}")
print("7. NULL d_L WITH VALID REDSHIFT  (ingestion compute load)  [NEW]")
print(f"{'─'*60}")
print(f"  Rows where d_L is null AND z_helio >= 0 : {null_dL_valid_z:>10,}")
pct_compute = null_dL_valid_z / total_rows * 100
print(f"  As fraction of full catalog              : {pct_compute:.3f}%")
print(f"\n  INTERPRETATION:")
if null_dL_valid_z <= 500_000:
    print(f"  ✅ Vectorised astropy batch distance computation is fine inline.")
elif null_dL_valid_z <= 3_000_000:
    print(f"  ⚠️  Large compute batch — run as a separate offline pre-computation pass")
    print(f"     before the main ingestion loop to avoid slowing chunk writes.")
else:
    print(f"  ❌ Very large — must be a dedicated pre-computation stage, not inline.")

# ── Section 8 (NEW) ───────────────────────────────────────────────────────────
print(f"\n{'─'*60}")
print("8. DIST_FLAG DISTRIBUTION IN SUB-600 Mpc WORKING VOLUME  [NEW]")
print(f"{'─'*60}")
total_sub600_flagged = sum(dist_flag_sub600.values())
if total_sub600_flagged > 0:
    for k, v in sorted(dist_flag_sub600.items(), key=lambda x: -x[1]):
        pct = v / total_sub600_flagged * 100
        print(f"  dist_flag {k!s:>6} : {v:>10,}  ({pct:.2f}% of sub-600 Mpc galaxies)")
else:
    print("  No dist_flag data found for sub-600 Mpc galaxies.")

print(f"\n  DIST_FLAG REFERENCE (Dálya et al. 2022):")
print(f"    flag 0 : d_L from spec-z via Hubble law (low confidence beyond ~100 Mpc)")
print(f"    flag 1 : d_L from CMB-corrected redshift (standard, most common)")
print(f"    flag 2 : d_L from direct measurement (Cepheid / TRGB / SBF — highest confidence)")
print(f"    flag 3 : d_L from photometric redshift (low confidence)")

# ── Final Go / No-Go Summary ──────────────────────────────────────────────────
print(f"\n{SEP}")
print("PHASE 1 INGESTION READINESS SUMMARY")
print(SEP)
checks = {
    "B-band recoverable in sub-300 Mpc (< 10% joint missing)":
        (count_le_300 > 0) and (b_band_missing_sub300 / count_le_300 * 100 < 10),
    "Negative redshift count tractable (<= 15,000)":
        negative_z_count <= 15_000,
    "Null-dL compute load manageable (<= 3,000,000 rows)":
        null_dL_valid_z <= 3_000_000,
    "Working volume galaxies identified (sub-600 Mpc > 1M)":
        count_le_600 >= 1_000_000,
}
all_pass = True
for label, result in checks.items():
    status = "✅ PASS" if result else "❌ FAIL"
    if not result:
        all_pass = False
    print(f"  {status}  |  {label}")

print()
if all_pass:
    print("  ✅ ALL CHECKS PASSED — proceed to Phase 1 ingestion pipeline.")
else:
    print("  ❌ ONE OR MORE CHECKS FAILED — review flagged items before ingestion.")
print(SEP)