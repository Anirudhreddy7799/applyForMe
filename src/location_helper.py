"""
Dynamic location resolver.

For each job, extracts the job city/state and returns a realistic applicant
zipcode that is within ~2-hour driving distance (~30-130 miles) in the same state.

Why: makes applications look like a local/regional candidate without using
the exact same city as the employer.

For remote jobs with no clear city, falls back to the default state from config.
"""
import re
import math
import random
import logging
from typing import Optional, Tuple

log = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# City database: "city,ST" -> (latitude, longitude, zipcode, display_name)
# ~200 major US metros and suburbs
# ──────────────────────────────────────────────────────────────────────────────
CITIES = {
    # TEXAS
    "dallas,tx":         (32.7767, -96.7970, "75201", "Dallas, TX"),
    "plano,tx":          (33.0198, -96.6989, "75023", "Plano, TX"),
    "frisco,tx":         (33.1507, -96.8236, "75034", "Frisco, TX"),
    "mckinney,tx":       (33.1976, -96.6397, "75069", "McKinney, TX"),
    "allen,tx":          (33.1031, -96.6706, "75013", "Allen, TX"),
    "irving,tx":         (32.8140, -96.9489, "75038", "Irving, TX"),
    "arlington,tx":      (32.7357, -97.1081, "76010", "Arlington, TX"),
    "garland,tx":        (32.9126, -96.6389, "75040", "Garland, TX"),
    "mesquite,tx":       (32.7668, -96.5992, "75149", "Mesquite, TX"),
    "carrollton,tx":     (32.9537, -96.8903, "75006", "Carrollton, TX"),
    "richardson,tx":     (32.9483, -96.7299, "75080", "Richardson, TX"),
    "fort worth,tx":     (32.7555, -97.3308, "76102", "Fort Worth, TX"),
    "denton,tx":         (33.2148, -97.1331, "76201", "Denton, TX"),
    "lewisville,tx":     (33.0462, -96.9942, "75029", "Lewisville, TX"),
    "grapevine,tx":      (32.9343, -97.0781, "76051", "Grapevine, TX"),
    "waco,tx":           (31.5493, -97.1467, "76701", "Waco, TX"),
    "tyler,tx":          (32.3513, -95.3011, "75701", "Tyler, TX"),
    "austin,tx":         (30.2672, -97.7431, "78701", "Austin, TX"),
    "round rock,tx":     (30.5083, -97.6789, "78664", "Round Rock, TX"),
    "cedar park,tx":     (30.5052, -97.8203, "78613", "Cedar Park, TX"),
    "pflugerville,tx":   (30.4393, -97.6200, "78660", "Pflugerville, TX"),
    "georgetown,tx":     (30.6333, -97.6775, "78626", "Georgetown, TX"),
    "kyle,tx":           (29.9891, -97.8772, "78640", "Kyle, TX"),
    "houston,tx":        (29.7604, -95.3698, "77002", "Houston, TX"),
    "sugar land,tx":     (29.6196, -95.6349, "77478", "Sugar Land, TX"),
    "katy,tx":           (29.7858, -95.8245, "77449", "Katy, TX"),
    "pearland,tx":       (29.5635, -95.2860, "77581", "Pearland, TX"),
    "the woodlands,tx":  (30.1658, -95.4613, "77380", "The Woodlands, TX"),
    "spring,tx":         (30.0799, -95.4172, "77373", "Spring, TX"),
    "pasadena,tx":       (29.6911, -95.2091, "77501", "Pasadena, TX"),
    "baytown,tx":        (29.7355, -94.9774, "77520", "Baytown, TX"),
    "san antonio,tx":    (29.4241, -98.4936, "78201", "San Antonio, TX"),
    "new braunfels,tx":  (29.7030, -98.1245, "78130", "New Braunfels, TX"),
    "san marcos,tx":     (29.8833, -97.9414, "78666", "San Marcos, TX"),
    "seguin,tx":         (29.5688, -97.9641, "78155", "Seguin, TX"),
    "el paso,tx":        (31.7619, -106.4850, "79901", "El Paso, TX"),
    "lubbock,tx":        (33.5779, -101.8552, "79401", "Lubbock, TX"),
    "amarillo,tx":       (35.2220, -101.8313, "79101", "Amarillo, TX"),
    "corpus christi,tx": (27.8006, -97.3964, "78401", "Corpus Christi, TX"),

    # NEW YORK
    "new york,ny":       (40.7128, -74.0060, "10001", "New York, NY"),
    "brooklyn,ny":       (40.6782, -73.9442, "11201", "Brooklyn, NY"),
    "queens,ny":         (40.7282, -73.7949, "11354", "Queens, NY"),
    "bronx,ny":          (40.8448, -73.8648, "10451", "Bronx, NY"),
    "yonkers,ny":        (40.9312, -73.8988, "10701", "Yonkers, NY"),
    "white plains,ny":   (41.0340, -73.7629, "10601", "White Plains, NY"),
    "buffalo,ny":        (42.8864, -78.8784, "14201", "Buffalo, NY"),
    "rochester,ny":      (43.1566, -77.6088, "14601", "Rochester, NY"),
    "albany,ny":         (42.6526, -73.7562, "12201", "Albany, NY"),
    "syracuse,ny":       (43.0481, -76.1474, "13201", "Syracuse, NY"),

    # CALIFORNIA
    "los angeles,ca":    (34.0522, -118.2437, "90001", "Los Angeles, CA"),
    "san francisco,ca":  (37.7749, -122.4194, "94102", "San Francisco, CA"),
    "san jose,ca":       (37.3382, -121.8863, "95101", "San Jose, CA"),
    "oakland,ca":        (37.8044, -122.2712, "94601", "Oakland, CA"),
    "fremont,ca":        (37.5485, -121.9886, "94536", "Fremont, CA"),
    "san diego,ca":      (32.7157, -117.1611, "92101", "San Diego, CA"),
    "sacramento,ca":     (38.5816, -121.4944, "95814", "Sacramento, CA"),
    "fresno,ca":         (36.7378, -119.7871, "93701", "Fresno, CA"),
    "irvine,ca":         (33.6846, -117.8265, "92602", "Irvine, CA"),
    "santa clara,ca":    (37.3541, -121.9552, "95050", "Santa Clara, CA"),
    "sunnyvale,ca":      (37.3688, -122.0363, "94085", "Sunnyvale, CA"),

    # ILLINOIS
    "chicago,il":        (41.8781, -87.6298, "60601", "Chicago, IL"),
    "naperville,il":     (41.7508, -88.1535, "60540", "Naperville, IL"),
    "aurora,il":         (41.7606, -88.3201, "60505", "Aurora, IL"),
    "schaumburg,il":     (42.0334, -88.0834, "60173", "Schaumburg, IL"),
    "evanston,il":       (42.0451, -87.6877, "60201", "Evanston, IL"),
    "rockford,il":       (42.2711, -89.0937, "61101", "Rockford, IL"),

    # FLORIDA
    "miami,fl":          (25.7617, -80.1918, "33101", "Miami, FL"),
    "orlando,fl":        (28.5383, -81.3792, "32801", "Orlando, FL"),
    "tampa,fl":          (27.9506, -82.4572, "33601", "Tampa, FL"),
    "jacksonville,fl":   (30.3322, -81.6557, "32099", "Jacksonville, FL"),
    "fort lauderdale,fl":(26.1224, -80.1373, "33301", "Fort Lauderdale, FL"),
    "boca raton,fl":     (26.3683, -80.1289, "33427", "Boca Raton, FL"),
    "clearwater,fl":     (27.9659, -82.8001, "33755", "Clearwater, FL"),
    "st. petersburg,fl": (27.7676, -82.6403, "33701", "St. Petersburg, FL"),
    "pembroke pines,fl": (26.0075, -80.2963, "33024", "Pembroke Pines, FL"),

    # WASHINGTON
    "seattle,wa":        (47.6062, -122.3321, "98101", "Seattle, WA"),
    "bellevue,wa":       (47.6101, -122.2015, "98004", "Bellevue, WA"),
    "tacoma,wa":         (47.2529, -122.4443, "98401", "Tacoma, WA"),
    "redmond,wa":        (47.6740, -122.1215, "98052", "Redmond, WA"),
    "kirkland,wa":       (47.6815, -122.2087, "98033", "Kirkland, WA"),
    "spokane,wa":        (47.6588, -117.4260, "99201", "Spokane, WA"),

    # GEORGIA
    "atlanta,ga":        (33.7490, -84.3880, "30301", "Atlanta, GA"),
    "alpharetta,ga":     (34.0754, -84.2941, "30004", "Alpharetta, GA"),
    "marietta,ga":       (33.9526, -84.5499, "30060", "Marietta, GA"),
    "savannah,ga":       (32.0835, -81.0998, "31401", "Savannah, GA"),
    "augusta,ga":        (33.4735, -82.0105, "30901", "Augusta, GA"),

    # NORTH CAROLINA
    "charlotte,nc":      (35.2271, -80.8431, "28201", "Charlotte, NC"),
    "raleigh,nc":        (35.7796, -78.6382, "27601", "Raleigh, NC"),
    "durham,nc":         (35.9940, -78.8986, "27701", "Durham, NC"),
    "greensboro,nc":     (36.0726, -79.7920, "27401", "Greensboro, NC"),
    "cary,nc":           (35.7915, -78.7811, "27511", "Cary, NC"),

    # VIRGINIA
    "arlington,va":      (38.8816, -77.0910, "22201", "Arlington, VA"),
    "richmond,va":       (37.5407, -77.4360, "23218", "Richmond, VA"),
    "virginia beach,va": (36.8529, -75.9780, "23450", "Virginia Beach, VA"),
    "reston,va":         (38.9687, -77.3411, "20190", "Reston, VA"),
    "mclean,va":         (38.9339, -77.1773, "22101", "McLean, VA"),
    "herndon,va":        (38.9696, -77.3861, "20170", "Herndon, VA"),
    "chantilly,va":      (38.8957, -77.4317, "20151", "Chantilly, VA"),

    # ARIZONA
    "phoenix,az":        (33.4484, -112.0740, "85001", "Phoenix, AZ"),
    "scottsdale,az":     (33.4942, -111.9261, "85251", "Scottsdale, AZ"),
    "tempe,az":          (33.4255, -111.9400, "85281", "Tempe, AZ"),
    "chandler,az":       (33.3062, -111.8413, "85224", "Chandler, AZ"),
    "mesa,az":           (33.4152, -111.8315, "85201", "Mesa, AZ"),
    "gilbert,az":        (33.3528, -111.7890, "85233", "Gilbert, AZ"),
    "tucson,az":         (32.2226, -110.9747, "85701", "Tucson, AZ"),

    # COLORADO
    "denver,co":         (39.7392, -104.9903, "80201", "Denver, CO"),
    "aurora,co":         (39.7294, -104.8319, "80010", "Aurora, CO"),
    "boulder,co":        (40.0150, -105.2705, "80301", "Boulder, CO"),
    "colorado springs,co":(38.8339, -104.8214, "80901", "Colorado Springs, CO"),
    "fort collins,co":   (40.5853, -105.0844, "80521", "Fort Collins, CO"),

    # OHIO
    "columbus,oh":       (39.9612, -82.9988, "43201", "Columbus, OH"),
    "cleveland,oh":      (41.4993, -81.6944, "44101", "Cleveland, OH"),
    "cincinnati,oh":     (39.1031, -84.5120, "45201", "Cincinnati, OH"),
    "dayton,oh":         (39.7589, -84.1916, "45401", "Dayton, OH"),
    "toledo,oh":         (41.6639, -83.5552, "43601", "Toledo, OH"),

    # MICHIGAN
    "detroit,mi":        (42.3314, -83.0458, "48201", "Detroit, MI"),
    "grand rapids,mi":   (42.9634, -85.6681, "49501", "Grand Rapids, MI"),
    "ann arbor,mi":      (42.2808, -83.7430, "48101", "Ann Arbor, MI"),
    "warren,mi":         (42.5145, -83.0146, "48088", "Warren, MI"),
    "sterling heights,mi":(42.5803, -83.0302, "48310", "Sterling Heights, MI"),

    # NEW JERSEY
    "newark,nj":         (40.7357, -74.1724, "07101", "Newark, NJ"),
    "jersey city,nj":    (40.7178, -74.0431, "07302", "Jersey City, NJ"),
    "trenton,nj":        (40.2171, -74.7429, "08601", "Trenton, NJ"),
    "princeton,nj":      (40.3573, -74.6672, "08540", "Princeton, NJ"),
    "edison,nj":         (40.5187, -74.4121, "08817", "Edison, NJ"),

    # MASSACHUSETTS
    "boston,ma":         (42.3601, -71.0589, "02101", "Boston, MA"),
    "worcester,ma":      (42.2626, -71.8023, "01601", "Worcester, MA"),
    "cambridge,ma":      (42.3736, -71.1097, "02139", "Cambridge, MA"),
    "lowell,ma":         (42.6334, -71.3162, "01850", "Lowell, MA"),
    "springfield,ma":    (42.1015, -72.5898, "01101", "Springfield, MA"),

    # PENNSYLVANIA
    "philadelphia,pa":   (39.9526, -75.1652, "19101", "Philadelphia, PA"),
    "pittsburgh,pa":     (40.4406, -79.9959, "15201", "Pittsburgh, PA"),
    "allentown,pa":      (40.6023, -75.4714, "18101", "Allentown, PA"),
    "reading,pa":        (40.3356, -75.9269, "19601", "Reading, PA"),

    # MINNESOTA
    "minneapolis,mn":    (44.9778, -93.2650, "55401", "Minneapolis, MN"),
    "st. paul,mn":       (44.9537, -93.0900, "55101", "St. Paul, MN"),
    "bloomington,mn":    (44.8408, -93.3832, "55420", "Bloomington, MN"),
    "rochester,mn":      (44.0121, -92.4802, "55901", "Rochester, MN"),

    # TENNESSEE
    "nashville,tn":      (36.1627, -86.7816, "37201", "Nashville, TN"),
    "memphis,tn":        (35.1495, -90.0490, "38101", "Memphis, TN"),
    "knoxville,tn":      (35.9606, -83.9207, "37901", "Knoxville, TN"),
    "chattanooga,tn":    (35.0456, -85.3097, "37401", "Chattanooga, TN"),

    # MARYLAND
    "baltimore,md":      (39.2904, -76.6122, "21201", "Baltimore, MD"),
    "rockville,md":      (39.0840, -77.1528, "20850", "Rockville, MD"),
    "bethesda,md":       (38.9847, -77.0947, "20814", "Bethesda, MD"),
    "silver spring,md":  (38.9907, -77.0261, "20901", "Silver Spring, MD"),
    "columbia,md":       (39.2037, -76.8610, "21044", "Columbia, MD"),

    # INDIANA
    "indianapolis,in":   (39.7684, -86.1581, "46201", "Indianapolis, IN"),
    "fort wayne,in":     (41.1306, -85.1289, "46801", "Fort Wayne, IN"),
    "evansville,in":     (37.9716, -87.5711, "47701", "Evansville, IN"),

    # MISSOURI
    "st. louis,mo":      (38.6270, -90.1994, "63101", "St. Louis, MO"),
    "kansas city,mo":    (39.0997, -94.5786, "64101", "Kansas City, MO"),
    "springfield,mo":    (37.2153, -93.2982, "65801", "Springfield, MO"),

    # NEVADA
    "las vegas,nv":      (36.1699, -115.1398, "89101", "Las Vegas, NV"),
    "henderson,nv":      (36.0397, -114.9817, "89002", "Henderson, NV"),
    "reno,nv":           (39.5296, -119.8138, "89501", "Reno, NV"),
    "north las vegas,nv":(36.1989, -115.1175, "89030", "North Las Vegas, NV"),

    # OREGON
    "portland,or":       (45.5231, -122.6765, "97201", "Portland, OR"),
    "eugene,or":         (44.0521, -123.0868, "97401", "Eugene, OR"),
    "salem,or":          (44.9429, -123.0351, "97301", "Salem, OR"),
    "hillsboro,or":      (45.5229, -122.9898, "97123", "Hillsboro, OR"),
    "beaverton,or":      (45.4871, -122.8037, "97005", "Beaverton, OR"),

    # WISCONSIN
    "milwaukee,wi":      (43.0389, -87.9065, "53201", "Milwaukee, WI"),
    "madison,wi":        (43.0731, -89.4012, "53701", "Madison, WI"),
    "green bay,wi":      (44.5133, -88.0133, "54301", "Green Bay, WI"),
}

# State → default city key (fallback when job city is not in database)
STATE_DEFAULTS = {
    "TX": "plano,tx",
    "CA": "san jose,ca",
    "NY": "yonkers,ny",
    "FL": "clearwater,fl",
    "WA": "bellevue,wa",
    "IL": "naperville,il",
    "GA": "alpharetta,ga",
    "NC": "cary,nc",
    "VA": "reston,va",
    "AZ": "scottsdale,az",
    "CO": "aurora,co",
    "OH": "columbus,oh",
    "MI": "ann arbor,mi",
    "NJ": "edison,nj",
    "MA": "cambridge,ma",
    "PA": "allentown,pa",
    "MN": "bloomington,mn",
    "TN": "nashville,tn",
    "MD": "columbia,md",
    "IN": "indianapolis,in",
    "MO": "st. louis,mo",
    "NV": "henderson,nv",
    "OR": "beaverton,or",
    "WI": "madison,wi",
}

# US state name → abbreviation
STATE_NAMES = {
    "texas": "TX", "california": "CA", "new york": "NY", "florida": "FL",
    "washington": "WA", "illinois": "IL", "georgia": "GA",
    "north carolina": "NC", "virginia": "VA", "arizona": "AZ",
    "colorado": "CO", "ohio": "OH", "michigan": "MI", "new jersey": "NJ",
    "massachusetts": "MA", "pennsylvania": "PA", "minnesota": "MN",
    "tennessee": "TN", "maryland": "MD", "indiana": "IN",
    "missouri": "MO", "nevada": "NV", "oregon": "OR", "wisconsin": "WI",
}


def _haversine_miles(lat1, lon1, lat2, lon2) -> float:
    """Great-circle distance between two points in miles."""
    R = 3958.8  # Earth radius in miles
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def extract_state(location_text: str) -> Optional[str]:
    """Extract 2-letter state abbreviation from a location string."""
    if not location_text:
        return None
    text = location_text.strip()

    # Match "City, ST" or "City, ST ZIPCODE"
    m = re.search(r',\s*([A-Z]{2})(?:\s|\d|$)', text)
    if m:
        return m.group(1).upper()

    # Match full state name
    lower = text.lower()
    for name, abbr in STATE_NAMES.items():
        if name in lower:
            return abbr

    return None


def extract_city(location_text: str) -> Optional[str]:
    """Extract city name from location string."""
    if not location_text:
        return None
    # "Dallas, TX" → "Dallas"
    m = re.match(r'^([^,]+)', location_text.strip())
    if m:
        return m.group(1).strip()
    return None


def get_nearby_zipcode(job: dict, min_miles: int = 25, max_miles: int = 130) -> Tuple[str, str, str]:
    """
    Given a job dict, return (zipcode, city_display, state) for a location
    approximately 1-2 hour driving distance from the job in the same state.

    Falls back to a state default if the job city is unknown.
    Returns (zipcode, city_display, state).
    """
    location_text = job.get("location", "") or ""
    title = job.get("title", "") or ""

    # Remote job — no specific city needed, use a Texas default
    if any(w in location_text.lower() for w in ["remote", "anywhere", "united states", "usa"]):
        if not location_text or location_text.strip().lower() in ("remote", "anywhere"):
            key = STATE_DEFAULTS.get("TX", "plano,tx")
            lat, lng, zc, display = CITIES[key]
            return zc, display, "TX"

    state = extract_state(location_text)
    city_raw = extract_city(location_text)

    if not state:
        log.debug(f"Could not extract state from '{location_text}'")
        key = STATE_DEFAULTS.get("TX", "plano,tx")
        lat, lng, zc, display = CITIES[key]
        return zc, display, "TX"

    city_key = f"{city_raw.lower()},{state.lower()}" if city_raw else None

    # Find the job city's coordinates
    job_lat, job_lng = None, None
    if city_key and city_key in CITIES:
        job_lat, job_lng = CITIES[city_key][0], CITIES[city_key][1]
    else:
        # Try state default coordinates
        default_key = STATE_DEFAULTS.get(state.upper())
        if default_key and default_key in CITIES:
            job_lat, job_lng = CITIES[default_key][0], CITIES[default_key][1]

    if job_lat is None:
        log.debug(f"No coordinates for '{location_text}' — using state default")
        default_key = STATE_DEFAULTS.get(state.upper())
        if default_key and default_key in CITIES:
            lat, lng, zc, display = CITIES[default_key]
            return zc, display, state
        key = list(CITIES.keys())[0]
        lat, lng, zc, display = CITIES[key]
        return zc, display, state

    # Find all cities in the same state within [min_miles, max_miles]
    candidates = []
    for key, (lat, lng, zc, display) in CITIES.items():
        if not key.endswith(f",{state.lower()}"):
            continue
        if key == city_key:
            continue  # don't use the exact same city
        dist = _haversine_miles(job_lat, job_lng, lat, lng)
        if min_miles <= dist <= max_miles:
            candidates.append((dist, zc, display))

    if candidates:
        # Prefer distances in 40-100 mile range (sweet spot for "nearby")
        preferred = [(d, zc, disp) for d, zc, disp in candidates if 40 <= d <= 100]
        pool = preferred if preferred else candidates
        _, zc, display = random.choice(pool)
        log.debug(f"Nearby location for '{location_text}': {display} ({zc})")
        return zc, display, state

    # No candidates found — use state default
    default_key = STATE_DEFAULTS.get(state.upper())
    if default_key and default_key in CITIES:
        lat, lng, zc, display = CITIES[default_key]
        return zc, display, state

    # Final fallback
    return "75023", "Plano, TX", "TX"


def get_location_for_job(job: dict) -> dict:
    """
    Return a dict with location fields to use when filling application forms.
    Keys: city, state, zip, display
    """
    zipcode, display, state = get_nearby_zipcode(job)
    city = display.split(",")[0].strip() if "," in display else display
    return {
        "city": city,
        "state": state,
        "zip": zipcode,
        "display": display,
    }
