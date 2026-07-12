from .local_group_imputer import Galaxy,register_galaxy


# ====================================================
# 2. Data: Galaxy Data

M31 = Galaxy(
    canonical_name="M31",
    ra_deg=10.684708,
    dec_deg=41.268750,
    distance_mpc=0.773,
    aliases=["M31", "Messier 31", "NGC 224", "Andromeda", "Andromeda Galaxy"]
)

M33 = Galaxy(
    canonical_name="M33",
    ra_deg=23.462042,
    dec_deg=30.660194,
    distance_mpc=0.847,
    aliases=["M33", "Messier 33", "NGC 598", "Triangulum", "Triangulum Galaxy"]
)

M32 = Galaxy(
    canonical_name="M32",
    ra_deg=10.674270,
    dec_deg=40.865170,
    distance_mpc=0.805,
    aliases=["M32", "Messier 32", "NGC 221"]
)

M110 = Galaxy(
    canonical_name="M110",
    ra_deg=10.091890,
    dec_deg=41.685310,
    distance_mpc=0.824,
    aliases=["M110", "NGC 205"]
)

LMC = Galaxy(
    canonical_name="LMC",
    ra_deg=80.894167,
    dec_deg=-69.756111,
    distance_mpc=0.050,
    aliases=["LMC", "Large Magellanic Cloud"]
)

SMC = Galaxy(
    canonical_name="SMC",
    ra_deg=13.186667,
    dec_deg=-72.828611,
    distance_mpc=0.062,
    aliases=["SMC", "Small Magellanic Cloud"]
)

NGC55 = Galaxy(
    canonical_name="NGC55",
    ra_deg=3.723333,
    dec_deg=-39.196667,
    distance_mpc=2.11,
    aliases=["NGC55"]
)

NGC300 = Galaxy(
    canonical_name="NGC300",
    ra_deg=13.722833,
    dec_deg=-37.684389,
    distance_mpc=2.02,
    aliases=["NGC300"]
)

M81 = Galaxy(
    canonical_name="M81",
    ra_deg=148.888220,
    dec_deg=69.065296,
    distance_mpc=3.63,
    aliases=["M81", "Messier 81", "NGC3031", "Bodes Galaxy"]
)

M82 = Galaxy(
    canonical_name="M82",
    ra_deg=148.968460,
    dec_deg=69.679703,
    distance_mpc=3.53,
    aliases=["M82", "Messier 82", "NGC3034", "Cigar Galaxy"]
)

CENA = Galaxy(
    canonical_name="Centaurus A",
    ra_deg=201.365063,
    dec_deg=-43.019112,
    distance_mpc=3.80,
    aliases=["Centaurus A", "NGC5128", "CenA"]
)

M101 = Galaxy(
    canonical_name="M101",
    ra_deg=210.802429,
    dec_deg=54.348750,
    distance_mpc=6.95,
    aliases=["M101", "Messier 101", "NGC5457", "Pinwheel Galaxy"]
)

NGC3109 = Galaxy(
    canonical_name="NGC3109",
    ra_deg=150.783333,
    dec_deg=-26.158056,
    distance_mpc=1.30,
    aliases=["NGC3109"]
)

LEOI = Galaxy(
    canonical_name="Leo I",
    ra_deg=152.114583,
    dec_deg=12.305833,
    distance_mpc=0.254,
    aliases=["Leo I", "Leo1"]
)

LEOII = Galaxy(
    canonical_name="Leo II",
    ra_deg=168.370833,
    dec_deg=22.151667,
    distance_mpc=0.233,
    aliases=["Leo II", "Leo2"]
)


# =======================================================

# register
register_galaxy(M31)
register_galaxy(M33)
register_galaxy(M32)
register_galaxy(M110)
register_galaxy(LMC)
register_galaxy(SMC)
register_galaxy(NGC55)
register_galaxy(NGC300)
register_galaxy(M81)
register_galaxy(M82)
register_galaxy(CENA)
register_galaxy(M101)
register_galaxy(NGC3109)
register_galaxy(LEOI)
register_galaxy(LEOII)