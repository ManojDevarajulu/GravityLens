import pandas as pd
from pathlib import Path

glade_columns = [
    'GLADE_no','PGC_no','GWGC_name','HyperLEDA_name','2MASS_name',
    'WISExSCOS_name','SDSS_DR16Q_name','object_type','RA','dec',
    'm_B','m_B_err','B_flag','M_B','m_J','m_J_err','m_H','m_H_err',
    'm_K','m_K_err','W1','W1_err','W2','W2_err','W1_flag','B_J','B_J_err',
    'z_helio','z_CMB','z_flag','v_err','z_err','d_L','d_L_err','dist_flag',
    'M_star','M_star_err','M_star_flag','BNS_merger_rate','BNS_merger_rate_err'
]

galaxy_file = Path(r'E:\new downloads\Projects\intern react\Astronomy\Gravity Lens\data\raw\GLADE+.txt')

print("=" * 50)
print("TEST 1: sep=' ' (single space)")
print("=" * 50)
df1 = pd.read_csv(galaxy_file, sep=' ', names=glade_columns, na_values=['null'], nrows=100)
print("Shape:", df1.shape)
print("Number of columns:", len(df1.columns))
row0 = df1.iloc[0]
print("object_type:", row0['object_type'])
print("RA:         ", row0['RA'])
print("dec:        ", row0['dec'])
print()

print("=" * 50)
print("TEST 2: sep=r'\\s+' (arbitrary whitespace)")
print("=" * 50)
df2 = pd.read_csv(galaxy_file, sep=r'\s+', names=glade_columns, na_values=['null'], nrows=100, engine='python')
print("Shape:", df2.shape)
print("Number of columns:", len(df2.columns))
row0b = df2.iloc[0]
print("object_type:", row0b['object_type'])
print("RA:         ", row0b['RA'])
print("dec:        ", row0b['dec'])
print()

print("=" * 50)
print("INVESTIGATION: Per-row column count check (sep=whitespace)")
print("=" * 50)
bad_rows = 0
with open(galaxy_file, 'r', encoding='utf-8', errors='replace') as f:
    for i, line in enumerate(f):
        if i >= 100:
            break
        ncols = len(line.strip().split())
        if ncols != 40:
            print(f"  Row {i+1}: {ncols} columns -> BAD")
            bad_rows += 1
if bad_rows == 0:
    print("  All 100 rows have exactly 40 columns. ✅")
else:
    print(f"  {bad_rows} rows are malformed. ❌")
