"""State adapters for the state rules sweep: one module per state, each a `Rules` subclass named ADAPTER (see ../README.md).
Every jurisdiction's module name is listed here; a state has an adapter once its module exists."""
import importlib
from pathlib import Path

NAMES = {
    'AL': 'alabama', 'AK': 'alaska', 'AZ': 'arizona', 'AR': 'arkansas', 'CA': 'california', 'CO': 'colorado', 'CT': 'connecticut',
    'DE': 'delaware', 'DC': 'district_of_columbia', 'FL': 'florida', 'GA': 'georgia', 'HI': 'hawaii', 'ID': 'idaho', 'IL': 'illinois',
    'IN': 'indiana', 'IA': 'iowa', 'KS': 'kansas', 'KY': 'kentucky', 'LA': 'louisiana', 'ME': 'maine', 'MD': 'maryland',
    'MA': 'massachusetts', 'MI': 'michigan', 'MN': 'minnesota', 'MS': 'mississippi', 'MO': 'missouri', 'MT': 'montana',
    'NE': 'nebraska', 'NV': 'nevada', 'NH': 'new_hampshire', 'NJ': 'new_jersey', 'NM': 'new_mexico', 'NY': 'new_york',
    'NC': 'north_carolina', 'ND': 'north_dakota', 'OH': 'ohio', 'OK': 'oklahoma', 'OR': 'oregon', 'PA': 'pennsylvania',
    'RI': 'rhode_island', 'SC': 'south_carolina', 'SD': 'south_dakota', 'TN': 'tennessee', 'TX': 'texas', 'UT': 'utah',
    'VT': 'vermont', 'VA': 'virginia', 'WA': 'washington', 'WV': 'west_virginia', 'WI': 'wisconsin', 'WY': 'wyoming',
}
HERE = Path(__file__).resolve().parent


def built() -> list[str]:
    """The states with an adapter."""
    return sorted(code for code, name in NAMES.items() if (HERE / f'{name}.py').exists())


def load(state: str):
    code = state.upper()
    if code not in NAMES or code not in built():
        raise SystemExit(f'no rules adapter for {state}; adapters: {", ".join(built())}')
    return importlib.import_module(f'rule_adapters.{NAMES[code]}').ADAPTER
