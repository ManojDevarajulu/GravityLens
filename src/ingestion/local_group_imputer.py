from dataclasses import dataclass, field
import re
import math
from typing import List, Union, Dict, Any

# ======================================================
# 1 Model: Galaxy Class

@dataclass
class Galaxy:
    canonical_name: str
    ra_deg: float
    dec_deg: float
    distance_mpc: float
    aliases: List[str] = field(default_factory=list)

# Registry dictionary to store normalized name variants mapping to Galaxy objects
galaxy_registry: Dict[str, Galaxy] = {}

def normalize_name(name: str) -> str:
    """
    Standardizes galaxy names for registry lookup by:
    1. Lowercasing.
    2. Stripping whitespace, hyphens, underscores, commas, and periods.
    3. Standardizing Messier catalog prefixes (messier / mes -> m).
    4. Stripping leading zeros from numeric parts (e.g. ngc0224 -> ngc224).
    """
    if not name or not isinstance(name, str):
        return ""
    
    # 1. Lowercase and strip whitespace & separators
    s = name.strip().lower()
    s = re.sub(r'[\s\-_.,]', '', s)
    
    # 3. Standardize Messier catalog prefixes
    if s.startswith('messier'):
        s = 'm' + s[7:]
    elif s.startswith('mes'):
        s = 'm' + s[3:]
        
    # 4. Strip leading zeros from numeric suffix
    # e.g., ngc0224 -> ngc224, m031 -> m31
    match = re.match(r'^([a-z]+)0+([1-9]\d*)$', s)
    if match:
        s = match.group(1) + match.group(2)
    elif re.match(r'^([a-z]+)0+$', s): # If it's just e.g. ngc0000
        s = re.match(r'^([a-z]+)0+$', s).group(1) + "0"
        
    return s

def register_galaxy(galaxy: Galaxy) -> None:
    """
    Register a Galaxy object under its canonical name and all aliases.
    Registers each variant individually in galaxy_registry.
    """
    all_names = [galaxy.canonical_name] + galaxy.aliases

    for name in all_names:
        # Collect different string variations for registration
        variants = {
            name.lower(),
            name.replace(" ", ""),
            name.replace(",", ""),
            name.replace("-", ""),
            normalize_name(name)
        }

        for variant in variants:
            if variant:
                galaxy_registry[variant] = galaxy

def calculate_angular_separation(ra1: float, dec1: float, ra2: float, dec2: float) -> float:
    """
    Computes the angular separation (in degrees) on the sky between two coordinate points
    defined by Right Ascension (RA) and Declination (Dec) in degrees.
    
    This uses the Spherical Law of Cosines. It is helpful for astronomical databases
    because it converts grid coordinate values (RA/Dec) into the actual angular separation
    (visual distance) between objects as seen from Earth.
    """
    # 1. Convert input degree values to radians as Python's standard math functions expect radians
    r_ra1 = math.radians(ra1)
    r_dec1 = math.radians(dec1)
    r_ra2 = math.radians(ra2)
    r_dec2 = math.radians(dec2)

    # 2. Apply the Spherical Law of Cosines to calculate the cosine of the angular separation
    cos_angle = (math.sin(r_dec1) * math.sin(r_dec2)) + (math.cos(r_dec1) * math.cos(r_dec2) * math.cos(r_ra2 - r_ra1))

    # 3. Clip the value to the valid range [-1.0, 1.0] to prevent potential floating point 
    # precision errors (e.g. cos_angle computing to 1.0000000000000002) from causing math.acos() to fail
    cos_angle = min(1.0, max(-1.0, cos_angle))
    
    # 4. Compute arc-cosine to get the angle in radians, and convert it back to degrees
    return math.degrees(math.acos(cos_angle))
    

def impute_local_group(
    names: Union[str, List[str]],
    ra: float = None,
    dec: float = None,
    angular_threshold_deg: float = 2.0
) -> Dict[str, Any]:
    """
    Resolves distance and catalog attributes for Local Group/Volume galaxies (especially those with negative redshifts).
    
    Imputation Strategy:
    - We cannot compute distance from negative redshift using Hubble's Law (it yields negative distance).
    - So we check a dictionary of known Local Volume galaxies.
    - If a galaxy's name is matched, we assign its ground truth distance (High Confidence).
    - If no name matches but coordinates are close to a known galaxy, we assume it is a satellite/dwarf of that galaxy (Medium Confidence).
    - Otherwise, we default to a standard 1.0 Mpc boundary fallback distance (Low Confidence).
    
    Returns:
        dict: {
            "distance_mpc": float,
            "local_group_imputed": int (1),
            "imputation_confidence": str ('high', 'medium', or 'low'),
            "matched_galaxy_name": str or None
        }
    """
    # Standardize names input into a list of strings
    if isinstance(names, str):
        name_list = [names]
    elif isinstance(names, list):
        name_list = names
    else:
        name_list = []
    
    # Tier 1: Try exact or normalized name matching
    for name in name_list:
        norm = normalize_name(name)
        if norm in galaxy_registry:
            matched_obj = galaxy_registry[norm]
            return {
                "distance_mpc": matched_obj.distance_mpc,
                "local_group_imputed": 1,
                "imputation_confidence": "high",
                "matched_galaxy_name": matched_obj.canonical_name
            }

    # Tier 2: Try sky coordinate proximity matching (if RA and Dec are provided)
    # This matches companion/satellite dwarf galaxies that are physically co-located
    if ra is not None and dec is not None:
        best_match = None
        min_separation = float('inf')
        
        # Extract unique Galaxy objects from registry (deduplicating using object memory IDs since dataclasses are unhashable)
        unique_galaxies = []
        seen_ids = set()
        for obj in galaxy_registry.values():
            if id(obj) not in seen_ids:
                seen_ids.add(id(obj))
                unique_galaxies.append(obj)
                
        # Find the physically closest known galaxy
        for obj in unique_galaxies:
            sep = calculate_angular_separation(ra, dec, obj.ra_deg, obj.dec_deg)
            if sep < min_separation:
                min_separation = sep
                best_match = obj
                
        # If the closest galaxy is within the angular threshold (e.g. 2.0 degrees), impute its distance
        if best_match and min_separation <= angular_threshold_deg:
            return {
                "distance_mpc": best_match.distance_mpc,
                "local_group_imputed": 1,
                "imputation_confidence": "medium",
                "matched_galaxy_name": best_match.canonical_name
            }
            
    # Tier 3: Fallback boundary distance for unknown local group dwarf galaxies
    return {
        "distance_mpc": 1.0,
        "local_group_imputed": 1,
        "imputation_confidence": "low",
        "matched_galaxy_name": None
    }


# ======================================================
# 3 Circular Dependency Resolution
#
# We import local_group_catalog here at the bottom of the file.
# This ensures that Galaxy and register_galaxy are fully declared when the catalog executes,
# allowing the catalog to register galaxies without causing circular import errors.
from . import local_group_catalog
