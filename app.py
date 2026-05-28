from __future__ import annotations

import html as html_lib
import io
import json
import re
import ast
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urljoin, urlparse

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup


APP_DIR = Path(__file__).resolve().parent
LEARNED_STRATEGIES_PATH = APP_DIR / "learned_extraction_strategies.json"
LEARNED_STRATEGY_VERSION = 1
LEARNED_STRATEGY_SUCCESS_RATIO = 0.75


CORE_COLUMNS = [
    "Property Name",
    "Address",
    "City",
    "Zip",
    "State",
    "Source URL",
]

OPTIONAL_COLUMNS = [
    "Total Units",
    "Owner/Manager",
    "Lease-Up/Future Community",
    "Property Type",
    "Construction Type",
    "PMS Type",
    "Student Housing",
    "Senior Living",
    "Retail/Commercial Units",
    "Affordable Units",
    "Average Property Rent",
]

OUTPUT_COLUMNS = CORE_COLUMNS + OPTIONAL_COLUMNS + ["Confidence"]

KNOWN_MANAGEMENT_COMPANIES = {
    "greystar": "Greystar",
    "asset living": "Asset Living",
    "rpm living": "RPM Living",
    "willow bridge": "Willow Bridge Property Co.",
    "cushman & wakefield": "Cushman & Wakefield",
    "lincoln property company": "Lincoln Property Company",
    "avenue5": "Avenue5 Residential",
    "avenue5 residential": "Avenue5 Residential",
    "bozzuto": "Bozzuto",
    "winnresidential": "WinnResidential",
    "winn residential": "WinnResidential",
    "live bh": "BH Management Services / Live BH",
    "bh management": "BH Management Services",
    "bh management services": "BH Management Services",
    "morgan properties": "Morgan Properties",
    "zrs apartments": "ZRS Management",
    "zrs management": "ZRS Management",
    "bell partners": "Bell Partners",
    "the michaels organization": "The Michaels Organization",
    "michaels organization": "The Michaels Organization",
    "fpi management": "FPI Management",
    "bridge property management": "Bridge Property Management",
    "highmark residential": "Highmark Residential",
    "mission rock residential": "Mission Rock Residential",
    "the bainbridge companies": "The Bainbridge Companies",
    "bainbridge companies": "The Bainbridge Companies",
    "trinity property consultants": "Trinity Property Consultants",
    "gables residential": "Gables Residential",
    "rangewater real estate": "RangeWater Real Estate",
    "rangewater": "RangeWater Real Estate",
    "kettler": "Kettler",
    "related management company": "Related Management Company",
    "harbor group management": "Harbor Group Management",
    "village green": "Village Green",
    "cardinal group management": "Cardinal Group Management",
    "ram partners": "RAM Partners",
    "drucker + falk": "Drucker + Falk",
    "drucker and falk": "Drucker + Falk",
}

KNOWN_OWNER_OPERATORS = {
    "maa": "MAA",
    "mid-america apartment communities": "MAA",
    "morgan properties": "Morgan Properties",
    "camden": "Camden Property Trust",
    "camden property trust": "Camden Property Trust",
    "equity residential": "Equity Residential",
    "avalonbay": "AvalonBay Communities",
    "avalonbay communities": "AvalonBay Communities",
    "udr": "UDR",
    "cortland": "Cortland",
    "cortland living": "Cortland",
    "morguard": "Morguard",
    "brookfield properties": "Brookfield Properties",
    "wood partners": "Wood Partners",
    "dominium": "Dominium",
    "dominium apartments": "Dominium",
    "lcor": "LCOR",
    "essex": "Essex Property Trust",
    "essex property trust": "Essex Property Trust",
    "weidner": "Weidner Apartment Homes",
    "weidner apartment homes": "Weidner Apartment Homes",
    "harbor group international": "Harbor Group International",
}

KNOWN_HOST_BRANDS = {
    "greystar.com": "Greystar",
    "maac.com": "MAA",
    "livebh.com": "Live BH",
    "morganproperties.com": "Morgan Properties",
    "camdenliving.com": "Camden Property Trust",
    "equityapartments.com": "Equity Residential",
    "avaloncommunities.com": "AvalonBay Communities",
    "udr.com": "UDR",
    "essexapartmenthomes.com": "Essex Property Trust",
    "weidner.com": "Weidner Apartment Homes",
    "assetliving.com": "Asset Living",
    "cushmanwakefield.com": "Cushman & Wakefield",
    "lpc.com": "Lincoln Property Company",
    "rpmliving.com": "RPM Living",
    "bozzuto.com": "Bozzuto",
    "morgan-properties.com": "Morgan Properties",
    "avenue5.com": "Avenue5 Residential",
    "winncompanies.com": "WinnCompanies",
    "zrsapartments.com": "ZRS Apartments",
    "bellpartnersinc.com": "Bell Partners",
    "tmo.com": "The Michaels Organization",
    "fpimgt.com": "FPI Management",
    "bridgepm.com": "Bridge Property Management",
    "cortland.com": "Cortland",
    "highmarkres.com": "Highmark Residential",
    "livunltd.com": "LIVunLtd",
    "camdenliving.com": "Camden Property Trust",
    "missionrockresidential.com": "Mission Rock Residential",
    "bainbridgecompanies.com": "The Bainbridge Companies",
    "trinity-pm.com": "Trinity Property Consultants",
    "gables.com": "Gables Residential",
    "rangewater.com": "RangeWater Real Estate",
    "kettler.com": "Kettler",
    "relatedrentals.com": "Related Management Company",
    "woodpartners.com": "Wood Partners",
    "allresco.com": "Alliance Residential",
    "dominiumapartments.com": "Dominium",
    "hgliving.com": "Harbor Group Management",
    "villagegreen.com": "Village Green",
    "cardinalgroup.com": "Cardinal Group Management",
    "morguard.com": "Morguard",
    "rampartnersllc.com": "RAM Partners",
    "druckerandfalk.com": "Drucker + Falk",
    "brookfieldproperties.com": "Brookfield Properties",
    "lcor.com": "LCOR",
    "fpamf.com": "FPA Multifamily",
    "related.com": "Related Companies",
    "liverangewater.com": "RangeWater Real Estate",
    "harborgroupint.com": "Harbor Group International",
    "gid.com": "GID",
}

KNOWN_PROPERTY_MANAGER_OVERRIDES = {
    ("the chelsea on southern apartments", "5383 southern blvd", "75240"): "Owner: KRE DFWT MONTFORT OWNER LLC; Manager: RPM Living",
    ("the chelsea on southern", "5383 southern blvd", "75240"): "Owner: KRE DFWT MONTFORT OWNER LLC; Manager: RPM Living",
}

RANKING_SOURCES = {
    "Manager": APP_DIR / "top-50-managers-2026.csv",
    "Owner": APP_DIR / "top-50-owners-2026.csv",
}

ORGANIZATION_LOOKUP_ALIASES = {
    "willow bridge property co": "willow bridge property",
    "willow bridge property company": "willow bridge property",
    "bh management services live bh": "bh management services",
    "edward rose building enterprise": "edward rose sons",
    "edward rose building enterprises": "edward rose sons",
    "edward rose buiding enterprise": "edward rose sons",
    "edward rose buiding enterprises": "edward rose sons",
    "edward rose and sons": "edward rose sons",
}

RANKING_FUZZY_MATCH_THRESHOLD = 0.88
RELATED_MAX_AJAX_PAGES = 60
RELATED_DETAIL_ENRICHMENT_LIMIT = 0
CUSHMAN_COVEO_ITEM_URI = "sitecore://web/{160B99EC-1B0C-4C8A-B357-958ABCDBB41F}?lang=en&ver=4"
CUSHMAN_COVEO_SITE_NAME = "CushmanWakefield"
CUSHMAN_COVEO_PAGE_SIZE = 1000
CUSHMAN_COVEO_OFFSET_LIMIT = 5000
CUSHMAN_COVEO_FIELDS = [
    "title",
    "propertyname",
    "navigationz32xtitle",
    "pagez32xtitle",
    "propertyid",
    "permanentid",
    "printableuri",
    "clickableuri",
    "sysuri",
    "urllink",
    "propertystreet",
    "propertycity",
    "propertystateorprovince",
    "propertypostalcode",
    "propertycountry",
    "propertytype",
    "propertylistingtype",
    "propertyparent",
]

PROPERTY_SUBPAGE_SLUGS = {
    "amenities",
    "apply",
    "availability",
    "check-availability",
    "contact",
    "contact-us",
    "floor-plans",
    "floorplans",
    "gallery",
    "neighborhood",
    "photos",
    "photos-virtual-tours",
    "reviews",
    "schedule-a-tour",
    "virtual-tours",
}

STATE_SLUGS = {
    "alabama": "AL",
    "alaska": "AK",
    "arizona": "AZ",
    "arkansas": "AR",
    "california": "CA",
    "colorado": "CO",
    "connecticut": "CT",
    "delaware": "DE",
    "florida": "FL",
    "georgia": "GA",
    "hawaii": "HI",
    "idaho": "ID",
    "illinois": "IL",
    "indiana": "IN",
    "iowa": "IA",
    "kansas": "KS",
    "kentucky": "KY",
    "louisiana": "LA",
    "maine": "ME",
    "maryland": "MD",
    "massachusetts": "MA",
    "michigan": "MI",
    "minnesota": "MN",
    "mississippi": "MS",
    "missouri": "MO",
    "montana": "MT",
    "nebraska": "NE",
    "nevada": "NV",
    "new-hampshire": "NH",
    "new-jersey": "NJ",
    "new-mexico": "NM",
    "new-york": "NY",
    "north-carolina": "NC",
    "north-dakota": "ND",
    "ohio": "OH",
    "oklahoma": "OK",
    "oregon": "OR",
    "pennsylvania": "PA",
    "rhode-island": "RI",
    "south-carolina": "SC",
    "south-dakota": "SD",
    "tennessee": "TN",
    "texas": "TX",
    "utah": "UT",
    "vermont": "VT",
    "virginia": "VA",
    "washington": "WA",
    "west-virginia": "WV",
    "wisconsin": "WI",
    "wyoming": "WY",
    "district-of-columbia": "DC",
}

for state_code in list(STATE_SLUGS.values()):
    STATE_SLUGS[state_code.lower()] = state_code

STATE_CODES = set(STATE_SLUGS.values())

ADDRESS_RE = re.compile(
    r"(?P<address>\d{1,6}\s+[A-Za-z0-9 .#'/-]+?\s+"
    r"(?:Ave|Avenue|Blvd|Boulevard|Cir|Circle|Ct|Court|Dr|Drive|Hwy|Highway|Ln|Lane|Loop|"
    r"Pkwy|Parkway|Pl|Place|Rd|Road|St|Street|Ter|Terrace|Trl|Trail|Way)\.?"
    r"(?:\s+(?:N|S|E|W|NE|NW|SE|SW|North|South|East|West))?)"
    r"[\s,]+(?P<city>[A-Za-z .'-]+?)[\s,]+(?P<state>[A-Z]{2})\s+(?P<zip>\d{5}(?:-\d{4})?)",
    re.IGNORECASE,
)

ADDRESS_FULL_STATE_RE = re.compile(
    r"(?P<address>\d{1,6}\s+[A-Za-z0-9 .#'/-]+?\s+"
    r"(?:Ave|Avenue|Blvd|Boulevard|Cir|Circle|Ct|Court|Dr|Drive|Hwy|Highway|Ln|Lane|Loop|"
    r"Pkwy|Parkway|Pl|Place|Rd|Road|St|Street|Ter|Terrace|Trl|Trail|Way)\.?"
    r"(?:\s+(?:N|S|E|W|NE|NW|SE|SW|North|South|East|West))?)"
    r"[\s,]+(?P<city>[A-Za-z .'-]+?)[\s,]+(?P<state>[A-Za-z .'-]+?)\s+(?P<zip>\d{5}(?:-\d{4})?)",
    re.IGNORECASE,
)

RENT_RE = re.compile(
    r"(?:from|starting at|starts at|rent(?:s)?(?: from)?|priced from)\s*\$?\s*([1-9]\d{2,4}(?:,\d{3})?)",
    re.IGNORECASE,
)

PRICE_RANGE_RE = re.compile(
    r"price\s+range:.*?\$?\s*([1-9]\d{2,4}(?:,\d{3})?).*?\$?\s*([1-9]\d{2,4}(?:,\d{3})?)",
    re.IGNORECASE,
)

TOTAL_UNITS_RE = re.compile(
    r"(?:total\s+units|number\s+of\s+units|unit\s+count)\D{0,30}([1-9]\d{1,4})|([1-9]\d{1,4})\s+apartment\s+homes",
    re.IGNORECASE,
)

MANAGEMENT_RE = re.compile(r"(?:managed|management)\s+by\s+([A-Z][A-Za-z0-9 &'.,-]{2,80})", re.IGNORECASE)
OWNER_RE = re.compile(r"(?:owned|ownership)\s+by\s+([A-Z][A-Za-z0-9 &'.,-]{2,80})", re.IGNORECASE)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125 Safari/537.36"
    )
}


@dataclass
class PropertyRecord:
    name: str = ""
    address: str = ""
    city: str = ""
    zip: str = ""
    state: str = ""
    source_url: str = ""
    confidence: str = "Low"
    total_units: str = ""
    owner_management: str = ""
    lease_up_future: str = ""
    property_type: str = ""
    construction_type: str = ""
    pms_type: str = ""
    student_housing: str = ""
    senior_living: str = ""
    retail_commercial_units: str = ""
    affordable_units: str = ""
    average_property_rent: str = ""
    evidence: set[str] = field(default_factory=set)

    def key(self) -> str:
        if self.address and self.zip:
            if "Cushman Coveo lease property" in self.evidence and self.source_url:
                return f"{self.name}|{self.address}|{self.zip}|{self.source_url}".lower()
            if self.name and {
                "TMO localized locations",
                "Related property card",
                "GID property card",
                "Cardinal portfolio card",
                "Cushman Coveo lease property",
            } & self.evidence:
                return f"{self.name}|{self.address}|{self.zip}".lower()
            return f"{self.address}|{self.zip}".lower()
        return f"{self.name}|{self.city}|{self.state}|{self.source_url}".lower()

    def to_row(self) -> dict[str, str]:
        return {
            "Property Name": self.name,
            "Address": self.address,
            "City": self.city,
            "Zip": normalize_zip(self.zip),
            "State": self.state,
            "Source URL": self.source_url,
            "Total Units": self.total_units,
            "Owner/Manager": self.owner_management,
            "Lease-Up/Future Community": self.lease_up_future,
            "Property Type": self.property_type,
            "Construction Type": self.construction_type,
            "PMS Type": self.pms_type,
            "Student Housing": self.student_housing,
            "Senior Living": self.senior_living,
            "Retail/Commercial Units": self.retail_commercial_units,
            "Affordable Units": self.affordable_units,
            "Average Property Rent": self.average_property_rent,
            "Confidence": self.confidence,
        }


def clean_text(value: Any) -> str:
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip(" ,|-")


def normalize_zip(value: Any) -> str:
    zip_code = clean_text(value)
    return zip_code if re.fullmatch(r"\d{5}(?:-\d{4})?", zip_code) else ""


def normalize_state(value: Any) -> str:
    state = clean_text(value)
    if not state:
        return ""
    if state.upper() in STATE_CODES:
        return state.upper()
    return STATE_SLUGS.get(state.lower().replace(" ", "-"), state.upper())


def address_match_parts(match: re.Match[str]) -> tuple[str, str, str, str]:
    return (
        clean_text(match.group("address")),
        clean_text(match.group("city")),
        normalize_state(match.group("state")),
        clean_text(match.group("zip")),
    )


def trim_entity(value: str) -> str:
    value = clean_text(value)
    value = re.split(r"\s+(?:and|with|for|to|in|on)\s+", value, maxsplit=1, flags=re.IGNORECASE)[0]
    return clean_text(value).strip(".")


def title_from_slug(slug: str) -> str:
    small_words = {"at", "of", "the", "and", "in", "on"}
    words = re.sub(r"[-_]+", " ", slug).split()
    titled = [word.upper() if word.upper() in STATE_CODES else word.capitalize() for word in words]
    return " ".join(word.lower() if i and word.lower() in small_words else word for i, word in enumerate(titled))


def normalize_url(url: str) -> str:
    url = clean_text(url)
    if not url:
        return ""
    if not re.match(r"^https?://", url, flags=re.IGNORECASE):
        url = f"https://{url}"
    parsed = urlparse(url)
    return parsed.geturl()


def canonical_portfolio_url(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.rstrip("/").lower()
    if host.endswith("assetliving.com") and path == "/case-studies":
        return f"{parsed.scheme}://{parsed.netloc}/resources/case-studies"
    if host.endswith("livebh.com") and path in {"", "/"}:
        return f"{parsed.scheme}://{parsed.netloc}/apartment-search/"
    return url


def organization_name_from_page(soup: BeautifulSoup, page_url: str) -> str:
    host = urlparse(page_url).netloc.lower().removeprefix("www.")
    if host in KNOWN_HOST_BRANDS:
        return KNOWN_HOST_BRANDS[host]

    candidates: list[str] = []
    for selector in [
        ("meta", {"property": "og:site_name"}),
        ("meta", {"name": "application-name"}),
        ("meta", {"property": "og:title"}),
    ]:
        tag = soup.find(*selector)
        if tag and tag.get("content"):
            candidates.append(clean_text(tag.get("content")))
    if soup.title and soup.title.string:
        candidates.append(clean_text(soup.title.string))

    for candidate in candidates:
        parts = [clean_text(part) for part in re.split(r"\s+[|:-]\s+", candidate) if clean_text(part)]
        cleaned_parts: list[str] = []
        for part in parts:
            part = html_lib.unescape(part)
            part = re.sub(r"\b(our communities|find your home|apartments|homes)\b", "", part, flags=re.IGNORECASE)
            part = clean_text(part)
            if part and not re.search(r"\b(search|for rent|rent near you)\b", part, re.IGNORECASE):
                cleaned_parts.append(part)
        if cleaned_parts:
            return cleaned_parts[-1]

    domain = host.split(".")[0] if host else "portfolio"
    return title_from_slug(domain)


def export_basename(org_name: str) -> str:
    base = re.sub(
        r"\b(property|properties|management|company|communities|apartments|residential|realty)\b",
        "",
        org_name,
        flags=re.IGNORECASE,
    )
    slug = re.sub(r"[^a-z0-9]+", "_", base.lower()).strip("_")
    return f"{slug or 'portfolio'}_portfolio_discovery"


def organization_relationship_label(org_name: str, page_text: str) -> str:
    lowered = page_text.lower()
    known_owner_operator = KNOWN_OWNER_OPERATORS.get(org_name.lower())
    if known_owner_operator:
        return f"Owner/Manager: {known_owner_operator}"
    if org_name.lower() == "bozzuto":
        return "Manager: Bozzuto; Owner: not public on page"
    known_manager = KNOWN_MANAGEMENT_COMPANIES.get(org_name.lower())
    if known_manager:
        return f"Manager: {known_manager}; Owner: not public on page"
    if re.search(r"property management|management company|managed by|manages\b|third[- ]party management", lowered) or re.search(
        r"\b(property|management|residential|realty)\b", org_name, re.IGNORECASE
    ):
        return f"Manager: {org_name}; Owner: not public on page"
    if re.search(r"\bowner\b|\bowned\b|ownership|investment portfolio|acquisitions", lowered):
        return f"Owner: {org_name}; Manager: not public on page"
    return f"Organization: {org_name}; owner/manager role not public on page"


@st.cache_data(show_spinner=False, ttl=900)
def fetch_url(url: str) -> tuple[str, str]:
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    return response.text, response.url


def soup_for(url: str) -> tuple[BeautifulSoup, str]:
    html, final_url = fetch_url(url)
    return BeautifulSoup(html, "html.parser"), final_url


@st.cache_data(show_spinner=False, ttl=900)
def fetch_repli360_listing(script_url: str, referer_url: str) -> str:
    script_text, _ = fetch_url(script_url)
    community_match = re.search(r"var\s+communityID\s*=\s*'([^']+)'", script_text)
    if not community_match:
        return ""

    body = {
        "community_id": community_match.group(1),
        "return": "false",
        "initial_step": "0",
        "resultType": "community",
        "templte_type": "1",
        "template_one_view": "",
        "favorite_list": "",
        "favorite_unit_list": "",
        "fevoriteSiteTab": "false",
    }
    response = requests.post(
        "https://app.repli360.com/admin/community_list_by_filter",
        data=body,
        headers={**HEADERS, "Referer": referer_url},
        timeout=30,
    )
    response.raise_for_status()

    try:
        payload = response.json()
    except ValueError:
        payload = json.loads(response.text)
    return str(payload.get("str") or "")


def iter_jsonld_values(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if "@graph" in value:
            found.extend(iter_jsonld_values(value["@graph"]))
        found.append(value)
    elif isinstance(value, list):
        for item in value:
            found.extend(iter_jsonld_values(item))
    return found


def is_name_candidate(value: str) -> bool:
    name = clean_text(value)
    if not name or len(name) < 2 or len(name) > 90:
        return False
    if re.search(
        r"\b(?:visit|view|website|search|sort by|filter|apply|availability|floor plans?|contact|tour|directions)\b",
        name,
        re.IGNORECASE,
    ):
        return False
    if re.search(r"\d{3}[-.)\s]\d{3}", name) or ADDRESS_RE.search(name) or ADDRESS_FULL_STATE_RE.search(name):
        return False
    return True


def name_from_container(container: Any, address: str = "") -> str:
    if hasattr(container, "select"):
        for selector in ["h1", "h2", "h3", "h4", ".name", "[class*='name']", "[class*='title']"]:
            for element in container.select(selector):
                candidate = clean_text(element.get_text(" ", strip=True))
                if is_name_candidate(candidate):
                    return candidate

    text = clean_text(container.get_text(" | ", strip=True) if hasattr(container, "get_text") else "")
    if address and address in text:
        before_address = text.split(address, 1)[0]
        pieces = [clean_text(piece) for piece in before_address.split("|")]
        for piece in reversed(pieces):
            if piece.lower() != "featured" and is_name_candidate(piece):
                return piece

    if hasattr(container, "find_all"):
        for link in container.find_all("a", href=True):
            candidate = clean_text(link.get_text(" ", strip=True))
            if is_name_candidate(candidate):
                return candidate
    return ""


def first_structured_value(value: Any) -> Any:
    if isinstance(value, list):
        return next((item for item in value if clean_text(item) or isinstance(item, dict)), "")
    return value


def structured_text(value: Any) -> str:
    value = first_structured_value(value)
    if isinstance(value, dict):
        return ""
    return clean_text(value)


def structured_address_parts(value: Any) -> tuple[str, str, str, str]:
    value = first_structured_value(value)
    if isinstance(value, dict):
        address = clean_text(
            value.get("streetAddress")
            or value.get("street_address")
            or value.get("address1")
            or value.get("addressLine1")
            or value.get("line1")
        )
        city = clean_text(value.get("addressLocality") or value.get("city") or value.get("locality"))
        state = normalize_state(value.get("addressRegion") or value.get("state") or value.get("region"))
        zip_code = normalize_zip(value.get("postalCode") or value.get("zip") or value.get("zipcode") or value.get("postal_code"))
        return address, city, state, zip_code

    address_text = clean_text(value)
    address, city, state, zip_code = address_parts(address_text)
    if city or state or zip_code:
        return address, city, state, zip_code
    return address_text, "", "", ""


def first_key_value(value: dict[str, Any], keys: list[str]) -> Any:
    lowered = {str(key).lower(): key for key in value.keys()}
    for key in keys:
        actual_key = lowered.get(key.lower())
        if actual_key is not None:
            found = value.get(actual_key)
            if clean_text(found) or isinstance(found, (dict, list)):
                return found
    return ""


def record_from_structured_dict(value: dict[str, Any], page_url: str, evidence_label: str) -> PropertyRecord | None:
    address_value = first_key_value(
        value,
        [
            "address",
            "streetAddress",
            "street_address",
            "property_address",
            "address1",
            "addressLine1",
            "line1",
            "fullAddress",
        ],
    )
    address, city, state, zip_code = structured_address_parts(address_value)
    city = city or structured_text(first_key_value(value, ["city", "addressLocality", "property_city", "locality", "marketCity"]))
    state = state or normalize_state(first_key_value(value, ["state", "addressRegion", "property_state", "region", "province"]))
    zip_code = zip_code or normalize_zip(first_key_value(value, ["zip", "zipcode", "postalCode", "postal_code", "property_zip"]))
    name = structured_text(
        first_key_value(
            value,
            [
                "name",
                "property_name",
                "propertyName",
                "community_name",
                "communityName",
                "title",
                "displayName",
                "display_name",
                "buildingName",
            ],
        )
    )
    source_url = structured_text(
        first_key_value(
            value,
            [
                "url",
                "href",
                "link",
                "website",
                "property_url",
                "propertyUrl",
                "community_url",
                "detailUrl",
                "detail_url",
                "slug",
            ],
        )
    )
    if source_url and not re.match(r"^https?://", source_url, re.IGNORECASE):
        source_url = urljoin(page_url, source_url)
    source_url = property_root_url(source_url) if source_url else page_url

    total_units = structured_text(
        first_key_value(
            value,
            ["total_units", "totalUnits", "unit_count", "unitCount", "units", "numberOfUnits", "number_of_units"],
        )
    )
    if total_units:
        units_match = re.search(r"([1-9]\d{1,4})", total_units.replace(",", ""))
        total_units = units_match.group(1) if units_match else ""
    rent = structured_text(first_key_value(value, ["priceRange", "rent", "startingRent", "minRent", "minimumRent"]))
    if rent and rent.isdigit():
        rent = f"${rent}"

    has_location = bool(address or (city and state) or zip_code)
    has_property_signal = bool(address or total_units or re.search(r"property|community|apartment|residence|building", " ".join(value.keys()), re.IGNORECASE))
    if not (name and has_location and has_property_signal):
        return None

    record = PropertyRecord(
        name=name,
        address=address,
        city=city,
        state=state,
        zip=zip_code,
        source_url=source_url,
        confidence="High" if address and city and state else "Medium",
        total_units=total_units,
        average_property_rent=rent,
        property_type="MDU / Multi-Family",
        evidence={evidence_label},
    )
    return record


def walk_structured_records(value: Any, page_url: str, evidence_label: str, records: list[PropertyRecord]) -> None:
    if isinstance(value, dict):
        record = record_from_structured_dict(value, page_url, evidence_label)
        if record:
            records.append(record)
        for child in value.values():
            walk_structured_records(child, page_url, evidence_label, records)
    elif isinstance(value, list):
        for child in value:
            walk_structured_records(child, page_url, evidence_label, records)


def parse_jsonld_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for script in soup.find_all("script", type=lambda value: value and "ld+json" in value.lower()):
        raw = script.string or script.get_text(" ", strip=True)
        if not raw:
            continue
        try:
            values = iter_jsonld_values(json.loads(raw))
        except json.JSONDecodeError:
            continue

        for value in values:
            schema_type = value.get("@type", "")
            schema_types = schema_type if isinstance(schema_type, list) else [schema_type]
            if not any(str(item).lower() in {"apartmentcomplex", "residence", "localbusiness"} for item in schema_types):
                continue

            address_value = value.get("address") or {}
            if isinstance(address_value, list):
                address_value = address_value[0] if address_value else {}
            if not isinstance(address_value, dict):
                address_value = {}

            record = PropertyRecord(
                name=clean_text(value.get("name")),
                address=clean_text(address_value.get("streetAddress")),
                city=clean_text(address_value.get("addressLocality")),
                state=clean_text(address_value.get("addressRegion")).upper(),
                zip=clean_text(address_value.get("postalCode")),
                source_url=clean_text(value.get("url")) or page_url,
                confidence="High",
                total_units=clean_text(value.get("numberOfRooms") or value.get("numberOfUnits")),
                average_property_rent=clean_text(value.get("priceRange")),
                evidence={"JSON-LD"},
            )
            if record.name or record.address:
                records.append(record)
    return records


def structured_dom_value(element: Any) -> str:
    if element.name == "meta":
        return clean_text(element.get("content"))
    if element.name in {"a", "area", "link"}:
        return clean_text(element.get("href") or element.get("content"))
    if element.name in {"img", "source", "iframe"}:
        return clean_text(element.get("src") or element.get("data-src") or element.get("alt"))
    if element.name == "time":
        return clean_text(element.get("datetime") or element.get_text(" ", strip=True))
    return clean_text(element.get("content") or element.get("value") or element.get_text(" ", strip=True))


def parse_html_microdata_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    schema_pattern = re.compile(r"schema\.org/(?:ApartmentComplex|Residence|LocalBusiness|Place|Product)", re.IGNORECASE)
    for item in soup.select("[itemscope]"):
        item_type = clean_text(item.get("itemtype"))
        if item_type and not schema_pattern.search(item_type):
            continue
        values: dict[str, Any] = {}
        for prop_element in item.find_all(attrs={"itemprop": True}):
            if prop_element is not item and prop_element.find_parent(attrs={"itemscope": True}) not in {item, None}:
                continue
            prop_names = clean_text(prop_element.get("itemprop")).split()
            if not prop_names:
                continue
            if prop_element.has_attr("itemscope"):
                prop_value: Any = {}
                for child in prop_element.find_all(attrs={"itemprop": True}):
                    if child is prop_element:
                        continue
                    for child_prop in clean_text(child.get("itemprop")).split():
                        prop_value.setdefault(child_prop, []).append(structured_dom_value(child))
            else:
                prop_value = structured_dom_value(prop_element)
            for prop_name in prop_names:
                existing = values.get(prop_name)
                if existing is None:
                    values[prop_name] = prop_value
                elif isinstance(existing, list):
                    existing.append(prop_value)
                else:
                    values[prop_name] = [existing, prop_value]
        record = record_from_structured_dict(values, page_url, "HTML microdata")
        if record:
            records.append(record)
    return records


def rdfa_prop_name(value: str) -> str:
    value = clean_text(value).split()[0] if clean_text(value) else ""
    return value.rsplit(":", 1)[-1]


def parse_rdfa_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    type_pattern = re.compile(r"ApartmentComplex|Residence|LocalBusiness|Place|Product|schema:Apartment", re.IGNORECASE)
    for item in soup.select("[typeof]"):
        type_value = clean_text(item.get("typeof"))
        if type_value and not type_pattern.search(type_value):
            continue
        values: dict[str, Any] = {}
        for prop_element in item.find_all(attrs={"property": True}):
            if prop_element is not item and prop_element.find_parent(attrs={"typeof": True}) not in {item, None}:
                continue
            prop_name = rdfa_prop_name(prop_element.get("property"))
            if not prop_name:
                continue
            prop_value = structured_dom_value(prop_element)
            existing = values.get(prop_name)
            if existing is None:
                values[prop_name] = prop_value
            elif isinstance(existing, list):
                existing.append(prop_value)
            else:
                values[prop_name] = [existing, prop_value]
        record = record_from_structured_dict(values, page_url, "RDFa structured data")
        if record:
            records.append(record)
    return records


def extract_balanced_js_literal(text: str, start_index: int) -> str:
    while start_index < len(text) and text[start_index].isspace():
        start_index += 1
    if start_index >= len(text) or text[start_index] not in "{[":
        return ""
    opener = text[start_index]
    closer = "}" if opener == "{" else "]"
    stack = [closer]
    quote = ""
    escaped = False
    for index in range(start_index + 1, len(text)):
        char = text[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            continue
        if char in {"'", '"', "`"}:
            quote = char
            continue
        if char in "{[":
            stack.append("}" if char == "{" else "]")
        elif stack and char == stack[-1]:
            stack.pop()
            if not stack:
                return text[start_index : index + 1]
    return ""


def strip_js_comments(value: str) -> str:
    value = re.sub(r"/\*.*?\*/", "", value, flags=re.S)
    value = re.sub(r"(?m)^\s*//.*$", "", value)
    return value


def parse_jsonish_value(value: str) -> Any:
    value = html_lib.unescape(strip_js_comments(value)).strip().rstrip(";")
    for candidate in [value, re.sub(r",\s*([}\]])", r"\1", value)]:
        try:
            return json.loads(candidate)
        except Exception:
            pass
    normalized = re.sub(r"([{,]\s*)([A-Za-z_$][\w$-]*)\s*:", r'\1"\2":', value)
    normalized = re.sub(r",\s*([}\]])", r"\1", normalized)
    try:
        return json.loads(normalized)
    except Exception:
        pass
    pythonish = re.sub(r"\btrue\b", "True", value, flags=re.IGNORECASE)
    pythonish = re.sub(r"\bfalse\b", "False", pythonish, flags=re.IGNORECASE)
    pythonish = re.sub(r"\bnull\b|\bundefined\b", "None", pythonish, flags=re.IGNORECASE)
    try:
        return ast.literal_eval(pythonish)
    except Exception:
        return None


def script_json_candidates(script_text: str) -> list[tuple[str, str]]:
    candidates: list[tuple[str, str]] = []
    assignment_names = [
        r"window\.__PRELOADED_STATE__",
        r"window\.__REACT_QUERY_STATE__",
        r"window\.__NUXT__",
        r"window\.__APOLLO_STATE__",
        r"window\.__REDUX_STATE__",
        r"window\.__INITIAL_STATE__",
        r"window\.__NEXT_DATA__",
        r"window\.__APP_INITIAL_STATE__",
        r"__INITIAL_STATE__",
        r"__NEXT_DATA__",
    ]
    for pattern in assignment_names:
        for match in re.finditer(rf"{pattern}\s*=\s*", script_text):
            literal = extract_balanced_js_literal(script_text, match.end())
            if literal:
                candidates.append((literal, "Inline JS state object"))

    array_names = r"properties|communities|apartments|locations|markers|mapData|propertyData|searchProperties|searchResults|listings|initialProperties|pageProps|props"
    for match in re.finditer(rf"(?:var|let|const)\s+(?:{array_names})\s*=\s*", script_text, re.IGNORECASE):
        literal = extract_balanced_js_literal(script_text, match.end())
        if literal:
            candidates.append((literal, "Inline JS property array"))
    return candidates


def parse_inline_js_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for script in soup.find_all("script"):
        raw = script.string or script.get_text("", strip=True)
        if not raw or ("{" not in raw and "[" not in raw):
            continue
        script_type = clean_text(script.get("type"))
        if script_type and "ld+json" in script_type.lower():
            continue
        if script_type and "json" in script_type.lower():
            parsed = parse_jsonish_value(raw)
            if parsed is not None:
                walk_structured_records(parsed, page_url, "Inline JSON script data", records)
        for literal, evidence_label in script_json_candidates(raw):
            parsed = parse_jsonish_value(literal)
            if parsed is not None:
                walk_structured_records(parsed, page_url, evidence_label, records)
    return records


def record_from_html_fragment(value: str, page_url: str, evidence_label: str) -> PropertyRecord | None:
    fragment_soup = BeautifulSoup(html_lib.unescape(value), "html.parser")
    text = clean_text(fragment_soup.get_text(" | ", strip=True))
    match = ADDRESS_RE.search(text) or ADDRESS_FULL_STATE_RE.search(text)
    if not match:
        return None
    address, city, state, zip_code = address_match_parts(match)
    name = name_from_container(fragment_soup, address)
    if not name:
        before_address = text.split(address, 1)[0]
        pieces = [clean_text(piece) for piece in before_address.split("|")]
        name = next((piece for piece in reversed(pieces) if is_name_candidate(piece)), "")
    source_link = fragment_soup.find("a", href=True)
    source_url = urljoin(page_url, clean_text(source_link.get("href"))) if source_link else page_url
    return PropertyRecord(
        name=name,
        address=address,
        city=city,
        state=state,
        zip=zip_code,
        source_url=source_url,
        confidence="High" if name else "Medium",
        property_type="MDU / Multi-Family",
        evidence={evidence_label},
    )


def parse_map_payload_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    script_text = "\n".join(script.get_text("\n", strip=True) for script in soup.find_all("script"))
    if not re.search(r"mapbox|leaflet|L\.map|arcgis|openstreetmap|marker|coordinates|longitude|latitude", script_text, re.IGNORECASE):
        return records
    for literal, _ in script_json_candidates(script_text):
        parsed = parse_jsonish_value(literal)
        if parsed is not None:
            walk_structured_records(parsed, page_url, "Map embedded property data", records)

    for html_match in re.finditer(r"(?is)(?:popup|popupContent|description|content|html)\s*:\s*(['\"])(.*?)\1", script_text):
        record = record_from_html_fragment(html_match.group(2), page_url, "Map embedded property data")
        if record:
            records.append(record)
    return records


def parse_tabular_records(df: pd.DataFrame, page_url: str, evidence_label: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    if df.empty:
        return records
    for row in df.fillna("").to_dict(orient="records"):
        normalized_row = {clean_text(key): value for key, value in row.items()}
        record = record_from_structured_dict(normalized_row, page_url, evidence_label)
        if record:
            records.append(record)
    return records


def parse_download_link_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    page_host = urlparse(page_url).netloc.lower()
    candidate_urls: list[str] = []
    for link in soup.find_all("a", href=True):
        href = clean_text(link.get("href"))
        label = clean_text(link.get_text(" ", strip=True))
        if not href or not re.search(r"\.(?:csv|xlsx?|json)(?:[?#].*)?$", href, re.IGNORECASE):
            continue
        download_url = urljoin(page_url, href)
        parsed = urlparse(download_url)
        if parsed.netloc.lower() != page_host:
            continue
        if not re.search(r"property|properties|portfolio|community|communities|apartment|data|download", f"{parsed.path} {label}", re.IGNORECASE):
            continue
        candidate_urls.append(download_url)

    for download_url in dict.fromkeys(candidate_urls[:5]):
        lower_path = urlparse(download_url).path.lower()
        try:
            if lower_path.endswith(".json"):
                raw, _ = fetch_url(download_url)
                payload = parse_jsonish_value(raw)
                if payload is not None:
                    walk_structured_records(payload, download_url, "Downloadable JSON data", records)
            elif lower_path.endswith(".csv"):
                response = requests.get(download_url, headers=HEADERS, timeout=20)
                response.raise_for_status()
                records.extend(parse_tabular_records(pd.read_csv(io.StringIO(response.text)), download_url, "Downloadable CSV data"))
            elif lower_path.endswith((".xlsx", ".xls")):
                response = requests.get(download_url, headers=HEADERS, timeout=20)
                response.raise_for_status()
                records.extend(parse_tabular_records(pd.read_excel(io.BytesIO(response.content)), download_url, "Downloadable Excel data"))
        except Exception:
            continue
    return records


def discovered_api_urls(soup: BeautifulSoup, page_url: str) -> list[str]:
    page_host = urlparse(page_url).netloc.lower()
    script_text = "\n".join(script.get_text("\n", strip=True) for script in soup.find_all("script"))
    script_text += "\n" + "\n".join(clean_text(script.get("src")) for script in soup.find_all("script", src=True))
    pattern = re.compile(
        r"""["'](?P<url>[^"']*(?:api/properties|api/communities|properties\.json|communities\.json|apartments\.json|graphql|searchProperties|propertySearch)[^"']*)["']""",
        re.IGNORECASE,
    )
    urls: list[str] = []
    for match in pattern.finditer(script_text):
        candidate = html_lib.unescape(match.group("url"))
        if candidate.startswith(("data:", "javascript:")) or candidate.lower().endswith((".js", ".css", ".png", ".jpg", ".svg")):
            continue
        api_url = urljoin(page_url, candidate)
        parsed = urlparse(api_url)
        if parsed.scheme not in {"http", "https"}:
            continue
        if parsed.netloc.lower() != page_host:
            continue
        if "graphql" in parsed.path.lower() and not parsed.query:
            continue
        urls.append(api_url)
    return list(dict.fromkeys(urls))[:8]


def parse_discovered_api_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for api_url in discovered_api_urls(soup, page_url):
        try:
            response = requests.get(api_url, headers={**HEADERS, "Accept": "application/json"}, timeout=20)
            response.raise_for_status()
        except Exception:
            continue
        content_type = response.headers.get("content-type", "")
        if "json" not in content_type.lower() and not response.text.lstrip().startswith(("{", "[")):
            continue
        payload = parse_jsonish_value(response.text)
        if payload is not None:
            walk_structured_records(payload, api_url, "Discovered REST property API", records)
    return records


def parse_visible_address_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    text = soup.get_text("\n", strip=True)
    matches = list(ADDRESS_RE.finditer(text)) + list(ADDRESS_FULL_STATE_RE.finditer(text))
    seen: set[str] = set()
    for match in matches:
        address, city, state, zip_code = address_match_parts(match)
        key = f"{address}|{zip_code}".lower()
        if key in seen:
            continue
        seen.add(key)
        name = ""
        for parent in soup.find_all(string=re.compile(re.escape(match.group("address")), re.IGNORECASE)):
            container = parent.find_parent(["article", "li", "section", "div"]) if hasattr(parent, "find_parent") else None
            if container:
                name = name_from_container(container, address)
            if name:
                break
        records.append(
            PropertyRecord(
                name=name,
                address=address,
                city=city,
                state=state,
                zip=zip_code,
                source_url=page_url,
                confidence="Medium" if name else "Low",
                evidence={"Visible address"},
            )
        )
    return records


def parse_listing_card_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    for container in soup.find_all(["article", "li", "section", "div"]):
        text = clean_text(container.get_text(" ", strip=True))
        if len(text) < 20 or len(text) > 1500:
            continue
        match = ADDRESS_RE.search(text) or ADDRESS_FULL_STATE_RE.search(text)
        if not match:
            continue
        address, city, state, zip_code = address_match_parts(match)

        link = container.find("a", href=True)
        name = name_from_container(container, address)
        source_url = urljoin(page_url, clean_text(link.get("href")) if link else page_url)
        key = f"{address}|{zip_code}|{source_url}".lower()
        if key in seen:
            continue
        seen.add(key)
        records.append(
            PropertyRecord(
                name=name,
                address=address,
                city=city,
                state=state,
                zip=zip_code,
                source_url=source_url,
                confidence="High" if name and source_url != page_url else "Medium",
                property_type="MDU / Multi-Family",
                evidence={"Listing card address"},
            )
        )
    return records


def parse_table_layout_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for table in soup.find_all("table"):
        header_cells = table.find_all("th")
        headers = [clean_text(cell.get_text(" ", strip=True)) for cell in header_cells]
        if not headers:
            first_row = table.find("tr")
            headers = [clean_text(cell.get_text(" ", strip=True)) for cell in first_row.find_all(["td", "th"])] if first_row else []
        if not headers or not re.search(r"property|community|name|address|city|state", " ".join(headers), re.IGNORECASE):
            continue
        for row in table.find_all("tr")[1:]:
            cells = row.find_all(["td", "th"])
            if len(cells) < 2:
                continue
            values: dict[str, Any] = {}
            for header, cell in zip(headers, cells):
                key = header or f"column_{len(values)}"
                link = cell.find("a", href=True)
                values[key] = clean_text(cell.get_text(" ", strip=True))
                if link and re.search(r"property|community|name|website|url|link", key, re.IGNORECASE):
                    values["url"] = urljoin(page_url, clean_text(link.get("href")))
            record = record_from_structured_dict(values, page_url, "Table property layout")
            if record:
                records.append(record)
    return records


def parse_repeated_listing_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    for container in soup.find_all(["article", "li", "section", "div"]):
        class_text = " ".join(container.get("class", []))
        if container.find_parent(["header", "footer", "nav"]):
            continue
        if not re.search(r"card|listing|result|property|community|apartment|portfolio", class_text, re.IGNORECASE):
            continue
        text = clean_text(container.get_text(" ", strip=True))
        if len(text) < 12 or len(text) > 700 or ADDRESS_RE.search(text) or ADDRESS_FULL_STATE_RE.search(text):
            continue
        title_node = container.select_one("[class*='title'], [class*='name'], h2, h3, h4")
        location_node = container.select_one("[class*='location'], [class*='city'], [class*='market']")
        if not title_node or not location_node:
            continue
        location_text = clean_text(location_node.get_text(" ", strip=True))
        location_match = re.search(r"\b(?P<city>[A-Za-z .'-]{2,40}),\s*(?P<state>[A-Z]{2})\b", location_text)
        if not location_match:
            continue
        link = container.find("a", href=True)
        if not link:
            continue
        source_url = property_root_url(urljoin(page_url, clean_text(link.get("href"))))
        name = clean_text(title_node.get_text(" ", strip=True))
        city = clean_text(location_match.group("city"))
        state = normalize_state(location_match.group("state"))
        if not name or state not in STATE_CODES:
            continue
        key = f"{source_url}|{name}|{city}|{state}".lower()
        if key in seen:
            continue
        seen.add(key)
        records.append(
            PropertyRecord(
                name=name,
                city=city,
                state=state,
                source_url=source_url,
                confidence="Medium",
                property_type="MDU / Multi-Family",
                evidence={"Repeated listing card"},
            )
        )
    return records


def parse_portfolio_link_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    for link in soup.find_all("a", href=True):
        href = clean_text(link.get("href"))
        if not href or href.startswith(("#", "mailto:", "tel:")):
            continue
        source_url = property_root_url(urljoin(page_url, href))
        parsed = urlparse(source_url)
        if parsed.netloc.lower() != urlparse(page_url).netloc.lower():
            continue
        if source_url in seen:
            continue
        record = parse_property_from_path(source_url)
        if not record:
            continue
        label = clean_text(link.get_text(" ", strip=True))
        if label and len(label) <= 80 and not re.search(r"view|learn|apply|availability|floor|contact|tour", label, re.IGNORECASE):
            record.name = label
        record.source_url = source_url
        record.property_type = record.property_type or "MDU / Multi-Family"
        record.evidence = {"Portfolio page link"}
        seen.add(source_url)
        records.append(record)
    return records


def parse_external_community_link_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    page_host = urlparse(page_url).netloc.lower()
    excluded_hosts = {"maps.app.goo.gl", "app.junipersquare.com", "www.linkedin.com", "linkedin.com"}
    for link in soup.find_all("a", href=True):
        href = clean_text(link.get("href"))
        if not href or href.startswith(("#", "mailto:", "tel:")):
            continue
        source_url = property_root_url(normalize_url(urljoin(page_url, href)))
        parsed = urlparse(source_url)
        host = parsed.netloc.lower()
        if not host or host == page_host or host in excluded_hosts:
            continue

        title_node = link.select_one(".communities__card-title")
        location_node = link.select_one(".communities__card-location")
        if title_node and location_node:
            name = clean_text(title_node.get_text(" ", strip=True))
            location = clean_text(location_node.get_text(" ", strip=True))
            location_match = re.match(r"(?P<city>[A-Za-z .'-]+?),\s*(?P<state>[A-Z]{2})$", location)
            if not location_match:
                continue
            city = clean_text(location_match.group("city"))
            state = normalize_state(location_match.group("state"))
        else:
            label = clean_text(link.get_text(" ", strip=True))
            label = re.sub(r"^View\s+Community\s+", "", label, flags=re.IGNORECASE).strip()
            match = re.match(r"(?P<name>.+)\s+(?P<city>[A-Za-z .'-]+?),\s*(?P<state>[A-Z]{2})$", label)
            if not match:
                continue
            name = clean_text(match.group("name"))
            city = clean_text(match.group("city"))
            state = normalize_state(match.group("state"))
        if not name or not city or state not in STATE_CODES:
            continue

        key = source_url.lower()
        if key in seen:
            continue
        seen.add(key)
        records.append(
            PropertyRecord(
                name=name,
                city=city,
                state=state,
                source_url=source_url,
                confidence="Medium",
                property_type="MDU / Multi-Family",
                evidence={"External portfolio community link"},
            )
        )
    return records


def parse_cardinal_roles(raw_roles: Any) -> set[str]:
    roles: set[str] = set()
    raw_text = clean_text(raw_roles)
    if not raw_text:
        return roles
    try:
        decoded = json.loads(raw_text)
        if isinstance(decoded, list):
            return {clean_text(role).lower() for role in decoded if clean_text(role)}
    except Exception:
        pass
    return {clean_text(role).lower() for role in re.split(r"[,|]", raw_text) if clean_text(role)}


def cardinal_owner_manager_label(roles: set[str]) -> str:
    has_management = "management" in roles
    has_ownership = "ownership" in roles
    if has_management and has_ownership:
        return "Owner: Cardinal Group Companies; Manager: Cardinal Group Management"
    if has_ownership:
        return "Owner: Cardinal Group Companies; Manager: not public on page"
    if has_management:
        return "Manager: Cardinal Group Management; Owner: not public on page"
    return "Owner/Manager: Cardinal Group Management"


def cardinal_enrichment_candidates(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    return (
        parse_jsonld_records(soup, page_url)
        + parse_html_microdata_records(soup, page_url)
        + parse_rdfa_records(soup, page_url)
        + parse_embedded_json_records(soup, page_url)
        + parse_visible_address_records(soup, page_url)
    )


def cardinal_candidate_score(record: PropertyRecord, candidate: PropertyRecord) -> tuple[int, int, int, int]:
    if not candidate.address:
        return (-1, -1, -1, -1)
    if record.state and candidate.state and record.state != candidate.state:
        return (-1, -1, -1, -1)

    record_name = normalized_property_lookup_text(record.name)
    candidate_name = normalized_property_lookup_text(candidate.name)
    name_score = 0
    if record_name and candidate_name:
        name_score = int(SequenceMatcher(None, record_name, candidate_name).ratio() >= 0.45)

    city_score = int(
        bool(record.city and candidate.city)
        and normalized_property_lookup_text(record.city) == normalized_property_lookup_text(candidate.city)
    )
    state_score = int(bool(record.state and candidate.state and record.state == candidate.state))
    structured_score = int(bool({"JSON-LD", "HTML microdata", "RDFa structured data", "Embedded JSON address data"} & candidate.evidence))

    if not (name_score or city_score):
        return (-1, -1, -1, -1)
    return (name_score, city_score, state_score, structured_score)


def cardinal_enrich_record_from_external(record: PropertyRecord) -> PropertyRecord:
    if record.address or not record.source_url:
        return record
    try:
        external_soup, external_final_url = soup_for(record.source_url)
    except Exception:
        return record

    candidates = cardinal_enrichment_candidates(external_soup, external_final_url)
    candidates = [
        candidate
        for candidate in candidates
        if cardinal_candidate_score(record, candidate) > (-1, -1, -1, -1)
    ]
    if not candidates:
        return record

    best = max(candidates, key=lambda candidate: cardinal_candidate_score(record, candidate))
    record.address = best.address
    record.city = best.city or record.city
    record.state = best.state or record.state
    record.zip = best.zip or record.zip
    record.average_property_rent = record.average_property_rent or best.average_property_rent
    record.confidence = "High" if record.address and record.city and record.state else record.confidence
    record.evidence.add("Cardinal external property website address")
    return record


def parse_cardinal_portfolio_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    for card in soup.select(".portfolio__list--current .community"):
        title_node = card.select_one(".community__title")
        if not title_node:
            continue
        name = clean_text(title_node.get_text(" ", strip=True))
        if not name:
            continue

        location_node = card.select_one(".community__location")
        location = clean_text(location_node.get_text(" ", strip=True) if location_node else "")
        city = ""
        state = ""
        location_match = re.match(
            r"(?P<city>[A-Za-z .'-]{2,80}),\s*(?P<state>[A-Za-z .'-]{2,40}|[A-Z]{2})$",
            location,
        )
        if location_match:
            city = clean_text(location_match.group("city"))
            state = normalize_state(location_match.group("state"))
        if not state:
            state = normalize_state(card.get("data-state", ""))

        link = card.select_one("a.community__website[href]") or card.find("a", href=True)
        source_url = property_root_url(urljoin(page_url, clean_text(link.get("href")))) if link else page_url
        roles = parse_cardinal_roles(card.get("data-roles", ""))

        key = f"{source_url}|{name}|{city}|{state}".lower()
        if key in seen:
            continue
        seen.add(key)
        records.append(
            PropertyRecord(
                name=name,
                city=city,
                state=state,
                source_url=source_url,
                confidence="Medium",
                owner_management=cardinal_owner_manager_label(roles),
                property_type="MDU / Multi-Family",
                evidence={"Cardinal portfolio card"},
            )
        )
    if records:
        with ThreadPoolExecutor(max_workers=20) as executor:
            records = list(executor.map(cardinal_enrich_record_from_external, records))
    return records


def google_mymaps_kml_urls(soup: BeautifulSoup, page_url: str) -> list[str]:
    kml_urls: list[str] = []
    seen: set[str] = set()
    for tag in soup.find_all(["a", "iframe"], href=True) + soup.find_all(["a", "iframe"], src=True):
        raw_url = clean_text(tag.get("href") or tag.get("src"))
        if not raw_url or "google.com/maps/d/" not in raw_url:
            continue
        map_url = urljoin(page_url, raw_url)
        mid = clean_text(parse_qs(urlparse(map_url).query).get("mid", [""])[0])
        if not mid:
            mid_match = re.search(r"[?&]mid=([^&#]+)", map_url)
            mid = clean_text(mid_match.group(1)) if mid_match else ""
        if not mid:
            continue
        kml_url = f"https://www.google.com/maps/d/kml?mid={mid}&forcekml=1"
        if kml_url in seen:
            continue
        seen.add(kml_url)
        kml_urls.append(kml_url)
    return kml_urls


def mymaps_labeled_block(text: str, label: str) -> str:
    stop_labels = [
        "Address",
        "Property Details",
        "Date Acquired",
        "Date Sold",
        "Website",
        "CURRENT / ACTIVE PROPERTY",
        "ADVISORY CLIENT",
        "description",
        "name",
    ]
    stop_pattern = "|".join(re.escape(stop_label) for stop_label in stop_labels if stop_label != label)
    match = re.search(
        rf"(?is)(?:^|\n)[ \t]*{re.escape(label)}[ \t]*:[ \t]*(.*?)(?=\n[ \t]*(?:{stop_pattern})[ \t]*:|$)",
        text,
    )
    return clean_text(match.group(1).replace("\n", " ")) if match else ""


def mymaps_property_url(value: str, page_url: str) -> str:
    value = clean_text(value)
    if not value or value.lower() in {"n/a", "na", "none", "not available"}:
        return page_url
    if not re.search(r"[A-Za-z0-9-]+\.[A-Za-z]{2,}", value):
        return page_url
    return property_root_url(normalize_url(value))


def parse_google_mymaps_kml_records(kml_text: str, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    try:
        root = ET.fromstring(kml_text)
    except ET.ParseError:
        return records

    page_host = urlparse(page_url).netloc.lower()
    is_spi_portfolio = page_host.endswith("spiadvisory.com")
    namespace = {"k": "http://www.opengis.net/kml/2.2"}
    folders = root.findall(".//k:Folder", namespace)
    placemark_groups = [
        (clean_text(folder.findtext("k:name", "", namespace)), folder.findall("k:Placemark", namespace))
        for folder in folders
        if folder.findall("k:Placemark", namespace)
    ]
    if not placemark_groups:
        placemark_groups = [("", root.findall(".//k:Placemark", namespace))]

    seen: set[str] = set()
    for folder_name, placemarks in placemark_groups:
        normalized_folder = normalized_property_lookup_text(folder_name)
        if is_spi_portfolio and normalized_folder != "current properties":
            continue
        for placemark in placemarks:
            name = clean_text(placemark.findtext("k:name", "", namespace))
            description_html = placemark.findtext("k:description", "", namespace) or ""
            description_text = BeautifulSoup(html_lib.unescape(description_html), "html.parser").get_text("\n", strip=True)
            address_blob = mymaps_labeled_block(description_text, "Address") or description_text
            address, city, state, zip_code = address_parts(address_blob)
            website = mymaps_labeled_block(description_text, "Website")
            units_match = re.search(r"(?:#\s*of\s*Units|Total\s+Units|Units)[ \t]*:[ \t]*([0-9,]+)", description_text, re.IGNORECASE)
            total_units = units_match.group(1).replace(",", "") if units_match else ""

            if not name and not address:
                continue
            source_url = mymaps_property_url(website, page_url)
            key = f"{name}|{address}|{zip_code}|{source_url}".lower()
            if key in seen:
                continue
            seen.add(key)
            record = PropertyRecord(
                name=name,
                address=address,
                city=city,
                state=state,
                zip=zip_code,
                source_url=source_url,
                confidence="High" if name and address else "Medium",
                total_units=total_units,
                property_type="MDU / Multi-Family",
                evidence={"Google My Maps KML"},
            )
            if folder_name:
                record.evidence.add(f"Google My Maps folder: {folder_name}")
            if is_spi_portfolio:
                record.owner_management = "Owner: SPI Advisory, LLC; Manager: not public on page"
            apply_known_property_overrides(record)
            records.append(record)
    return records


def parse_google_mymaps_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for kml_url in google_mymaps_kml_urls(soup, page_url):
        try:
            kml_text, _ = fetch_url(kml_url)
        except Exception:
            continue
        records.extend(parse_google_mymaps_kml_records(kml_text, page_url))
    return records


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug


def address_parts(address_text: str) -> tuple[str, str, str, str]:
    match = ADDRESS_RE.search(address_text) or ADDRESS_FULL_STATE_RE.search(address_text)
    if match:
        return address_match_parts(match)
    simple_match = re.search(r"(.+?),\s*([^,]+),\s*([A-Z]{2}),?\s+(\d{5}(?:-\d{4})?)", address_text)
    if simple_match:
        return (
            clean_text(simple_match.group(1)),
            clean_text(simple_match.group(2)),
            normalize_state(simple_match.group(3)),
            clean_text(simple_match.group(4)),
        )
    return clean_text(address_text), "", "", ""


def normalized_property_lookup_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", clean_text(value).lower()).strip()


def organization_lookup_base_key(value: str) -> str:
    key = normalized_property_lookup_text(value)
    suffix_pattern = r"(?:inc|incorporated|llc|l l c|llp|l l p|lp|l p|ltd|limited|corp|corporation|co|company|companies)"
    while True:
        stripped = re.sub(rf"\s+{suffix_pattern}$", "", key).strip()
        if stripped == key:
            return key
        key = stripped


def known_property_manager_override(record: PropertyRecord) -> str:
    lookup_key = (
        normalized_property_lookup_text(record.name),
        normalized_property_lookup_text(record.address),
        normalize_zip(record.zip),
    )
    return KNOWN_PROPERTY_MANAGER_OVERRIDES.get(lookup_key, "")


def apply_known_property_overrides(record: PropertyRecord) -> None:
    manager = known_property_manager_override(record)
    if manager:
        record.owner_management = manager
        record.evidence.add("Known property manager override")


def parse_repli360_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for script in soup.find_all("script", src=True):
        script_url = urljoin(page_url, script.get("src", ""))
        if "app.repli360.com/admin/rrac-community-script" not in script_url:
            continue
        try:
            listing_html = fetch_repli360_listing(script_url, page_url)
        except Exception:
            continue
        listing_soup = BeautifulSoup(listing_html, "html.parser")
        cards = listing_soup.select(".repli_apartments_grid_list, .apartment_list, .listing-item, li")
        for card in cards:
            heading = card.find(["h2", "h3"])
            if not heading:
                continue
            address_span = heading.find("span")
            address_text = clean_text(address_span.get_text(" ", strip=True) if address_span else "")
            if address_span:
                address_span.extract()
            name = clean_text(heading.get_text(" ", strip=True))
            card_text = card.get_text(" ", strip=True)
            if not address_text:
                for link in card.find_all("a", href=True):
                    link_text = clean_text(link.get_text(" ", strip=True))
                    if ADDRESS_RE.search(link_text):
                        address_text = link_text
                        break
            if not address_text:
                address_match = ADDRESS_RE.search(card_text)
                address_text = clean_text(address_match.group(0) if address_match else "")
            if not name or not address_text:
                continue

            address, city, state, zip_code = address_parts(address_text)
            source_url = f"{page_url.rstrip('/')}#{slugify(name)}"
            for link in card.find_all("a", href=True):
                href = clean_text(link.get("href"))
                link_text = clean_text(link.get_text(" ", strip=True))
                if href.startswith("http") and not href.startswith("https://app.repli360.com"):
                    if re.search(r"view website|website|apartments?", link_text, re.IGNORECASE):
                        source_url = href
                        break
            record = PropertyRecord(
                name=name,
                address=address,
                city=city,
                state=state,
                zip=zip_code,
                source_url=source_url,
                confidence="High" if city and state and zip_code else "Medium",
                property_type="MDU / Multi-Family",
                evidence={"Repli360 community card"},
            )
            detect_optional_fields(record, card_text)
            records.append(record)
    return records


def parse_livebh_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    app_root = soup.select_one("#bh-app[data-properties]")
    if not app_root:
        return []

    try:
        properties = json.loads(app_root.get("data-properties") or "[]")
    except json.JSONDecodeError:
        return []

    records: list[PropertyRecord] = []
    for item in properties:
        if not isinstance(item, dict):
            continue
        name = clean_text(item.get("property_name"))
        address = clean_text(item.get("property_address"))
        city = clean_text(item.get("property_city"))
        state = clean_text(item.get("property_state")).upper()
        zip_code = clean_text(item.get("property_zip"))
        if not name or not (address or city or state):
            continue

        rent_min = clean_text(item.get("property_rent_min"))
        rent_max = clean_text(item.get("property_rent_max"))
        if rent_min and rent_max and rent_min != rent_max:
            rent = f"${rent_min} - ${rent_max}"
        elif rent_min:
            rent = f"${rent_min}"
        else:
            rent = ""

        record = PropertyRecord(
            name=name,
            address=address,
            city=city,
            state=state,
            zip=zip_code,
            source_url=clean_text(item.get("property_post_link")) or f"{page_url.rstrip('/')}#{slugify(name)}",
            confidence="High" if address and city and state and zip_code else "Medium",
            construction_type=clean_text(item.get("property_structure_type")),
            average_property_rent=rent,
            evidence={"LiveBH embedded property data"},
        )
        searchable_text = " ".join(
            clean_text(item.get(field))
            for field in [
                "property_name",
                "property_description",
                "property_terms",
                "property_community_amenities",
                "property_features",
                "property_types",
            ]
        )
        detect_optional_fields(record, searchable_text)
        if not record.property_type:
            record.property_type = "MDU / Multi-Family"
        if rent:
            record.average_property_rent = rent
        records.append(record)
    return records


def parse_property_api_records(
    page_url: str,
    api_key: str,
    owner_management: str,
    evidence_label: str,
) -> list[PropertyRecord]:
    parsed = urlparse(page_url)
    fragment_params = parse_qs(parsed.fragment.lstrip("?"))
    query_params = parse_qs(parsed.query)
    region = clean_text(
        (fragment_params.get("region") or query_params.get("region") or [""])[0]
    )
    params: dict[str, str] = {
        "api_key": api_key,
        "include_properties": "1",
        "per_page": "9001",
    }
    if region:
        params["property_group_ids"] = region

    try:
        response = requests.get(
            f"{parsed.scheme}://{parsed.netloc}/api/v1/properties",
            params=params,
            headers=HEADERS,
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return []

    records: list[PropertyRecord] = []
    for item in payload.get("properties", []):
        if not isinstance(item, dict):
            continue
        name = clean_text(item.get("name"))
        address = clean_text(item.get("address"))
        city = clean_text(item.get("city"))
        state = clean_text(item.get("state")).upper()
        zip_code = clean_text(item.get("zip"))
        if not name or not (address or city or state):
            continue

        custom_url = clean_text(item.get("custom_url"))
        vanity_url = clean_text(item.get("vanity_url"))
        source_url = custom_url if custom_url and not custom_url.lower().endswith(".pdf") else vanity_url
        if not source_url:
            source_url = f"{parsed.scheme}://{parsed.netloc}/properties#{slugify(name)}"

        groups = ", ".join(clean_text(group) for group in item.get("property_groups", []) if clean_text(group))
        price_display = clean_text(item.get("price_display"))
        price_min = clean_text(item.get("price_min"))
        price_max = clean_text(item.get("price_max"))
        if price_min and price_max and price_min != price_max:
            rent = f"${price_min} - ${price_max}"
        elif price_min:
            rent = f"${price_min}"
        else:
            rent = price_display if price_display and price_display.lower() != "call for pricing" else ""

        record = PropertyRecord(
            name=name,
            address=address,
            city=city,
            state=state,
            zip=zip_code,
            source_url=urljoin(page_url, source_url),
            confidence="High" if city and state and zip_code else "Medium",
            owner_management=owner_management,
            property_type="MDU / Multi-Family",
            average_property_rent=rent,
            affordable_units="Yes" if re.search(r"affordable|income|section 8|tax credit|lihtc", groups, re.IGNORECASE) else "",
            senior_living="Yes" if re.search(r"senior|55\+|active adult", groups, re.IGNORECASE) else "",
            evidence={evidence_label},
        )
        if re.search(r"military", groups, re.IGNORECASE):
            record.owner_management = "Manager: WinnResidential Military Housing Services; Owner: not public on page"
        detect_optional_fields(record, f"{groups} {price_display}")
        records.append(record)
    return records


def parse_leaselabs_api_records(soup: BeautifulSoup, page_url: str, owner_management: str) -> list[PropertyRecord]:
    html_text = str(soup)
    keys = re.findall(r"(?:init|injectProp)\((\d{2,8})\)", html_text)
    if not keys and "angular-search/property-search.js" not in html_text:
        return []

    records: list[PropertyRecord] = []
    for api_key in dict.fromkeys(keys):
        records.extend(
            parse_property_api_records(
                page_url=page_url,
                api_key=api_key,
                owner_management=owner_management,
                evidence_label="LeaseLabs property API",
            )
        )
    return records


def parse_winn_records(page_url: str) -> list[PropertyRecord]:
    return parse_property_api_records(
        page_url=page_url,
        api_key="3113",
        owner_management="Manager: WinnCompanies / WinnResidential; Owner: not public on page",
        evidence_label="WinnCompanies property API",
    )


def parse_zrs_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    script_text = "\n".join(script.get_text("\n", strip=True) for script in soup.find_all("script"))
    locations_match = re.search(r"var\s+locations\s*=\s*(\[.*?\]);", script_text, re.S)
    if not locations_match:
        return []

    try:
        locations = json.loads(locations_match.group(1))
    except json.JSONDecodeError:
        return []

    records: list[PropertyRecord] = []
    for item in locations:
        if not isinstance(item, dict):
            continue
        name = clean_text(item.get("Name"))
        address = clean_text(item.get("Address"))
        city = clean_text(item.get("City"))
        state = clean_text(item.get("State")).upper()
        zip_code = normalize_zip(item.get("Zip"))
        if zip_code == "77777":
            zip_code = ""
        if not name or not (address or city or state):
            continue

        website = clean_text(item.get("Website"))
        if website and not re.match(r"^https?://", website, flags=re.IGNORECASE):
            website = f"https://{website}"
        source_url = website or f"{page_url.rstrip('/')}#{slugify(name)}"

        min_price = clean_text(item.get("MinPrice"))
        rent = f"${min_price}" if min_price and min_price != "0" else ""
        record = PropertyRecord(
            name=name,
            address=address,
            city=city,
            state=state,
            zip=zip_code,
            source_url=source_url,
            confidence="High",
            owner_management="Manager: ZRS Management; Owner: not public on page",
            lease_up_future="Yes" if item.get("ComingSoon") else "",
            property_type="MDU / Multi-Family",
            average_property_rent=rent,
            evidence={"ZRS inline locations"},
        )
        records.append(record)
    return records


def parse_bell_records(soup: BeautifulSoup) -> list[PropertyRecord]:
    script_text = "\n".join(script.get_text("\n", strip=True) for script in soup.find_all("script"))
    mapbox_match = re.search(r"var\s+mapboxgl\s*=\s*(\{.*?\});", script_text, re.S)
    if not mapbox_match:
        return []

    try:
        payload = json.loads(mapbox_match.group(1))
    except json.JSONDecodeError:
        return []

    records: list[PropertyRecord] = []
    for item in payload.get("properties", []):
        if not isinstance(item, dict):
            continue
        name = clean_text(item.get("title"))
        address = clean_text(item.get("address"))
        city = clean_text(item.get("city"))
        state = clean_text(item.get("state")).upper()
        zip_code = normalize_zip(item.get("zip"))
        source_url = clean_text(item.get("link"))
        if not name or not (address or city or state):
            continue
        records.append(
            PropertyRecord(
                name=name,
                address=address,
                city=city,
                state=state,
                zip=zip_code,
                source_url=source_url,
                confidence="High" if city and state and zip_code else "Medium",
                owner_management="Manager: Bell Partners; Owner: not public on page",
                property_type="MDU / Multi-Family",
                evidence={"Bell mapbox properties"},
            )
        )
    return records


def parse_tmo_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    script_text = "\n".join(script.get_text("\n", strip=True) for script in soup.find_all("script"))
    localized_match = re.search(r"var\s+localized\s*=\s*(\{.*?\});", script_text, re.S)
    if not localized_match:
        return []

    try:
        localized = json.loads(localized_match.group(1))
        locations = json.loads(localized.get("location") or "[]")
    except json.JSONDecodeError:
        return []

    records: list[PropertyRecord] = []
    for item in locations:
        if not isinstance(item, dict):
            continue
        name = clean_text(item.get("propertyName"))
        address = clean_text(item.get("address"))
        city = clean_text(item.get("city"))
        state = clean_text(item.get("state")).upper()
        zip_code = normalize_zip(item.get("zip"))
        website = clean_text(item.get("website"))
        if website and not re.match(r"^https?://", website, flags=re.IGNORECASE):
            website = f"https://{website}"
        source_url = website or f"{page_url.rstrip('/')}#{slugify(name)}"
        if not name or not (address or city or state):
            continue

        categories = [clean_text(category).lower() for category in item.get("category", []) if clean_text(category)]
        category_text = " ".join(categories)
        owner_management = "Owner/Manager: The Michaels Organization"
        if "military" in categories:
            owner_management = "Manager: Michaels Military Housing; Owner: not public on page"

        record = PropertyRecord(
            name=name,
            address=address,
            city=city,
            state=state,
            zip=zip_code,
            source_url=source_url,
            confidence="High" if city and state and zip_code else "Medium",
            owner_management=owner_management,
            property_type="MDU / Multi-Family",
            student_housing="Yes" if "student" in categories else "",
            affordable_units="Yes" if re.search(r"affordable|attainable", category_text) else "",
            evidence={"TMO localized locations"},
        )
        records.append(record)
    return records


def fpa_location_parts(location_candidates: list[str]) -> tuple[str, str]:
    fallback_city = ""
    fallback_state = ""
    for location in location_candidates:
        location = clean_text(location)
        match = re.match(r"(?P<city>[A-Za-z .'-]{2,80}),\s*(?P<state>[A-Za-z .'-]{2,40}|[A-Z]{2})$", location)
        if not match:
            continue
        city = clean_text(match.group("city"))
        state = normalize_state(match.group("state"))
        if not fallback_city:
            fallback_city = city
            fallback_state = state
        if state in STATE_CODES:
            return city, state
    return fallback_city, fallback_state if fallback_state in STATE_CODES else ""


def parse_fpa_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    for card in soup.select("div.w-dyn-item > a[href]"):
        card_text = clean_text(card.get_text(" ", strip=True))
        if "Current Portfolio" not in card_text:
            continue
        units_match = re.search(r"\b([1-9][\d,]*)\s+units\b", card_text, re.IGNORECASE)
        if not units_match:
            continue

        name_node = card.select_one(".text-size-medium")
        name = clean_text(name_node.get_text(" ", strip=True) if name_node else "")
        if not name:
            continue

        location_candidates = [
            clean_text(node.get_text(" ", strip=True))
            for node in card.select("p.text-size-small")
            if clean_text(node.get_text(" ", strip=True)) and not re.search(r"\bunits\b|category", node.get_text(" ", strip=True), re.IGNORECASE)
        ]
        city, state = fpa_location_parts(location_candidates)
        source_url = clean_text(card.get("href"))
        if source_url and not re.match(r"^https?://", source_url, flags=re.IGNORECASE):
            source_url = urljoin(page_url, source_url)
        source_url = property_root_url(source_url) if source_url else f"{page_url.rstrip('/')}#{slugify(name)}"

        key = f"{name}|{source_url}".lower()
        if key in seen:
            continue
        seen.add(key)
        records.append(
            PropertyRecord(
                name=name,
                city=city,
                state=state,
                source_url=source_url,
                confidence="Medium" if city and state else "Low",
                total_units=units_match.group(1).replace(",", ""),
                owner_management="Owner: FPA Multifamily; Manager: not public on page",
                property_type="MDU / Multi-Family",
                evidence={"FPA current portfolio card"},
            )
        )
    return records


def related_text_tokens(soup: BeautifulSoup) -> list[str]:
    return [
        clean_text(token)
        for token in soup.get_text("|", strip=True).split("|")
        if clean_text(token)
    ]


def related_token_after(tokens: list[str], label: str) -> str:
    label_lower = label.lower()
    for index, token in enumerate(tokens[:-1]):
        if token.lower() == label_lower:
            return tokens[index + 1]
    return ""


def related_detail_record(card_record: PropertyRecord) -> PropertyRecord:
    try:
        detail_soup, final_url = soup_for(card_record.source_url)
    except Exception:
        return card_record

    tokens = related_text_tokens(detail_soup)
    address_candidate = related_token_after(tokens, "WEBSITE")
    if address_candidate and re.search(r"\d", address_candidate) and "," in address_candidate:
        address, city, state, zip_code = address_parts(address_candidate)
        if address and address.lower() != city.lower():
            card_record.address = card_record.address or address
        card_record.city = card_record.city or city
        card_record.state = card_record.state or state
        card_record.zip = card_record.zip or zip_code

    units = related_token_after(tokens, "Units")
    if units and re.search(r"\d", units):
        unit_match = re.search(r"([1-9][\d,]*)", units)
        card_record.total_units = unit_match.group(1).replace(",", "") if unit_match else card_record.total_units

    management_company = related_token_after(tokens, "Management Company")
    if management_company:
        card_record.owner_management = f"Owner: Related Companies; Manager: {management_company}"

    try:
        contact_index = tokens.index("Contact Information")
    except ValueError:
        contact_index = -1
    name_indices = [index for index, token in enumerate(tokens[:contact_index]) if token == card_record.name] if contact_index > 0 else []
    if name_indices:
        name_index = name_indices[-1]
        categories = [
            token
            for token in tokens[name_index + 1 : contact_index]
            if token != card_record.city and token not in STATE_CODES and normalize_state(token) not in STATE_CODES
        ]
        if categories:
            card_record.property_type = ", ".join(dict.fromkeys(categories))

    card_record.source_url = final_url
    card_record.evidence.add("Related property detail")
    if card_record.address and card_record.city and card_record.state:
        card_record.confidence = "High"
    elif card_record.city or card_record.address:
        card_record.confidence = "Medium"
    return card_record


def related_card_records(soup: BeautifulSoup, page_url: str, seen: set[str]) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for link in soup.find_all("a", href=True):
        href = clean_text(link.get("href"))
        if not re.search(r"/our-company/properties/[^/?#]+/?$", href):
            continue
        card = link.find_parent("div", class_="card-column")
        if not card:
            continue

        pieces = [piece for piece in card.get_text("|", strip=True).split("|") if clean_text(piece)]
        pieces = [clean_text(piece) for piece in pieces if clean_text(piece).lower() != "more info"]
        if not pieces:
            continue

        name = pieces[0]
        city = clean_text(pieces[1]) if len(pieces) > 1 else ""
        state_candidate = normalize_state(pieces[2]) if len(pieces) > 2 else ""
        state = state_candidate if state_candidate in STATE_CODES else ""
        source_url = urljoin(page_url, href)
        key = source_url.lower()
        if key in seen:
            continue
        seen.add(key)
        record = PropertyRecord(
            name=name,
            city=city,
            state=state,
            source_url=source_url,
            confidence="Medium" if city else "Low",
            owner_management="Owner/Manager: Related Companies",
            evidence={"Related property card"},
        )
        records.append(record)
    return records


def related_view_dom_id(soup: BeautifulSoup) -> str:
    for element in soup.select("[class*='js-view-dom-id-']"):
        for class_name in element.get("class", []):
            if class_name.startswith("js-view-dom-id-"):
                return class_name.removeprefix("js-view-dom-id-")
    match = re.search(r'"view_dom_id":"([^"]+)"', str(soup))
    return match.group(1) if match else ""


def related_ajax_page_soup(page_url: str, view_dom_id: str, page: int) -> BeautifulSoup | None:
    parsed = urlparse(page_url)
    ajax_url = f"{parsed.scheme}://{parsed.netloc}/views/ajax?page={page}&_wrapper_format=drupal_ajax"
    headers = {
        **HEADERS,
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Referer": page_url,
        "X-Requested-With": "XMLHttpRequest",
    }
    data = {
        "view_name": "properties",
        "view_display_id": "page_1",
        "view_args": "",
        "view_path": "/our-company/properties",
        "view_base_path": "our-company/properties",
        "view_dom_id": view_dom_id,
        "pager_element": "0",
    }
    try:
        response = requests.post(ajax_url, headers=headers, data=data, timeout=20)
        response.raise_for_status()
        commands = response.json()
    except Exception:
        return None

    html = "".join(
        str(command.get("data") or "")
        for command in commands
        if isinstance(command, dict) and command.get("command") in {"insert", "append", "html"}
    )
    if not html:
        return None
    return BeautifulSoup(html, "html.parser")


def parse_related_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    seen: set[str] = set()
    records = related_card_records(soup, page_url, seen)
    view_dom_id = related_view_dom_id(soup) or "portfolio-discovery"
    first_ajax_page = 1 if records else 0
    for page in range(first_ajax_page, RELATED_MAX_AJAX_PAGES + 1):
        page_soup = related_ajax_page_soup(page_url, view_dom_id, page)
        if page_soup is None:
            break
        page_records = related_card_records(page_soup, page_url, seen)
        if not page_records:
            break
        records.extend(page_records)

    with ThreadPoolExecutor(max_workers=8) as executor:
        enriched_records = list(executor.map(related_detail_record, records[:RELATED_DETAIL_ENRICHMENT_LIMIT]))
    return enriched_records + records[RELATED_DETAIL_ENRICHMENT_LIMIT:]


def rangewater_record_from_card(link: Any) -> PropertyRecord | None:
    pieces = [
        clean_text(piece)
        for piece in link.get_text("|", strip=True).split("|")
        if clean_text(piece)
    ]
    if len(pieces) < 3:
        return None

    category = clean_text(pieces[0]).lstrip("- ")
    if category.lower() not in {"multifamily", "build-to-rent"}:
        return None

    name = pieces[1]
    location = pieces[2]
    location_match = re.match(r"(?P<city>[A-Za-z .'-]{2,80}),\s*(?P<state>[A-Z]{2})$", location)
    if not name or not location_match:
        return None

    source_url = clean_text(link.get("href"))
    if source_url and not re.match(r"^https?://", source_url, flags=re.IGNORECASE):
        source_url = normalize_url(source_url)

    city = clean_text(location_match.group("city"))
    state = normalize_state(location_match.group("state"))
    is_btr = category.lower() == "build-to-rent"
    return PropertyRecord(
        name=name,
        city=city,
        state=state,
        source_url=source_url,
        confidence="Medium",
        owner_management="Manager: RangeWater Real Estate; Owner: not public on page",
        property_type="SFR" if is_btr else "MDU / Multi-Family",
        construction_type="BTR/SFR" if is_btr else "",
        evidence={"RangeWater city property card"},
    )


def parse_rangewater_city_records(soup: BeautifulSoup) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    for link in soup.find_all("a", href=True):
        record = rangewater_record_from_card(link)
        if not record:
            continue
        key = f"{record.source_url}|{record.name}|{record.city}|{record.state}".lower()
        if key in seen:
            continue
        seen.add(key)
        records.append(record)
    return records


def rangewater_address_from_marker_link(marker_soup: BeautifulSoup) -> str:
    for link in marker_soup.find_all("a", href=True):
        href = html_lib.unescape(clean_text(link.get("href")))
        parsed = urlparse(href)
        if "google.com" not in parsed.netloc.lower():
            continue
        query = clean_text(parse_qs(parsed.query).get("query", [""])[0])
        if query:
            return re.sub(r",?\s*USA$", "", query, flags=re.IGNORECASE)
    return ""


def rangewater_website_from_marker_link(marker_soup: BeautifulSoup, page_url: str) -> str:
    for link in marker_soup.find_all("a", href=True):
        href = html_lib.unescape(clean_text(link.get("href")))
        if not href or "google.com" in urlparse(href).netloc.lower():
            continue
        link_text = clean_text(link.get_text(" ", strip=True))
        if re.search(r"website|property", link_text, re.IGNORECASE):
            return urljoin(page_url, href)
    return ""


def rangewater_record_from_marker(item: dict[str, Any], property_type_label: str, page_url: str) -> PropertyRecord | None:
    content = clean_text(item.get("content"))
    if not content:
        return None
    marker_soup = BeautifulSoup(html_lib.unescape(content), "html.parser")
    name_node = marker_soup.select_one(".font-sans-1")
    name = clean_text(name_node.get_text(" ", strip=True) if name_node else "")
    if not name:
        return None

    category_text = clean_text(" ".join(span.get_text(" ", strip=True) for span in marker_soup.find_all("span")))
    if not category_text:
        category_text = property_type_label
    is_btr = bool(re.search(r"build[- ]to[- ]rent", category_text, re.IGNORECASE))

    address_text = rangewater_address_from_marker_link(marker_soup)
    address, city, state, zip_code = address_parts(address_text)
    source_url = rangewater_website_from_marker_link(marker_soup, page_url)
    if not source_url:
        source_url = f"{page_url.rstrip('/')}#{slugify(name)}"

    return PropertyRecord(
        name=name,
        address=address,
        city=city,
        state=state,
        zip=zip_code,
        source_url=source_url,
        confidence="High" if address and city and state else "Medium",
        owner_management="Manager: RangeWater Real Estate; Owner: not public on page",
        property_type="SFR" if is_btr else "MDU / Multi-Family",
        construction_type="BTR/SFR" if is_btr else "",
        evidence={"RangeWater map marker"},
    )


def parse_rangewater_marker_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    script_text = "\n".join(script.get_text("\n", strip=True) for script in soup.find_all("script"))
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    marker_vars = {
        "multiFamily": "Multifamily",
        "buildToRent": "Build-to-Rent",
        "bothPropertyTypes": "",
    }
    for variable_name, property_type_label in marker_vars.items():
        for match in re.finditer(rf"\bvar\s+{re.escape(variable_name)}\s*=\s*", script_text):
            literal = extract_balanced_js_literal(script_text, match.end())
            parsed = parse_jsonish_value(literal) if literal else None
            if not isinstance(parsed, list):
                continue
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                record = rangewater_record_from_marker(item, property_type_label, page_url)
                if not record:
                    continue
                key = f"{record.name}|{record.address}|{record.city}|{record.state}|{record.source_url}".lower()
                if key in seen:
                    continue
                seen.add(key)
                records.append(record)
    return records


def rangewater_city_links(soup: BeautifulSoup, page_url: str) -> list[str]:
    city_urls: list[str] = []
    seen: set[str] = set()
    for link in soup.find_all("a", href=True):
        href = clean_text(link.get("href"))
        absolute_url = urljoin(page_url, href)
        parsed = urlparse(absolute_url)
        if not parsed.netloc.lower().endswith("liverangewater.com"):
            continue
        if not re.fullmatch(r"/city/[^/?#]+/?", parsed.path):
            continue
        normalized = parsed._replace(query="", fragment="").geturl()
        if normalized in seen:
            continue
        seen.add(normalized)
        city_urls.append(normalized)
    return city_urls


def parse_rangewater_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    marker_records = parse_rangewater_marker_records(soup, page_url)
    if marker_records:
        return marker_records

    parsed = urlparse(page_url)
    if parsed.path.startswith("/city/"):
        return parse_rangewater_city_records(soup)

    city_urls = rangewater_city_links(soup, page_url)
    records: list[PropertyRecord] = []

    def records_for_city(city_url: str) -> list[PropertyRecord]:
        try:
            city_soup, _ = soup_for(city_url)
        except Exception:
            return []
        return parse_rangewater_city_records(city_soup)

    with ThreadPoolExecutor(max_workers=12) as executor:
        for city_records in executor.map(records_for_city, city_urls):
            records.extend(city_records)
    return records


def parse_essex_records(page_url: str) -> list[PropertyRecord]:
    parsed = urlparse(page_url)
    api_url = f"{parsed.scheme}://{parsed.netloc}/api/locations/communities"
    try:
        response = requests.get(api_url, headers={**HEADERS, "Accept": "application/json"}, timeout=30)
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return []

    records: list[PropertyRecord] = []
    seen: set[str] = set()
    for state in payload.get("states", []):
        if not isinstance(state, dict):
            continue
        for region in state.get("regions", []):
            if not isinstance(region, dict):
                continue
            for metro_area in region.get("metroAreas", []):
                if not isinstance(metro_area, dict):
                    continue
                for city_group in metro_area.get("cities", []):
                    if not isinstance(city_group, dict):
                        continue
                    for item in city_group.get("communities", []):
                        if not isinstance(item, dict):
                            continue
                        name = clean_text(item.get("displayName") or item.get("name"))
                        address = clean_text(item.get("address"))
                        city = clean_text(item.get("city") or city_group.get("name"))
                        state_code = normalize_state(item.get("stateAbbr") or item.get("state") or state.get("abbreviation"))
                        zip_code = normalize_zip(item.get("zipCode"))
                        source_url = urljoin(page_url, clean_text(item.get("communityUrl")))
                        if not name or not (address or city or state_code):
                            continue

                        key = f"{name}|{address}|{zip_code}|{source_url}".lower()
                        if key in seen:
                            continue
                        seen.add(key)
                        records.append(
                            PropertyRecord(
                                name=name,
                                address=address,
                                city=city,
                                state=state_code,
                                zip=zip_code,
                                source_url=source_url,
                                confidence="High" if address and city and state_code and zip_code else "Medium",
                                owner_management="Owner/Manager: Essex Property Trust",
                                property_type="MDU / Multi-Family",
                                evidence={"Essex communities API"},
                            )
                        )
    return records


def udr_market_links(soup: BeautifulSoup, page_url: str) -> list[str]:
    market_urls: list[str] = []
    seen: set[str] = set()
    for link in soup.select("a.location-list__item-link[href]"):
        href = clean_text(link.get("href"))
        if not re.fullmatch(r"/[^/?#]+-apartments/?", href):
            continue
        absolute_url = urljoin(page_url, href)
        if absolute_url in seen:
            continue
        seen.add(absolute_url)
        market_urls.append(absolute_url)
    return market_urls


def udr_card_address_parts(card: Any) -> tuple[str, str, str, str]:
    address_node = card.select_one(".community-card__address")
    pieces = [
        clean_text(piece)
        for piece in (address_node.get_text("|", strip=True) if address_node else "").split("|")
        if clean_text(piece)
    ]
    if len(pieces) >= 2:
        street = pieces[0]
        city_state_zip = pieces[1]
        match = re.match(r"(?P<city>.+?),\s*(?P<state>[A-Z]{2})\s+(?P<zip>\d{5}(?:-\d{4})?)", city_state_zip)
        if match:
            return street, clean_text(match.group("city")), normalize_state(match.group("state")), normalize_zip(match.group("zip"))
    return address_parts(" ".join(pieces))


def udr_record_from_card(card: Any, page_url: str) -> PropertyRecord | None:
    name = clean_text(card.get("data-name") or card.get("data-title"))
    title_link = card.select_one("a.community-card__title[href]") or card.find("a", href=True)
    if not name and title_link:
        name = clean_text(title_link.get_text(" ", strip=True))
    if not name:
        return None

    address, city, state, zip_code = udr_card_address_parts(card)
    source_url = urljoin(page_url, clean_text(title_link.get("href")) if title_link else "")
    rent_min = clean_text(card.get("data-rent-min"))
    rent_max = clean_text(card.get("data-rent-max"))
    rent = ""
    if rent_min and rent_min != "0":
        rent = f"${int(rent_min):,}" if rent_min.isdigit() else f"${rent_min}"
        if rent_max and rent_max != "0" and rent_max != rent_min:
            rent_max_display = f"${int(rent_max):,}" if rent_max.isdigit() else f"${rent_max}"
            rent = f"{rent} - {rent_max_display}"

    return PropertyRecord(
        name=name,
        address=address,
        city=city,
        state=state,
        zip=zip_code,
        source_url=source_url,
        confidence="High" if address and city and state and zip_code else "Medium",
        owner_management="Owner/Manager: UDR",
        lease_up_future="Yes" if clean_text(card.get("data-coming-soon")).lower() == "true" else "",
        property_type="MDU / Multi-Family",
        average_property_rent=rent,
        evidence={"UDR market community card"},
    )


def parse_udr_market_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    for card in soup.select(".community-card"):
        record = udr_record_from_card(card, page_url)
        if not record:
            continue
        key = f"{record.name}|{record.address}|{record.zip}|{record.source_url}".lower()
        if key in seen:
            continue
        seen.add(key)
        records.append(record)
    return records


def parse_udr_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    parsed = urlparse(page_url)
    if parsed.path.rstrip("/") != "/search-apartments":
        return parse_udr_market_records(soup, page_url)

    market_urls = udr_market_links(soup, page_url)
    records: list[PropertyRecord] = []

    def records_for_market(market_url: str) -> list[PropertyRecord]:
        try:
            market_soup, final_url = soup_for(market_url)
        except Exception:
            return []
        return parse_udr_market_records(market_soup, final_url)

    with ThreadPoolExecutor(max_workers=10) as executor:
        for market_records in executor.map(records_for_market, market_urls):
            records.extend(market_records)
    return records


def harbor_group_location_parts(location_text: str) -> tuple[str, str]:
    location_text = clean_text(location_text)
    if not location_text:
        return "", ""
    if location_text.lower() == "various":
        return "Various", ""
    match = re.match(r"(?P<city>.+?),\s*(?P<states>[A-Z]{2}(?:\s*(?:&|/|and)\s*[A-Z]{2})*)$", location_text)
    if not match:
        return location_text, ""
    city = clean_text(match.group("city"))
    states = clean_text(match.group("states"))
    if re.search(r"&|/|\band\b", states, re.IGNORECASE):
        return city, ""
    return city, normalize_state(states)


def harbor_group_record_from_card(card: Any, page_url: str, category: str) -> PropertyRecord | None:
    title_node = card.select_one(".g-content-pro-title, h4")
    name = clean_text(title_node.get_text(" ", strip=True) if title_node else "")
    if not name:
        return None

    desc_node = card.select_one(".g-content-pro-desc")
    desc_lines = [
        clean_text(line)
        for line in (desc_node.get_text("\n", strip=True) if desc_node else "").splitlines()
        if clean_text(line)
    ]
    location_text = desc_lines[0] if desc_lines else ""
    city, state = harbor_group_location_parts(location_text)
    metric_text = " ".join(desc_lines[1:])
    units_match = re.search(r"([1-9][\d,]*)\s+units?\b", metric_text, re.IGNORECASE)
    sf_match = re.search(r"([1-9][\d,]*)\s*SF\b", metric_text, re.IGNORECASE)
    total_units = units_match.group(1).replace(",", "") if units_match else ""
    category_lower = category.lower()
    is_commercial = bool(sf_match and not units_match)
    source_base = urlparse(page_url)._replace(fragment="").geturl()

    return PropertyRecord(
        name=name,
        city=city,
        state=state,
        source_url=f"{source_base}#{slugify(name)}",
        confidence="Medium" if city or state or total_units else "Low",
        total_units=total_units,
        owner_management="Owner/Manager: Harbor Group International",
        property_type="Office / Commercial" if is_commercial else "MDU / Multi-Family",
        retail_commercial_units="Yes" if is_commercial or "retail" in category_lower else "",
        evidence={"Harbor Group portfolio card"},
    )


def parse_harbor_group_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    seen: set[str] = set()
    for section in soup.select(".g-content-pro"):
        category_node = section.select_one("h3")
        category = clean_text(category_node.get_text(" ", strip=True) if category_node else "")
        for card in section.select(".g-content-pro-item"):
            record = harbor_group_record_from_card(card, page_url, category)
            if not record:
                continue
            key = f"{record.name}|{record.city}|{record.state}|{record.total_units}".lower()
            if key in seen:
                continue
            seen.add(key)
            records.append(record)
    return records


def cushman_public_url(url: str, page_url: str) -> str:
    candidate = clean_text(url)
    if not candidate:
        return page_url
    absolute = urljoin(page_url, candidate)
    parsed = urlparse(absolute)
    host = parsed.netloc.lower()
    if host.startswith("sitecore-www."):
        host = "www." + host.removeprefix("sitecore-www.")
    path = parsed.path.replace(
        "/en/websites/cushwake/home/americas/united-states/",
        "/en/united-states/",
    )
    return parsed._replace(netloc=host, path=path, query="", fragment="").geturl()


def cushman_coveo_referer(page_url: str) -> str:
    parsed = urlparse(page_url)
    root = f"{parsed.scheme}://{parsed.netloc}"
    if "/properties/lease" in parsed.path.lower():
        return urljoin(root, "/en/united-states/properties/lease/lease-property-search")
    return page_url


@st.cache_data(show_spinner=False, ttl=900)
def fetch_cushman_coveo_payload(referer_url: str, payload_json: str) -> dict[str, Any]:
    payload = json.loads(payload_json)
    parsed = urlparse(referer_url)
    root = f"{parsed.scheme}://{parsed.netloc}"
    response = requests.post(
        urljoin(root, "/coveo/rest/search/v2"),
        params={
            "sitecoreItemUri": CUSHMAN_COVEO_ITEM_URI,
            "siteName": CUSHMAN_COVEO_SITE_NAME,
        },
        headers={
            **HEADERS,
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Content-Type": "application/json",
            "Origin": root,
            "Referer": referer_url,
        },
        json=payload,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def cushman_coveo_search(page_url: str, payload: dict[str, Any]) -> dict[str, Any]:
    payload_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return fetch_cushman_coveo_payload(cushman_coveo_referer(page_url), payload_json)


def cushman_coveo_filter(field_name: str, value: str) -> str:
    value = clean_text(value).replace('"', r'\"')
    return f'@{field_name}="{value}"'


def cushman_coveo_group_values(page_url: str, aq: str, field_name: str) -> tuple[int, list[tuple[str, int]]]:
    payload = {
        "q": "",
        "firstResult": 0,
        "numberOfResults": 0,
        "pipeline": "Properties",
        "aq": aq,
        "groupBy": [
            {
                "field": f"@{field_name}",
                "maximumNumberOfValues": 200,
                "sortCriteria": "alphaAscending",
            }
        ],
    }
    try:
        data = cushman_coveo_search(page_url, payload)
    except Exception:
        return 0, []

    values: list[tuple[str, int]] = []
    for group in data.get("groupByResults", []):
        if clean_text(group.get("field") or group.get("Field")).lower() != field_name.lower():
            continue
        for item in group.get("values", []):
            value = clean_text(item.get("lookupValue") or item.get("value") or item.get("LookupValue") or item.get("Value"))
            if not value:
                continue
            try:
                count = int(item.get("numberOfResults") or item.get("NumberOfResults") or 0)
            except (TypeError, ValueError):
                count = 0
            if count:
                values.append((value, count))
    return int(data.get("totalCount") or 0), values


def cushman_record_from_result(result: dict[str, Any], page_url: str) -> PropertyRecord | None:
    raw = result.get("raw", {}) if isinstance(result, dict) else {}
    if not isinstance(raw, dict):
        return None
    if clean_text(raw.get("propertycountry")).lower() != "united states":
        return None
    if clean_text(raw.get("propertylistingtype")).lower() != "lease":
        return None
    if clean_text(raw.get("propertyparent")) not in {"1", "true"}:
        return None

    name = clean_text(
        raw.get("propertyname")
        or raw.get("navigationz32xtitle")
        or raw.get("pagez32xtitle")
        or raw.get("title")
        or result.get("title")
    )
    address = clean_text(raw.get("propertystreet"))
    city = clean_text(raw.get("propertycity"))
    state = normalize_state(raw.get("propertystateorprovince"))
    zip_code = normalize_zip(raw.get("propertypostalcode"))
    if re.fullmatch(r"S[\d\s]+L?", name, flags=re.IGNORECASE) and address:
        name = clean_text(raw.get("navigationz32xtitle") or raw.get("pagez32xtitle") or raw.get("propertyname") or address)
    if not name:
        name = clean_text(", ".join(part for part in [address, city, state] if part))
    if not name or not address:
        return None

    source_url = cushman_public_url(
        clean_text(
            raw.get("externallink")
            or raw.get("clickableuri")
            or result.get("clickUri")
            or raw.get("printableuri")
            or raw.get("sysuri")
            or raw.get("uri")
            or raw.get("urllink")
        ),
        page_url,
    )
    return PropertyRecord(
        name=name,
        address=address,
        city=city,
        state=state,
        zip=zip_code,
        source_url=source_url,
        confidence="High" if address and city and state else "Medium",
        owner_management="Manager: Cushman & Wakefield",
        property_type=clean_text(raw.get("propertytype")),
        evidence={"Cushman Coveo lease property"},
    )


def cushman_records_for_filter(page_url: str, aq: str, result_count: int) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    limit = min(max(result_count, 0), CUSHMAN_COVEO_OFFSET_LIMIT)
    for first_result in range(0, limit, CUSHMAN_COVEO_PAGE_SIZE):
        payload = {
            "q": "",
            "firstResult": first_result,
            "numberOfResults": min(CUSHMAN_COVEO_PAGE_SIZE, limit - first_result),
            "pipeline": "Properties",
            "aq": aq,
            "sortCriteria": "@rowid ascending",
            "fieldsToInclude": CUSHMAN_COVEO_FIELDS,
        }
        try:
            data = cushman_coveo_search(page_url, payload)
        except Exception:
            continue
        for result in data.get("results", []):
            record = cushman_record_from_result(result, page_url)
            if record:
                records.append(record)
    return records


def parse_cushman_coveo_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    parsed = urlparse(page_url)
    if not parsed.netloc.lower().endswith("cushmanwakefield.com"):
        return []
    if "/properties/lease" not in parsed.path.lower():
        return []

    base_aq = '@propertylistingtype=Lease @propertycountry="United States" @propertyparent=1'
    total_count, state_values = cushman_coveo_group_values(page_url, base_aq, "propertystateorprovince")
    if total_count <= 0:
        return []

    filters: list[tuple[str, int]] = []
    if total_count < CUSHMAN_COVEO_OFFSET_LIMIT or not state_values:
        filters.append((base_aq, total_count))
    else:
        for state_name, state_count in state_values:
            state_aq = f"{base_aq} {cushman_coveo_filter('propertystateorprovince', state_name)}"
            if state_count < CUSHMAN_COVEO_OFFSET_LIMIT:
                filters.append((state_aq, state_count))
                continue
            _, property_types = cushman_coveo_group_values(page_url, state_aq, "propertytype")
            if not property_types:
                filters.append((state_aq, state_count))
                continue
            for property_type, type_count in property_types:
                type_aq = f"{state_aq} {cushman_coveo_filter('propertytype', property_type)}"
                filters.append((type_aq, type_count))

    records: list[PropertyRecord] = []
    max_workers = min(8, max(1, len(filters)))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for filter_records in executor.map(lambda item: cushman_records_for_filter(page_url, item[0], item[1]), filters):
            records.extend(filter_records)
    return records


GID_MARKET_OVERRIDES = {
    "bethesda": ("Bethesda", "MD"),
    "northern nj": ("Northern NJ", "NJ"),
    "northern va": ("Northern VA", "VA"),
    "miami / ft lauderdale": ("Miami / Ft Lauderdale", "FL"),
    "orange county - anaheim": ("Orange County - Anaheim", "CA"),
    "perimeter center (atlanta)": ("Perimeter Center (Atlanta)", "GA"),
}


def gid_market_location_parts(market: str) -> tuple[str, str]:
    market = clean_text(market)
    if not market:
        return "", ""
    override = GID_MARKET_OVERRIDES.get(market.lower())
    if override:
        return override
    if re.fullmatch(r"[A-Z]{2}", market):
        return "", normalize_state(market)
    match = re.match(r"(?P<city>.+?),\s*(?P<state>[A-Z]{2})$", market)
    if match:
        return clean_text(match.group("city")), normalize_state(match.group("state"))
    return market, ""


def gid_property_type(name: str) -> str:
    lowered = name.lower()
    if re.search(r"logistics|commerce center|distribution|business park|warehouse|industrial", lowered):
        return "Industrial"
    if re.search(r"\boffice\b|tower|perimeter center drive|north wells|stevenson way|renaissance tower", lowered):
        return "Office / Commercial"
    return "MDU / Multi-Family"


def gid_address_from_property_name(name: str) -> str:
    name = clean_text(name)
    if re.match(
        r"^\d{1,6}\s+.+\b(?:Ave|Avenue|Blvd|Boulevard|Cir|Circle|Ct|Court|Dr|Drive|Hwy|Highway|Ln|Lane|Loop|Pkwy|Parkway|Pl|Place|Rd|Road|St|Street|Ter|Terrace|Trl|Trail|Way)\.?(?:\s+[NSEW])?$",
        name,
        re.IGNORECASE,
    ):
        return name
    if re.match(r"^\d{1,6}\s+[NSEW]\.\s+[A-Za-z0-9 .'-]{2,60}$", name):
        return name
    return ""


def gid_external_website_from_card(card: Any, page_url: str) -> str:
    page_host = urlparse(page_url).netloc.lower()
    for link in card.select("a[href]"):
        link_text = clean_text(link.get_text(" ", strip=True))
        if not re.search(r"visit\s+property\s+website", link_text, re.IGNORECASE):
            continue
        external_url = normalize_url(urljoin(page_url, clean_text(link.get("href"))))
        if not external_url:
            continue
        if urlparse(external_url).netloc.lower() == page_host:
            continue
        return external_url
    return ""


def gid_enrich_record_from_external(record: PropertyRecord, external_url: str) -> PropertyRecord:
    if record.address or not external_url:
        return record
    try:
        external_soup, external_final_url = soup_for(external_url)
    except Exception:
        return record

    candidates = (
        parse_jsonld_records(external_soup, external_final_url)
        + parse_html_microdata_records(external_soup, external_final_url)
        + parse_rdfa_records(external_soup, external_final_url)
        + parse_embedded_json_records(external_soup, external_final_url)
        + parse_visible_address_records(external_soup, external_final_url)
    )
    candidates = [candidate for candidate in candidates if candidate.address and (candidate.city or candidate.state or candidate.zip)]
    if not candidates:
        return record

    def candidate_score(candidate: PropertyRecord) -> tuple[int, int, int]:
        name_score = int(
            bool(candidate.name)
            and SequenceMatcher(
                None,
                normalized_property_lookup_text(record.name),
                normalized_property_lookup_text(candidate.name),
            ).ratio()
            >= 0.45
        )
        structured_score = int(bool({"JSON-LD", "HTML microdata", "RDFa structured data", "Embedded JSON address data"} & candidate.evidence))
        complete_score = int(bool(candidate.city and candidate.state and candidate.zip))
        return name_score, structured_score, complete_score

    best = max(candidates, key=candidate_score)
    record.address = best.address
    record.city = best.city or record.city
    record.state = best.state or record.state
    record.zip = best.zip or record.zip
    record.average_property_rent = record.average_property_rent or best.average_property_rent
    record.confidence = "High" if record.address and record.city and record.state else record.confidence
    record.evidence.add("GID external property website address")
    return record


def parse_gid_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    enrich_targets: list[tuple[PropertyRecord, str]] = []
    seen: set[str] = set()
    for heading in soup.select("h2.card-group-heading"):
        market = clean_text(heading.get_text(" ", strip=True))
        market_city, market_state = gid_market_location_parts(market)
        container = heading.find_next_sibling("div", class_="card-container")
        if not container:
            continue
        for card in container.select(".card"):
            title_link = card.select_one(".card-heading a[href]") or card.find("a", href=True)
            name = clean_text(title_link.get_text(" ", strip=True) if title_link else "")
            source_url = urljoin(page_url, clean_text(title_link.get("href")) if title_link else "")
            if not name or not source_url:
                continue

            address = ""
            city = market_city
            state = market_state
            zip_code = ""
            address_node = card.select_one("p.mb-0")
            address_text = clean_text(address_node.get_text(", ", strip=True) if address_node else "")
            if address_text:
                parsed_address, parsed_city, parsed_state, parsed_zip = address_parts(address_text)
                address = parsed_address
                city = parsed_city or city
                state = parsed_state or state
                zip_code = parsed_zip
            if not address:
                address = gid_address_from_property_name(name)

            key = source_url.lower()
            if key in seen:
                continue
            seen.add(key)
            record = PropertyRecord(
                name=name,
                address=address,
                city=city,
                state=state,
                zip=zip_code,
                source_url=source_url,
                confidence="High" if address and city and state else "Medium",
                owner_management="Owner: GID; Manager: not public on page",
                property_type=gid_property_type(name),
                evidence={"GID property card"},
            )
            records.append(record)
            external_url = gid_external_website_from_card(card, page_url)
            if external_url and not record.address:
                enrich_targets.append((record, external_url))

    if enrich_targets:
        with ThreadPoolExecutor(max_workers=16) as executor:
            for _ in executor.map(lambda target: gid_enrich_record_from_external(*target), enrich_targets):
                pass
    return records


def parse_maac_sitemap_records(sitemap_urls: list[str]) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for candidate in dict.fromkeys(sitemap_urls):
        if "maac.com/" not in candidate or not candidate.rstrip("/").endswith("/propertytour"):
            continue
        property_url = re.sub(r"/propertytour/?$", "/", candidate)
        parsed = urlparse(property_url)
        parts = [part for part in parsed.path.strip("/").split("/") if part]
        if len(parts) < 3 or parts[0].lower() not in STATE_SLUGS:
            continue
        records.append(
            PropertyRecord(
                name=title_from_slug(parts[2]),
                city=title_from_slug(parts[1]),
                state=STATE_SLUGS[parts[0].lower()],
                source_url=property_url,
                confidence="Medium",
                property_type="MDU / Multi-Family",
                evidence={"MAAC sitemap property"},
            )
        )
    return records


def maac_field_value(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if isinstance(value, dict):
        return clean_text(value.get("value"))
    return clean_text(value)


def parse_maac_homepage_records(soup: BeautifulSoup, sitemap_urls: list[str]) -> list[PropertyRecord]:
    next_data = soup.select_one("#__NEXT_DATA__")
    if not next_data or not next_data.string:
        return []

    try:
        payload = json.loads(next_data.string)
    except json.JSONDecodeError:
        return []

    sitemap_properties = {
        re.sub(r"/propertytour/?$", "/", url)
        for url in sitemap_urls
        if "maac.com/" in url and url.rstrip("/").endswith("/propertytour")
    }
    records: list[PropertyRecord] = []
    seen: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            url_value = value.get("url", {})
            property_url = url_value.get("url") if isinstance(url_value, dict) else ""
            property_url = clean_text(property_url)
            if property_url and not property_url.endswith("/"):
                property_url = f"{property_url}/"

            is_real_property_url = bool(
                re.match(r"https://www\.maac\.com/[^/]+/[^/]+/[^/]+/$", property_url)
            )
            is_demo = any(part in property_url for part in ["/storybook/", "/test-", "/perq-widget/"])
            if "propertyRef" in value and is_real_property_url and not is_demo and property_url not in sitemap_properties and property_url not in seen:
                property_ref = value.get("propertyRef", {}).get("property", {})
                parts = [part for part in urlparse(property_url).path.strip("/").split("/") if part]
                city = maac_field_value(property_ref, "rc_city") or title_from_slug(parts[1])
                state = maac_field_value(property_ref, "rc_stateCode").upper() or STATE_SLUGS.get(parts[0].lower(), "")
                zip_code = maac_field_value(property_ref, "rc_zipcode")
                records.append(
                    PropertyRecord(
                        name=clean_text(value.get("displayName") or value.get("name")) or title_from_slug(parts[2]),
                        city=city,
                        state=state,
                        zip=zip_code,
                        source_url=property_url,
                        confidence="Medium",
                        lease_up_future="Yes",
                        property_type="MDU / Multi-Family",
                        evidence={"MAAC homepage lease-up property"},
                    )
                )
                seen.add(property_url)

            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(payload)
    return records


def parse_greystar_page_records(page_url: str) -> list[PropertyRecord]:
    try:
        soup, _ = soup_for(page_url)
    except Exception:
        return []
    next_data = soup.select_one("#__NEXT_DATA__")
    if not next_data or not next_data.string:
        return []
    try:
        payload = json.loads(next_data.string)
    except json.JSONDecodeError:
        return []

    records: list[PropertyRecord] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if value.get("resultType") == "childProduct" and isinstance(value.get("additionalFields"), dict):
                fields = value["additionalFields"]
                name = clean_text(value.get("ec_brand") or fields.get("name"))
                address = clean_text(fields.get("address"))
                city = clean_text(fields.get("city")).strip()
                state = clean_text(fields.get("state")).upper()
                zip_code = normalize_zip(fields.get("postal_code"))
                if name and address:
                    min_price = clean_text(fields.get("min_price") or value.get("ec_price"))
                    rent = f"${min_price}" if min_price else ""
                    records.append(
                        PropertyRecord(
                            name=name,
                            address=address,
                            city=city,
                            state=state,
                            zip=zip_code,
                            source_url=page_url,
                            average_property_rent=rent,
                            property_type="MDU / Multi-Family",
                            confidence="High" if city and state and zip_code else "Medium",
                            evidence={"Greystar embedded listing data"},
                        )
                    )
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(payload)
    return records


def parse_greystar_records(sitemap_urls: list[str]) -> list[PropertyRecord]:
    listing_urls = [
        url
        for url in dict.fromkeys(sitemap_urls)
        if "greystar.com/homes-to-rent/us/" in url
        and len(urlparse(url).path.strip("/").split("/")) == 5
    ]
    records: list[PropertyRecord] = []
    with ThreadPoolExecutor(max_workers=16) as executor:
        for page_records in executor.map(parse_greystar_page_records, listing_urls):
            records.extend(page_records)
    return records


def property_root_url(url: str) -> str:
    parsed = urlparse(url)
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if parts and parts[-1].lower() in PROPERTY_SUBPAGE_SLUGS:
        parts = parts[:-1]
    root_path = "/" + "/".join(parts) + "/" if parts else "/"
    return parsed._replace(path=root_path, query="", fragment="").geturl()


def parse_g5_property_sitemap_records(base_url: str) -> list[PropertyRecord]:
    parsed = urlparse(base_url)
    index_url = f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
    try:
        index_text, _ = fetch_url(index_url)
    except Exception:
        return []

    child_sitemaps = re.findall(r"https?://[^<]+-sitemap\.xml", index_text)
    records: list[PropertyRecord] = []
    seen: set[str] = set()

    def property_url_from_child_sitemap(sitemap_url: str) -> str:
        urls = parse_sitemap_urls(sitemap_url)
        property_urls = [
            property_root_url(url)
            for url in urls
            if re.search(r"/(?:apartments|communities|properties)/", url)
        ]
        return property_urls[0] if property_urls else ""

    with ThreadPoolExecutor(max_workers=24) as executor:
        property_urls = executor.map(property_url_from_child_sitemap, dict.fromkeys(child_sitemaps))

    for property_url in property_urls:
        if not property_url:
            continue
        if property_url in seen:
            continue
        seen.add(property_url)
        parts = [part for part in urlparse(property_url).path.strip("/").split("/") if part]
        if len(parts) < 3:
            continue
        state = parts[-3].upper() if len(parts[-3]) == 2 else ""
        records.append(
            PropertyRecord(
                name=title_from_slug(parts[-1]),
                city=title_from_slug(parts[-2]),
                state=state,
                source_url=property_url,
                confidence="Medium",
                property_type="MDU / Multi-Family",
                evidence={"G5 property sitemap"},
            )
        )
    return records


def is_submitted_page_corporate_record(record: PropertyRecord, final_url: str, organization_name: str) -> bool:
    parsed_record = urlparse(record.source_url or "")
    parsed_final = urlparse(final_url)
    same_page = (
        parsed_record.netloc.lower() == parsed_final.netloc.lower()
        and parsed_record.path.rstrip("/") == parsed_final.path.rstrip("/")
    )
    name_matches_org = bool(record.name) and record.name.lower() == organization_name.lower()
    return same_page or name_matches_org


def parse_embedded_json_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []

    def add_from_dict(value: dict[str, Any]) -> None:
        address_value = value.get("address")
        if isinstance(address_value, dict):
            address = clean_text(address_value.get("streetAddress") or address_value.get("address1"))
            city = clean_text(address_value.get("addressLocality") or address_value.get("city"))
            state = clean_text(address_value.get("addressRegion") or address_value.get("state")).upper()
            zip_code = clean_text(address_value.get("postalCode") or address_value.get("zip"))
        else:
            address = clean_text(
                value.get("streetAddress")
                or value.get("street_address")
                or value.get("address")
                or value.get("property_address")
            )
            city = clean_text(value.get("city") or value.get("addressLocality") or value.get("property_city"))
            state = clean_text(value.get("state") or value.get("addressRegion") or value.get("property_state")).upper()
            zip_code = clean_text(value.get("zip") or value.get("postalCode") or value.get("property_zip"))

        name = clean_text(
            value.get("name")
            or value.get("property_name")
            or value.get("title")
            or value.get("community_name")
        )
        source_url = clean_text(value.get("url") or value.get("property_url") or value.get("href")) or page_url
        if name and address and (city or state or zip_code):
            records.append(
                PropertyRecord(
                    name=name,
                    address=address,
                    city=city,
                    state=state,
                    zip=zip_code,
                    source_url=urljoin(page_url, source_url),
                    confidence="High" if city and state and zip_code else "Medium",
                    property_type="MDU / Multi-Family",
                    evidence={"Embedded JSON address data"},
                )
            )

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            add_from_dict(value)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    for script in soup.find_all("script"):
        raw = script.string or script.get_text("", strip=True)
        raw = clean_text(raw)
        if not raw or "{" not in raw:
            continue
        candidates = [raw]
        json_assignments = re.findall(
            r"(?:window\.__[A-Z_]+__|window\.__NEXT_DATA__|window\.__APP_INITIAL_STATE__|__INITIAL_STATE__|__NEXT_DATA__)\s*=\s*({.*?});",
            raw,
            flags=re.S,
        )
        candidates.extend(json_assignments)
        for candidate in candidates:
            payload = parse_jsonish_value(candidate)
            if payload is None:
                continue
            walk(payload)
    return records


def parse_asset_case_study_page(url: str) -> PropertyRecord | None:
    try:
        soup, final_url = soup_for(url)
    except Exception:
        return None
    title = clean_text(soup.title.string if soup.title and soup.title.string else "")
    name = re.split(r"\s+[|:-]\s+", title, maxsplit=1)[0]
    text = soup.get_text(" | ", strip=True)

    location_match = re.search(
        r"\|\s*([A-Za-z .'-]+),\s*([A-Z]{2}|[A-Za-z .'-]+)\s*\|\s*([^|]+?)\s*\|\s*\d{4}\s*\|",
        text,
    )
    city = ""
    state = ""
    category = ""
    if location_match:
        city = clean_text(location_match.group(1))
        state_value = clean_text(location_match.group(2))
        state = STATE_SLUGS.get(state_value.lower().replace(" ", "-"), state_value.upper())
        category = clean_text(location_match.group(3))

    record = PropertyRecord(
        name=name,
        city=city,
        state=state,
        source_url=final_url,
        confidence="Medium" if city and state else "Low",
        owner_management="Manager: Asset Living; Owner: not public on page",
        evidence={"Asset Living case study"},
    )
    detect_optional_fields(record, text)
    if re.search(r"multi\W?family|multifamily|multifamily community|garden-style multifamily", f"{category} {text}", re.IGNORECASE):
        record.property_type = "MDU / Multi-Family"
    elif re.search(r"build\W?to\W?rent", category, re.IGNORECASE):
        record.property_type = "SFR"
    elif not record.property_type and re.search(r"student|affordable|active adult", category, re.IGNORECASE):
        record.property_type = "MDU / Multi-Family"
    return record if record.name else None


def parse_asset_living_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    case_urls: set[str] = set()
    for link in soup.select("a[href*='/case-studies/']"):
        href = clean_text(link.get("href"))
        if not href or href.endswith("/resources/case-studies"):
            continue
        case_urls.add(urljoin(page_url, href))

    records: list[PropertyRecord] = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        for record in executor.map(parse_asset_case_study_page, sorted(case_urls)):
            if record:
                records.append(record)
    return records


def parse_bozzuto_records() -> list[PropertyRecord]:
    urls = parse_sitemap_urls("https://www.bozzuto.com/sitemap/properties_sitemap.xml")
    records: list[PropertyRecord] = []
    for url in dict.fromkeys(urls):
        if "/apartments-for-rent/" not in url:
            continue
        parts = [part for part in urlparse(url).path.strip("/").split("/") if part]
        if len(parts) < 4:
            continue
        records.append(
            PropertyRecord(
                name=title_from_slug(parts[-1]),
                city=title_from_slug(parts[-2]),
                state=parts[-3].upper(),
                source_url=url,
                confidence="Medium",
                property_type="MDU / Multi-Family",
                evidence={"Bozzuto property sitemap"},
            )
        )
    return records


def parse_rpm_records(page_url: str) -> list[PropertyRecord]:
    parsed = urlparse(page_url)
    search_url = f"{parsed.scheme}://{parsed.netloc}/find-a-community-post-search/"
    try:
        soup, final_url = soup_for(search_url)
    except Exception:
        return []

    records: list[PropertyRecord] = []
    for card in soup.select(".property-listings > .cell"):
        parts = [clean_text(part) for part in card.get_text("|", strip=True).split("|") if clean_text(part)]
        address = city = state = zip_code = ""
        for index, part in enumerate(parts[:-1]):
            if not re.match(
                r"^\d{1,6}\s+.+\b(?:Ave|Avenue|Blvd|Boulevard|Cir|Circle|Ct|Court|Dr|Drive|Hwy|Highway|Ln|Lane|Loop|Pkwy|Parkway|Pl|Place|Rd|Road|St|Street|Ter|Terrace|Trl|Trail|Way)\.?,?$",
                part,
                re.IGNORECASE,
            ):
                continue
            location_match = re.match(r"(?P<city>[A-Za-z .'-]+),\s+(?P<state>[A-Za-z .'-]+)\s+(?P<zip>\d{5}(?:-\d{4})?)$", parts[index + 1])
            if location_match:
                address = clean_text(part.rstrip(","))
                city = clean_text(location_match.group("city"))
                state = normalize_state(location_match.group("state"))
                zip_code = clean_text(location_match.group("zip"))
                break
        if not address:
            continue
        link = card.find("a", href=True)
        source_url = urljoin(final_url, clean_text(link.get("href")) if link else final_url)
        records.append(
            PropertyRecord(
                name=name_from_container(card, address),
                address=address,
                city=city,
                state=state,
                zip=zip_code,
                source_url=source_url,
                confidence="High",
                owner_management="Manager: RPM Living; Owner: not public on page",
                property_type="MDU / Multi-Family",
                evidence={"RPM listing card"},
            )
        )
    return records


def parse_cortland_records(sitemap_urls: list[str]) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for url in dict.fromkeys(sitemap_urls):
        parsed = urlparse(url)
        parts = [part for part in parsed.path.strip("/").split("/") if part]
        if len(parts) != 2 or parts[0].lower() != "apartments":
            continue
        slug = parts[1].lower()
        if slug.endswith("-metro") or slug.endswith("-apts") or slug in PROPERTY_SUBPAGE_SLUGS:
            continue
        records.append(
            PropertyRecord(
                name=title_from_slug(parts[1]),
                source_url=url,
                confidence="Low",
                owner_management="Owner/Manager: Cortland",
                property_type="MDU / Multi-Family",
                evidence={"Cortland apartment sitemap"},
            )
        )
    return records


def camden_record_from_item(item: dict[str, Any], page_url: str) -> PropertyRecord | None:
    name = clean_text(item.get("name"))
    city_state = clean_text(item.get("cityState"))
    city_state_match = re.fullmatch(r"(.+)-([a-z]{2})", city_state, flags=re.IGNORECASE)
    if not name or not city_state_match:
        return None

    address_value = clean_text(item.get("address"))
    city = title_from_slug(city_state_match.group(1))
    state = city_state_match.group(2).upper()
    zip_match = re.search(r"\b(\d{5}(?:-\d{4})?)\b\s*$", address_value)
    zip_code = zip_match.group(1) if zip_match else ""
    street = address_value
    if zip_code:
        street = re.sub(rf"\s*{re.escape(zip_code)}\s*$", "", street)
    street = re.sub(rf"\s*,?\s*{re.escape(city)},?\s*{state}\s*$", "", street, flags=re.IGNORECASE)
    street = clean_text(street)

    slug = clean_text(item.get("slug")) or slugify(name)
    source_url = urljoin(page_url, f"/apartments/{city_state}/{slug}")
    teaser = item.get("teaser") if isinstance(item.get("teaser"), dict) else {}
    starting_price = clean_text(teaser.get("startingPrice") or teaser.get("totalRentStartingPrice"))
    return PropertyRecord(
        name=name,
        address=street,
        city=city,
        state=state,
        zip=zip_code,
        source_url=source_url,
        confidence="High" if street and zip_code else "Medium",
        owner_management="Owner/Manager: Camden Property Trust",
        property_type="MDU / Multi-Family",
        lease_up_future="Yes" if clean_text(item.get("status")).upper() in {"COMING_SOON", "NEW", "LEASE_UP"} else "",
        average_property_rent=f"${starting_price}" if starting_price and starting_price.isdigit() else "",
        evidence={"Camden Next.js communities"},
    )


def parse_camden_records(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    next_data = soup.select_one("#__NEXT_DATA__")
    if not next_data or not next_data.string:
        return records

    try:
        payload = json.loads(next_data.string)
    except json.JSONDecodeError:
        return records

    page_props = payload.get("props", {}).get("pageProps", {})
    city_slugs = [
        clean_text(city.get("slug"))
        for city in page_props.get("corporatePageHome", {}).get("homePageOurCities", [])
        if isinstance(city, dict) and clean_text(city.get("slug"))
    ]
    for item in page_props.get("carouselCommunities", []):
        if isinstance(item, dict):
            record = camden_record_from_item(item, page_url)
            if record:
                records.append(record)

    root = f"{urlparse(page_url).scheme}://{urlparse(page_url).netloc}"
    for city_slug in dict.fromkeys(city_slugs):
        try:
            city_soup, city_url = soup_for(urljoin(root, f"/apartments/{city_slug}"))
        except Exception:
            continue
        city_next_data = city_soup.select_one("#__NEXT_DATA__")
        if not city_next_data or not city_next_data.string:
            continue
        try:
            city_payload = json.loads(city_next_data.string)
        except json.JSONDecodeError:
            continue
        communities = city_payload.get("props", {}).get("pageProps", {}).get("communities", [])
        for item in communities:
            if isinstance(item, dict):
                record = camden_record_from_item(item, city_url)
                if record:
                    records.append(record)
    return records


def sitemap_candidates(base_url: str) -> list[str]:
    parsed = urlparse(base_url)
    root = f"{parsed.scheme}://{parsed.netloc}"
    candidates = [
        urljoin(root, "/sitemap.xml"),
        urljoin(root, "/siteindex.xml"),
        urljoin(root, "/sitemap_index.xml"),
        urljoin(root, "/sitemap-index.xml"),
        urljoin(root, "/post-sitemap.xml"),
        urljoin(root, "/property-sitemap.xml"),
        urljoin(root, "/properties-sitemap.xml"),
        urljoin(root, "/apartments-sitemap.xml"),
        urljoin(root, "/sites/default/files/sitemap.xml"),
    ]
    try:
        robots_text, _ = fetch_url(urljoin(root, "/robots.txt"))
        for match in re.finditer(r"(?im)^\s*Sitemap:\s*(\S+)\s*$", robots_text):
            candidates.append(clean_text(match.group(1)))
    except Exception:
        pass
    return list(dict.fromkeys(candidates))


def parse_sitemap_urls(url: str, seen: set[str] | None = None, depth: int = 0) -> list[str]:
    if seen is None:
        seen = set()
    if url in seen or depth > 2:
        return []
    seen.add(url)

    try:
        xml_text, _ = fetch_url(url)
        root = ET.fromstring(xml_text)
    except Exception:
        return []

    urls: list[str] = []
    for element in root.iter():
        if element.tag.endswith("loc") and element.text:
            loc = clean_text(element.text)
            if loc.lower().endswith(".xml"):
                urls.extend(parse_sitemap_urls(loc, seen=seen, depth=depth + 1))
            else:
                urls.append(loc)
    return urls


def parse_property_from_path(url: str) -> PropertyRecord | None:
    parsed = urlparse(url)
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if parts and parts[-1].lower() in PROPERTY_SUBPAGE_SLUGS:
        parts = parts[:-1]
        parsed = parsed._replace(path="/" + "/".join(parts) + "/")
        url = parsed.geturl()
    if len(parts) < 3:
        return None

    if parts[0].lower() in {"apartments", "apartment", "communities", "community", "properties", "property"}:
        city_state_match = re.fullmatch(r"(.+)-([a-z]{2})", parts[1], flags=re.IGNORECASE)
        if city_state_match and city_state_match.group(2).upper() in STATE_CODES:
            property_slug = parts[2]
            if property_slug.lower() in {"apartments", "properties", "communities", "floorplans"}:
                return None
            return PropertyRecord(
                name=title_from_slug(property_slug),
                city=title_from_slug(city_state_match.group(1)),
                state=city_state_match.group(2).upper(),
                source_url=url,
                confidence="Medium",
                property_type="MDU / Multi-Family",
                evidence={"Sitemap city-state path"},
            )

    state_index = next((i for i, part in enumerate(parts) if part.lower() in STATE_SLUGS), None)
    if state_index is None or state_index + 2 >= len(parts):
        return None

    state_slug = parts[state_index].lower()
    city_slug = parts[state_index + 1]
    property_slug = parts[state_index + 2]
    if property_slug.lower() in {"apartments", "properties", "communities", "floorplans"}:
        return None

    return PropertyRecord(
        name=title_from_slug(property_slug),
        city=title_from_slug(city_slug),
        state=STATE_SLUGS[state_slug],
        source_url=url,
        confidence="Medium",
        evidence={"Sitemap path"},
    )


@dataclass(frozen=True)
class ParserSpec:
    name: str
    parse: Callable[[BeautifulSoup, str], list[PropertyRecord]]


GENERIC_SOUP_PARSERS = [
    ParserSpec("JSON-LD", parse_jsonld_records),
    ParserSpec("HTML microdata", parse_html_microdata_records),
    ParserSpec("RDFa structured data", parse_rdfa_records),
    ParserSpec("Visible address blocks", parse_visible_address_records),
    ParserSpec("Listing card address blocks", parse_listing_card_records),
    ParserSpec("Table property layouts", parse_table_layout_records),
    ParserSpec("Repeated listing cards", parse_repeated_listing_records),
    ParserSpec("Repli360 community cards", parse_repli360_records),
    ParserSpec("LiveBH embedded data", parse_livebh_records),
    ParserSpec("Embedded JSON address data", parse_embedded_json_records),
    ParserSpec("Inline JS state objects", parse_inline_js_records),
    ParserSpec("Portfolio page links", parse_portfolio_link_records),
    ParserSpec("External community links", parse_external_community_link_records),
    ParserSpec("Google My Maps KML", parse_google_mymaps_records),
    ParserSpec("Map embedded payloads", parse_map_payload_records),
    ParserSpec("Downloadable data links", parse_download_link_records),
    ParserSpec("Discovered REST property APIs", parse_discovered_api_records),
    ParserSpec("Asset Living case studies", parse_asset_living_records),
]


def run_generic_parsers(soup: BeautifulSoup, page_url: str) -> list[PropertyRecord]:
    records: list[PropertyRecord] = []
    for parser in GENERIC_SOUP_PARSERS:
        try:
            records.extend(parser.parse(soup, page_url))
        except Exception:
            continue
    return records


def detect_optional_fields(record: PropertyRecord, text: str) -> None:
    lowered = text.lower()
    construction_patterns = [
        ("Garden", r"garden[- ]style|garden[- ]style\s+(?:apartment|unit|home|community)s?|garden\s+(?:apartment|unit|home|community)s?|no more than three stories|three-story|3-story"),
        ("Mid-rise", r"\bmid[- ]?rise\b|\bmiddle[- ]?rise\b"),
        ("High-rise", r"\bhigh[- ]?rise\b"),
        ("Podium/Platform", r"\bpodium\b|\bplatform\b"),
        ("Wrap", r"\bwrap\b|wrap-style"),
        ("BTR/SFR", r"\bbtr\b|build[- ]to[- ]rent|single[- ]family rental|\bsfr\b"),
    ]
    for label, pattern in construction_patterns:
        if re.search(pattern, lowered):
            record.construction_type = label
            break

    pms_matches = []
    for pms in ["Yardi", "Entrata", "RealPage", "OneSite", "ResMan", "AppFolio", "MRI", "Buildium"]:
        if pms.lower() in lowered:
            pms_matches.append(pms)
    record.pms_type = ", ".join(dict.fromkeys(pms_matches))

    if re.search(r"\bhmo\b|house in multiple occupation|houses in multiple occupation", lowered):
        record.property_type = "HMO"
    elif re.search(r"\bsfr\b|single[- ]family residential|single[- ]family rental|single family home|single-family home|build[- ]to[- ]rent|\bbtr\b", lowered):
        record.property_type = "SFR"
    elif re.search(r"\bmdu\b|multi[- ]dwelling unit|multi[- ]family|multifamily|apartment community|apartment homes|apartments|townhomes", lowered):
        record.property_type = "MDU / Multi-Family"

    record.student_housing = "Yes" if re.search(
        r"student housing|student apartments|student living|student community|off[- ]campus housing|off[- ]campus apartments",
        lowered,
    ) else ""
    record.senior_living = "Yes" if re.search(r"senior living|55\+|active adult|assisted living", lowered) else ""
    record.retail_commercial_units = "Yes" if re.search(r"retail|commercial space|mixed-use|storefront", lowered) else ""
    record.affordable_units = "Yes" if re.search(r"affordable|income restricted|income-restricted|section 8|tax credit|lihtc", lowered) else ""

    units_match = TOTAL_UNITS_RE.search(text)
    if units_match:
        record.total_units = units_match.group(1) or units_match.group(2) or ""

    management_match = MANAGEMENT_RE.search(text)
    if management_match:
        record.owner_management = f"Manager: {trim_entity(management_match.group(1))}"

    owner_match = OWNER_RE.search(text)
    if owner_match:
        record.owner_management = f"Owner: {trim_entity(owner_match.group(1))}"

    price_range_match = PRICE_RANGE_RE.search(text)
    if price_range_match:
        record.average_property_rent = f"${price_range_match.group(1)} - ${price_range_match.group(2)}"
        return

    rent_match = RENT_RE.search(text)
    if rent_match:
        record.average_property_rent = f"${rent_match.group(1)}"


def merge_records(records: list[PropertyRecord]) -> list[PropertyRecord]:
    merged: dict[str, PropertyRecord] = {}
    for record in records:
        key = record.key()
        if key not in merged:
            merged[key] = record
            continue
        existing = merged[key]
        for field_name in [
            "name",
            "address",
            "city",
            "zip",
            "state",
            "source_url",
            "total_units",
            "owner_management",
            "lease_up_future",
            "property_type",
            "construction_type",
            "pms_type",
            "student_housing",
            "senior_living",
            "retail_commercial_units",
            "affordable_units",
            "average_property_rent",
        ]:
            if not getattr(existing, field_name) and getattr(record, field_name):
                setattr(existing, field_name, getattr(record, field_name))
        existing.evidence.update(record.evidence)
        if existing.confidence != "High" and record.confidence == "High":
            existing.confidence = "High"
        elif existing.confidence == "Low" and record.confidence == "Medium":
            existing.confidence = "Medium"
    return list(merged.values())


def enrich_record(record: PropertyRecord) -> PropertyRecord:
    if not record.source_url:
        return record
    try:
        soup, final_url = soup_for(record.source_url)
    except Exception:
        return record

    script_text = " ".join(script.get_text(" ", strip=True) for script in soup.find_all("script"))
    page_text = f"{soup.get_text(' ', strip=True)} {script_text}"
    detect_optional_fields(record, page_text)
    candidate_records = (
        parse_jsonld_records(soup, final_url)
        + parse_html_microdata_records(soup, final_url)
        + parse_rdfa_records(soup, final_url)
        + parse_embedded_json_records(soup, final_url)
        + parse_inline_js_records(soup, final_url)
        + parse_visible_address_records(soup, final_url)
    )
    for candidate in candidate_records:
        for field_name in [
            "address",
            "city",
            "zip",
            "state",
            "total_units",
            "owner_management",
            "lease_up_future",
            "property_type",
            "construction_type",
            "pms_type",
            "student_housing",
            "senior_living",
            "retail_commercial_units",
            "affordable_units",
            "average_property_rent",
        ]:
            if not getattr(record, field_name) and getattr(candidate, field_name):
                setattr(record, field_name, getattr(candidate, field_name))
        record.evidence.update(candidate.evidence)

    record.evidence.add("Property page enrichment")
    if record.address and record.name:
        record.confidence = "High"
    return record


def enrich_records_concurrently(records: list[PropertyRecord], max_workers: int = 12) -> list[PropertyRecord]:
    if not records:
        return []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        return list(executor.map(enrich_record, records))


REUSABLE_STRATEGY_LABELS = {
    "JSON-LD",
    "HTML microdata",
    "RDFa structured data",
    "Visible address block",
    "Listing card address",
    "Table property layout",
    "Repeated listing card",
    "Repli360 community card",
    "LiveBH embedded property data",
    "Embedded JSON address data",
    "Inline JSON script data",
    "Inline JS state object",
    "Inline JS property array",
    "Portfolio page link",
    "External portfolio community link",
    "Google My Maps KML",
    "Map embedded property data",
    "Downloadable JSON data",
    "Downloadable CSV data",
    "Downloadable Excel data",
    "Discovered REST property API",
    "LeaseLabs property API",
    "Cardinal portfolio card",
    "Cardinal external property website address",
    "WinnCompanies property API",
    "ZRS inline locations",
    "Bell mapbox properties",
    "TMO localized locations",
    "FPA current portfolio card",
    "Related property card",
    "RangeWater city property card",
    "RangeWater map marker",
    "Essex communities API",
    "UDR market community card",
    "Harbor Group portfolio card",
    "GID property card",
    "GID external property website address",
    "Cushman Coveo lease property",
    "MAAC sitemap property",
    "MAAC homepage lease-up property",
    "Greystar embedded listing data",
    "Bozzuto property sitemap",
    "G5 property sitemap",
    "RPM listing card",
    "Cortland apartment sitemap",
    "Camden Next.js communities",
    "Asset Living case study",
}


def normalize_strategy_label(label: str) -> str:
    label = clean_text(label)
    if label.startswith("Google My Maps folder:"):
        return "Google My Maps KML"
    return label if label in REUSABLE_STRATEGY_LABELS else ""


def strategy_url_key(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/") or "/"
    return f"{host}{path}"


def load_learned_strategy_store() -> dict[str, Any]:
    if not LEARNED_STRATEGIES_PATH.exists():
        return {"version": LEARNED_STRATEGY_VERSION, "sites": {}}
    try:
        store = json.loads(LEARNED_STRATEGIES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"version": LEARNED_STRATEGY_VERSION, "sites": {}}
    if not isinstance(store, dict):
        return {"version": LEARNED_STRATEGY_VERSION, "sites": {}}
    sites = store.get("sites")
    if not isinstance(sites, dict):
        store["sites"] = {}
    store["version"] = LEARNED_STRATEGY_VERSION
    return store


def save_learned_strategy_store(store: dict[str, Any]) -> None:
    try:
        temp_path = LEARNED_STRATEGIES_PATH.with_suffix(".tmp")
        temp_path.write_text(json.dumps(store, indent=2, sort_keys=True), encoding="utf-8")
        temp_path.replace(LEARNED_STRATEGIES_PATH)
    except Exception:
        pass


def learned_strategy_entries_for_url(url: str) -> list[dict[str, Any]]:
    store = load_learned_strategy_store()
    parsed = urlparse(url)
    host = parsed.netloc.lower().removeprefix("www.")
    key = strategy_url_key(url)
    sites = store.get("sites", {})
    entries: list[dict[str, Any]] = []
    exact = sites.get(key)
    if isinstance(exact, dict):
        entries.append(exact)
    host_entries = [
        entry
        for entry in sites.values()
        if isinstance(entry, dict)
        and entry.get("host") == host
        and entry is not exact
    ]
    host_entries.sort(key=lambda entry: clean_text(entry.get("updated_at")), reverse=True)
    entries.extend(host_entries)
    return entries


def learned_strategy_labels_for_url(url: str) -> tuple[list[str], int]:
    labels: list[str] = []
    expected_count = 0
    for entry in learned_strategy_entries_for_url(url):
        if not expected_count:
            try:
                expected_count = int(entry.get("result_count") or 0)
            except (TypeError, ValueError):
                expected_count = 0
        for label in entry.get("strategies", []):
            normalized = normalize_strategy_label(label)
            if normalized and normalized not in labels:
                labels.append(normalized)
    return labels, expected_count


def remember_successful_strategy(page_url: str, organization_name: str, records: list[PropertyRecord]) -> None:
    if not records:
        return
    strategies = sorted(
        {
            normalized
            for record in records
            for evidence in record.evidence
            for normalized in [normalize_strategy_label(evidence)]
            if normalized
        }
    )
    if not strategies:
        return

    parsed = urlparse(page_url)
    host = parsed.netloc.lower().removeprefix("www.")
    key = strategy_url_key(page_url)
    store = load_learned_strategy_store()
    store.setdefault("sites", {})[key] = {
        "host": host,
        "path": parsed.path.rstrip("/") or "/",
        "url": parsed._replace(fragment="").geturl(),
        "organization_name": organization_name,
        "strategies": strategies,
        "result_count": len(records),
        "address_count": sum(1 for record in records if record.address),
        "updated_at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    }
    save_learned_strategy_store(store)


def learned_sitemap_urls(final_url: str, cached_sitemap_urls: list[str] | None) -> list[str]:
    if cached_sitemap_urls is not None:
        return cached_sitemap_urls
    sitemap_urls: list[str] = []
    for sitemap_url in sitemap_candidates(final_url):
        sitemap_urls.extend(parse_sitemap_urls(sitemap_url))
    return sitemap_urls


def run_learned_strategy_parsers(
    labels: list[str],
    soup: BeautifulSoup,
    final_url: str,
    organization_label: str,
    cached_sitemap_urls: list[str] | None = None,
) -> tuple[list[PropertyRecord], list[str] | None]:
    records: list[PropertyRecord] = []
    used_groups: set[str] = set()
    sitemap_urls = cached_sitemap_urls

    def get_sitemap_urls() -> list[str]:
        nonlocal sitemap_urls
        sitemap_urls = learned_sitemap_urls(final_url, sitemap_urls)
        return sitemap_urls

    for raw_label in labels:
        label = normalize_strategy_label(raw_label)
        if not label:
            continue
        try:
            if label == "JSON-LD":
                records.extend(parse_jsonld_records(soup, final_url))
            elif label == "HTML microdata":
                records.extend(parse_html_microdata_records(soup, final_url))
            elif label == "RDFa structured data":
                records.extend(parse_rdfa_records(soup, final_url))
            elif label == "Visible address block":
                records.extend(parse_visible_address_records(soup, final_url))
            elif label == "Listing card address":
                records.extend(parse_listing_card_records(soup, final_url))
            elif label == "Table property layout":
                records.extend(parse_table_layout_records(soup, final_url))
            elif label == "Repeated listing card":
                records.extend(parse_repeated_listing_records(soup, final_url))
            elif label == "Repli360 community card":
                records.extend(parse_repli360_records(soup, final_url))
            elif label == "LiveBH embedded property data":
                records.extend(parse_livebh_records(soup, final_url))
            elif label == "Embedded JSON address data":
                records.extend(parse_embedded_json_records(soup, final_url))
            elif label in {"Inline JSON script data", "Inline JS state object", "Inline JS property array"}:
                if "inline-js" not in used_groups:
                    records.extend(parse_inline_js_records(soup, final_url))
                    used_groups.add("inline-js")
            elif label == "Portfolio page link":
                records.extend(parse_portfolio_link_records(soup, final_url))
            elif label == "External portfolio community link":
                records.extend(parse_external_community_link_records(soup, final_url))
            elif label == "Google My Maps KML":
                records.extend(parse_google_mymaps_records(soup, final_url))
            elif label == "Map embedded property data":
                records.extend(parse_map_payload_records(soup, final_url))
            elif label in {"Downloadable JSON data", "Downloadable CSV data", "Downloadable Excel data"}:
                if "download-links" not in used_groups:
                    records.extend(parse_download_link_records(soup, final_url))
                    used_groups.add("download-links")
            elif label == "Discovered REST property API":
                records.extend(parse_discovered_api_records(soup, final_url))
            elif label == "LeaseLabs property API":
                records.extend(parse_leaselabs_api_records(soup, final_url, organization_label))
            elif label in {"Cardinal portfolio card", "Cardinal external property website address"}:
                if "cardinal" not in used_groups:
                    records.extend(parse_cardinal_portfolio_records(soup, final_url))
                    used_groups.add("cardinal")
            elif label == "WinnCompanies property API":
                records.extend(parse_winn_records(final_url))
            elif label == "ZRS inline locations":
                records.extend(parse_zrs_records(soup, final_url))
            elif label == "Bell mapbox properties":
                records.extend(parse_bell_records(soup))
            elif label == "TMO localized locations":
                records.extend(parse_tmo_records(soup, final_url))
            elif label == "FPA current portfolio card":
                records.extend(parse_fpa_records(soup, final_url))
            elif label == "Related property card":
                records.extend(parse_related_records(soup, final_url))
            elif label in {"RangeWater city property card", "RangeWater map marker"}:
                if "rangewater" not in used_groups:
                    records.extend(parse_rangewater_records(soup, final_url))
                    used_groups.add("rangewater")
            elif label == "Essex communities API":
                records.extend(parse_essex_records(final_url))
            elif label == "UDR market community card":
                records.extend(parse_udr_records(soup, final_url))
            elif label == "Harbor Group portfolio card":
                records.extend(parse_harbor_group_records(soup, final_url))
            elif label in {"GID property card", "GID external property website address"}:
                if "gid" not in used_groups:
                    records.extend(parse_gid_records(soup, final_url))
                    used_groups.add("gid")
            elif label == "Cushman Coveo lease property":
                records.extend(parse_cushman_coveo_records(soup, final_url))
            elif label in {"MAAC sitemap property", "MAAC homepage lease-up property"}:
                if "maac" not in used_groups:
                    urls = get_sitemap_urls()
                    records.extend(parse_maac_sitemap_records(urls))
                    records.extend(parse_maac_homepage_records(soup, urls))
                    used_groups.add("maac")
            elif label == "Greystar embedded listing data":
                records.extend(parse_greystar_records(get_sitemap_urls()))
            elif label == "Bozzuto property sitemap":
                records.extend(parse_bozzuto_records())
            elif label == "G5 property sitemap":
                records.extend(parse_g5_property_sitemap_records(final_url))
            elif label == "RPM listing card":
                records.extend(parse_rpm_records(final_url))
            elif label == "Cortland apartment sitemap":
                records.extend(parse_cortland_records(get_sitemap_urls()))
            elif label == "Camden Next.js communities":
                records.extend(parse_camden_records(soup, final_url))
            elif label == "Asset Living case study":
                records.extend(parse_asset_living_records(soup, final_url))
        except Exception:
            continue
    return records, sitemap_urls


def learned_records_are_sufficient(records: list[PropertyRecord], expected_count: int) -> bool:
    if not records:
        return False
    if expected_count <= 0:
        return True
    actual_count = len(merge_records(records))
    return actual_count >= max(1, int(expected_count * LEARNED_STRATEGY_SUCCESS_RATIO))


def is_related_properties_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.netloc.lower().endswith("related.com") and parsed.path.rstrip("/") == "/our-company/properties"


def related_properties_dataframe(start_url: str) -> tuple[pd.DataFrame, list[str]]:
    warnings: list[str] = []
    records = parse_related_records(BeautifulSoup("", "html.parser"), start_url)
    if not records:
        empty_df = pd.DataFrame(columns=OUTPUT_COLUMNS)
        empty_df.attrs["organization_name"] = "Related Companies"
        warnings.append(
            "Related is temporarily rate-limiting portfolio requests. Wait a few minutes, then rerun the snapshot."
        )
        return empty_df, warnings

    final_records = merge_records(records)
    remember_successful_strategy(start_url, "Related Companies", final_records)
    rows = [record.to_row() for record in final_records]
    df = pd.DataFrame(rows, columns=OUTPUT_COLUMNS).drop_duplicates()
    df.attrs["organization_name"] = "Related Companies"
    missing_addresses = int(df["Address"].eq("").sum()) if not df.empty else 0
    if missing_addresses:
        warnings.append(f"{missing_addresses} result(s) are missing street addresses. The CSV still includes the available property-level source URLs.")
    return df, warnings


def extract_properties(start_url: str) -> tuple[pd.DataFrame, list[str]]:
    warnings: list[str] = []
    normalized_url = canonical_portfolio_url(normalize_url(start_url))
    if not normalized_url:
        empty_df = pd.DataFrame(columns=OUTPUT_COLUMNS)
        empty_df.attrs["organization_name"] = "portfolio"
        return empty_df, ["Enter a valid website URL."]

    if is_related_properties_url(normalized_url):
        return related_properties_dataframe(normalized_url)

    try:
        soup, final_url = soup_for(normalized_url)
    except Exception as exc:
        empty_df = pd.DataFrame(columns=OUTPUT_COLUMNS)
        empty_df.attrs["organization_name"] = "portfolio"
        return empty_df, [f"Could not load the URL: {exc}"]

    script_text = " ".join(script.get_text(" ", strip=True) for script in soup.find_all("script"))
    page_text = f"{soup.get_text(' ', strip=True)} {script_text}"
    organization_name = organization_name_from_page(soup, final_url)
    organization_label = organization_relationship_label(organization_name, page_text)
    host = urlparse(final_url).netloc.lower()
    records: list[PropertyRecord] = []
    learned_labels, learned_expected_count = learned_strategy_labels_for_url(final_url)
    if host.endswith("gid.com") and "GID property card" not in learned_labels:
        learned_labels = []
        learned_expected_count = 0
    sitemap_urls: list[str] = []
    learned_records, learned_sitemaps = run_learned_strategy_parsers(
        learned_labels,
        soup,
        final_url,
        organization_label,
    )
    if learned_sitemaps:
        sitemap_urls = learned_sitemaps

    if learned_records_are_sufficient(learned_records, learned_expected_count):
        records.extend(learned_records)
    else:
        if host.endswith("cardinalgroup.com"):
            records.extend(parse_cardinal_portfolio_records(soup, final_url))
        elif host.endswith("cushmanwakefield.com"):
            records.extend(parse_cushman_coveo_records(soup, final_url))
        else:
            records.extend(run_generic_parsers(soup, final_url))
            records.extend(parse_leaselabs_api_records(soup, final_url, organization_label))

        if not host.endswith(("cardinalgroup.com", "cushmanwakefield.com")) and not sitemap_urls:
            for sitemap_url in sitemap_candidates(final_url):
                sitemap_urls.extend(parse_sitemap_urls(sitemap_url))
        if host.endswith("maac.com"):
            records.extend(parse_maac_sitemap_records(sitemap_urls))
            records.extend(parse_maac_homepage_records(soup, sitemap_urls))
        elif host.endswith("greystar.com"):
            records.extend(parse_greystar_records(sitemap_urls))
        elif host.endswith("bozzuto.com"):
            records.extend(parse_bozzuto_records())
        elif host.endswith("winncompanies.com"):
            records.extend(parse_winn_records(final_url))
        elif host.endswith("rpmliving.com"):
            records.extend(parse_rpm_records(final_url))
        elif host.endswith("cortland.com"):
            records.extend(parse_cortland_records(sitemap_urls))
        elif host.endswith("camdenliving.com"):
            records.extend(parse_camden_records(soup, final_url))
        elif host.endswith("zrsapartments.com"):
            records.extend(parse_zrs_records(soup, final_url))
        elif host.endswith("bellpartnersinc.com"):
            records.extend(parse_bell_records(soup))
        elif host.endswith("tmo.com"):
            records.extend(parse_tmo_records(soup, final_url))
        elif host.endswith("fpamf.com"):
            records.extend(parse_fpa_records(soup, final_url))
        elif host.endswith("related.com"):
            records.extend(parse_related_records(soup, final_url))
        elif host.endswith("liverangewater.com"):
            records.extend(parse_rangewater_records(soup, final_url))
        elif host.endswith("essexapartmenthomes.com"):
            records.extend(parse_essex_records(final_url))
        elif host.endswith("udr.com"):
            records = parse_udr_records(soup, final_url)
        elif host.endswith("harborgroupint.com"):
            records.extend(parse_harbor_group_records(soup, final_url))
        elif host.endswith("gid.com"):
            records = parse_gid_records(soup, final_url)
        elif host.endswith("cushmanwakefield.com"):
            records = [record for record in records if "Cushman Coveo lease property" in record.evidence]
        elif "G5_PLATFORM_ID" in page_text or "g5-c-" in page_text:
            records.extend(parse_g5_property_sitemap_records(final_url))
        else:
            for candidate in dict.fromkeys(sitemap_urls):
                record = parse_property_from_path(candidate)
                if record:
                    records.append(record)

    records = merge_records(records)
    records = [
        record
        for record in records
        if not (
            is_submitted_page_corporate_record(record, final_url, organization_name)
            and not (
                {
                    "Listing card address",
                    "Table property layout",
                    "Repeated listing card",
                    "Portfolio page link",
                    "Repli360 community card",
                    "LiveBH embedded property data",
                    "Greystar embedded listing data",
                    "Asset Living case study",
                    "External portfolio community link",
                    "HTML microdata",
                    "RDFa structured data",
                    "Inline JSON script data",
                    "Inline JS state object",
                    "Inline JS property array",
                    "Map embedded property data",
                    "Downloadable JSON data",
                    "Downloadable CSV data",
                    "Downloadable Excel data",
                    "Discovered REST property API",
                    "MAAC sitemap property",
                    "MAAC homepage lease-up property",
                    "Bozzuto property sitemap",
                    "G5 property sitemap",
                    "WinnCompanies property API",
                    "LeaseLabs property API",
                    "RPM listing card",
                    "Camden Next.js communities",
                    "ZRS inline locations",
                    "Bell mapbox properties",
                    "TMO localized locations",
                    "Google My Maps KML",
                    "Cardinal portfolio card",
                    "Related property card",
                    "RangeWater city property card",
                    "RangeWater map marker",
                    "Essex communities API",
                    "UDR market community card",
                    "Harbor Group portfolio card",
                    "GID property card",
                    "Cushman Coveo lease property",
                }
                & record.evidence
            )
        )
    ]
    if any("Bell mapbox properties" in record.evidence for record in records):
        records = [
            record
            for record in records
            if "Bell mapbox properties" in record.evidence
        ]
    if any("TMO localized locations" in record.evidence for record in records):
        records = [
            record
            for record in records
            if "TMO localized locations" in record.evidence
        ]
    if any("G5 property sitemap" in record.evidence for record in records):
        records = [
            record
            for record in records
            if "G5 property sitemap" in record.evidence
        ]
    if any("Cardinal portfolio card" in record.evidence for record in records):
        records = [
            record
            for record in records
            if "Cardinal portfolio card" in record.evidence
        ]
    if any("RangeWater city property card" in record.evidence for record in records):
        records = [
            record
            for record in records
            if {"RangeWater city property card", "RangeWater map marker"} & record.evidence
        ]
    if any("RangeWater map marker" in record.evidence for record in records):
        records = [
            record
            for record in records
            if "RangeWater map marker" in record.evidence
        ]
    if any("UDR market community card" in record.evidence for record in records):
        records = [
            record
            for record in records
            if "UDR market community card" in record.evidence
        ]
    if any("Harbor Group portfolio card" in record.evidence for record in records):
        records = [
            record
            for record in records
            if "Harbor Group portfolio card" in record.evidence
        ]
    if any("GID property card" in record.evidence for record in records):
        records = [
            record
            for record in records
            if "GID property card" in record.evidence
        ]
    if any("Cushman Coveo lease property" in record.evidence for record in records):
        records = [
            record
            for record in records
            if "Cushman Coveo lease property" in record.evidence
        ]
    if not records:
        warnings.append("No properties were found from structured data, maps, portfolio links, API/download feeds, sitemap paths, or visible address blocks.")
        empty_df = pd.DataFrame(columns=OUTPUT_COLUMNS)
        empty_df.attrs["organization_name"] = organization_name
        return empty_df, warnings

    platform_records = [
        record
        for record in records
        if ({"Repli360 community card", "LiveBH embedded property data", "Greystar embedded listing data", "Asset Living case study", "Embedded JSON address data", "Listing card address", "Table property layout", "Repeated listing card", "HTML microdata", "RDFa structured data", "Inline JSON script data", "Inline JS state object", "Inline JS property array", "Map embedded property data", "Downloadable JSON data", "Downloadable CSV data", "Downloadable Excel data", "Discovered REST property API", "WinnCompanies property API", "LeaseLabs property API", "RPM listing card", "Camden Next.js communities", "ZRS inline locations", "Bell mapbox properties", "TMO localized locations", "Google My Maps KML", "Cardinal portfolio card", "Related property card", "RangeWater city property card", "RangeWater map marker", "Essex communities API", "UDR market community card", "Harbor Group portfolio card", "GID property card", "Cushman Coveo lease property"} & record.evidence)
        and (record.address or {"Asset Living case study", "Cardinal portfolio card", "Related property card", "RangeWater city property card", "Harbor Group portfolio card", "GID property card"} & record.evidence)
    ]
    maac_records = [
        record
        for record in records
        if {"MAAC sitemap property", "MAAC homepage lease-up property"} & record.evidence
    ]
    bozzuto_records = [record for record in records if "Bozzuto property sitemap" in record.evidence]
    g5_records = [record for record in records if "G5 property sitemap" in record.evidence]
    records_to_enrich = [
        record
        for record in records
        if record not in platform_records
        and record not in maac_records
        and record not in bozzuto_records
        and record not in g5_records
    ]
    if g5_records:
        records_to_enrich = []
    enriched_records = (
        platform_records
        + enrich_records_concurrently(maac_records)
        + enrich_records_concurrently(bozzuto_records)
        + enrich_records_concurrently(g5_records)
        + enrich_records_concurrently(records_to_enrich[:150])
    )
    if len(records_to_enrich) > 150:
        warnings.append(f"Found {len(records_to_enrich)} candidate properties needing page enrichment; enriched the first 150 to keep the run responsive.")

    final_records = merge_records(enriched_records)
    for record in final_records:
        apply_known_property_overrides(record)
        if not record.owner_management:
            record.owner_management = organization_label
    remember_successful_strategy(final_url, organization_name, final_records)
    rows = [record.to_row() for record in final_records]
    df = pd.DataFrame(rows, columns=OUTPUT_COLUMNS).drop_duplicates()
    df.attrs["organization_name"] = organization_name
    missing_addresses = int(df["Address"].eq("").sum()) if not df.empty else 0
    if missing_addresses:
        warnings.append(f"{missing_addresses} result(s) are missing street addresses. The CSV still includes the available property-level source URLs.")
    return df, warnings


def ranking_value(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return clean_text(value)


def hq_state_value(value: Any) -> str:
    state = clean_text(value)
    if "-" in state:
        suffix = state.rsplit("-", 1)[-1].strip()
        if len(suffix) == 2:
            return suffix.upper()
    return normalize_state(state)


def ranking_lookup_key(value: str) -> str:
    key = organization_lookup_base_key(value)
    return ORGANIZATION_LOOKUP_ALIASES.get(key, key)


def ranking_alias_signature() -> tuple[tuple[str, str], ...]:
    return tuple(sorted(ORGANIZATION_LOOKUP_ALIASES.items()))


def ranking_fuzzy_score(lookup_key: str, candidate_key: str) -> float:
    if not lookup_key or not candidate_key:
        return 0.0
    sequence_score = SequenceMatcher(None, lookup_key, candidate_key).ratio()
    lookup_tokens = set(lookup_key.split())
    candidate_tokens = set(candidate_key.split())
    if not lookup_tokens or not candidate_tokens:
        return sequence_score
    token_overlap = len(lookup_tokens & candidate_tokens) / max(len(lookup_tokens), len(candidate_tokens))
    return max(sequence_score, (sequence_score * 0.65) + (token_overlap * 0.35))


def fuzzy_ranking_match(lookup_key: str, role_rankings: dict[str, dict[str, str]]) -> dict[str, str] | None:
    if len(lookup_key) < 5:
        return None

    best_key = ""
    best_score = 0.0
    for candidate_key in role_rankings:
        score = ranking_fuzzy_score(lookup_key, candidate_key)
        if score > best_score:
            best_key = candidate_key
            best_score = score

    if best_key and best_score >= RANKING_FUZZY_MATCH_THRESHOLD:
        return role_rankings[best_key]
    return None


def ranking_matches_for_organization(
    rankings: dict[str, dict[str, dict[str, str]]],
    role: str,
    organization: str,
) -> list[dict[str, str]]:
    role_key = "Manager" if "manager" in role.lower() and "owner/manager" not in role.lower() else "Owner"
    lookup_key = ranking_lookup_key(organization)

    if "owner/manager" not in role.lower():
        fallback_role = "Manager" if role_key == "Owner" else "Owner"
        if lookup_key in rankings[role_key]:
            return [rankings[role_key][lookup_key]]
        if lookup_key in rankings[fallback_role]:
            return [rankings[fallback_role][lookup_key]]
        preferred_fuzzy_match = fuzzy_ranking_match(lookup_key, rankings[role_key])
        if preferred_fuzzy_match:
            return [preferred_fuzzy_match]
        fallback_fuzzy_match = fuzzy_ranking_match(lookup_key, rankings[fallback_role])
        return [fallback_fuzzy_match] if fallback_fuzzy_match else []

    source_roles = ["Owner", "Manager"]
    exact_matches = [rankings[source_role][lookup_key] for source_role in source_roles if lookup_key in rankings[source_role]]
    if exact_matches:
        return exact_matches

    fuzzy_matches: list[dict[str, str]] = []
    fuzzy_seen: set[tuple[str, str]] = set()
    for source_role in source_roles:
        match = fuzzy_ranking_match(lookup_key, rankings[source_role])
        if not match:
            continue
        match_key = (match["Ranking Source"], match["Organization"])
        if match_key in fuzzy_seen:
            continue
        fuzzy_seen.add(match_key)
        fuzzy_matches.append(match)
    return fuzzy_matches


@st.cache_data(show_spinner=False)
def load_top_50_rankings(alias_signature: tuple[tuple[str, str], ...] | None = None) -> dict[str, dict[str, dict[str, str]]]:
    _ = alias_signature
    rankings: dict[str, dict[str, dict[str, str]]] = {"Owner": {}, "Manager": {}}
    for role, path in RANKING_SOURCES.items():
        if not path.exists():
            continue
        try:
            source_df = pd.read_excel(path)
        except Exception:
            try:
                source_df = pd.read_csv(path)
            except Exception:
                continue

        current_col = "Current Ranking" if "Current Ranking" in source_df.columns else "Current Rank"
        previous_col = "Previous Ranking" if "Previous Ranking" in source_df.columns else "Previous Rank"
        ceo_col = "Company's Chief Executive Officer (CEO)"
        units_2026_col = next((col for col in source_df.columns if re.search(r"Units\s+(?:managed|owned)\s+as\s+of\s+January\s+1,\s+2026", col, re.IGNORECASE)), "")
        units_2025_col = next((col for col in source_df.columns if re.search(r"Units\s+(?:managed|owned)\s+as\s+of\s+January\s+1,\s+2025", col, re.IGNORECASE)), "")
        for _, row in source_df.iterrows():
            company_name = clean_text(row.get("Company Name", ""))
            if not company_name:
                continue
            lookup_key = ranking_lookup_key(company_name)
            rankings[role][lookup_key] = {
                "Organization": company_name,
                "Ranking Source": f"Top 50 {role}s 2026",
                "Current Ranking": ranking_value(row.get(current_col, "")),
                "Previous Ranking": ranking_value(row.get(previous_col, "")),
                "Units Owned/Managed as of January 1, 2026": ranking_value(row.get(units_2026_col, "")) if units_2026_col else "",
                "Units Owned/Managed as of January 1, 2025": ranking_value(row.get(units_2025_col, "")) if units_2025_col else "",
                "CEO": clean_text(row.get(ceo_col, "")),
                "HQ City": clean_text(row.get("Headquarters - City", "")),
                "HQ State": hq_state_value(row.get("Headquarters - State", "")),
            }
    return rankings


def organizations_from_owner_manager(value: str) -> list[tuple[str, str]]:
    organizations: list[tuple[str, str]] = []
    for part in re.split(r";|\n", clean_text(value)):
        if ":" not in part:
            continue
        role, organization = [clean_text(segment) for segment in part.split(":", 1)]
        if not organization or re.search(r"not public|unknown|not available", organization, re.IGNORECASE):
            continue
        role = role.replace("Organization", "Owner/Manager")
        organizations.append((role, organization))
    return organizations


def organization_snapshot_table(df: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "Role",
        "Organization",
        "Ranking Source",
        "Current Ranking",
        "Previous Ranking",
        "Units Owned/Managed as of January 1, 2026",
        "Units Owned/Managed as of January 1, 2025",
        "CEO",
        "HQ City",
        "HQ State",
    ]
    if df.empty or "Owner/Manager" not in df.columns:
        return pd.DataFrame(columns=columns)

    rankings = load_top_50_rankings(ranking_alias_signature())
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for owner_manager in df["Owner/Manager"].dropna().astype(str):
        for role, organization in organizations_from_owner_manager(owner_manager):
            matches = ranking_matches_for_organization(rankings, role, organization)
            if not matches:
                matches = [
                    {
                        "Organization": organization,
                        "Ranking Source": "Not in Top 50 source files",
                        "Current Ranking": "",
                        "Previous Ranking": "",
                        "Units Owned/Managed as of January 1, 2026": "",
                        "Units Owned/Managed as of January 1, 2025": "",
                        "CEO": "",
                        "HQ City": "",
                        "HQ State": "",
                    }
                ]
            for match in matches:
                key = (role, organization, match["Ranking Source"])
                if key in seen:
                    continue
                seen.add(key)
                rows.append({"Role": role, **match})

    return pd.DataFrame(rows, columns=columns).sort_values(["Role", "Organization"]).reset_index(drop=True) if rows else pd.DataFrame(columns=columns)


def portfolio_snapshot_tables(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if df.empty:
        empty_state = pd.DataFrame(columns=["State", "Property Count", "Percent of Portfolio"])
        empty_city = pd.DataFrame(columns=["State", "City", "Property Count", "Percent of State", "Percent of Portfolio"])
        empty_org = pd.DataFrame(
            columns=[
                "Role",
                "Organization",
                "Ranking Source",
                "Current Ranking",
                "Previous Ranking",
                "Units Owned/Managed as of January 1, 2026",
                "Units Owned/Managed as of January 1, 2025",
                "CEO",
                "HQ City",
                "HQ State",
            ]
        )
        empty_export = pd.DataFrame(
            columns=[
                "Section",
                "Level",
                "State",
                "City",
                "Property Count",
                "Percent of State",
                "Percent of Portfolio",
                "Role",
                "Organization",
                "Ranking Source",
                "Current Ranking",
                "Previous Ranking",
                "Units Owned/Managed as of January 1, 2026",
                "Units Owned/Managed as of January 1, 2025",
                "CEO",
                "HQ City",
                "HQ State",
            ]
        )
        return empty_state, empty_city, empty_org, empty_export

    total_properties = len(df)
    normalized = df.copy()
    normalized["State"] = normalized["State"].replace("", pd.NA).fillna("(Missing state)")
    normalized["City"] = normalized["City"].replace("", pd.NA).fillna("(Missing city)")
    normalized["City"] = normalized["City"].map(
        lambda city: city.title() if city != "(Missing city)" and city.isupper() else city
    )

    state_counts = (
        normalized.groupby("State", dropna=False)
        .size()
        .reset_index(name="Property Count")
        .sort_values(["Property Count", "State"], ascending=[False, True])
        .reset_index(drop=True)
    )
    state_counts["Percent of Portfolio"] = (state_counts["Property Count"] / total_properties).mul(100).round(2)

    city_counts = (
        normalized.groupby(["State", "City"], dropna=False)
        .size()
        .reset_index(name="Property Count")
        .merge(state_counts[["State", "Property Count"]], on="State", suffixes=("", " in State"))
    )
    city_counts["Percent of State"] = (city_counts["Property Count"] / city_counts["Property Count in State"]).mul(100).round(2)
    city_counts["Percent of Portfolio"] = (city_counts["Property Count"] / total_properties).mul(100).round(2)
    city_counts = (
        city_counts.drop(columns=["Property Count in State"])
        .sort_values(["State", "Property Count", "City"], ascending=[True, False, True])
        .reset_index(drop=True)
    )

    organization_df = organization_snapshot_table(df)

    snapshot_columns = [
        "Section",
        "Level",
        "State",
        "City",
        "Property Count",
        "Percent of State",
        "Percent of Portfolio",
        "Role",
        "Organization",
        "Ranking Source",
        "Current Ranking",
        "Previous Ranking",
        "Units Owned/Managed as of January 1, 2026",
        "Units Owned/Managed as of January 1, 2025",
        "CEO",
        "HQ City",
        "HQ State",
    ]
    total_row = pd.DataFrame(
        [
            {
                "Section": "Portfolio Summary",
                "Level": "Portfolio Total",
                "State": "",
                "City": "",
                "Property Count": total_properties,
                "Percent of State": "",
                "Percent of Portfolio": 100.0,
            }
        ]
    )
    state_export = state_counts.assign(Section="State Distribution", Level="State", City="", **{"Percent of State": ""})[
        ["Section", "Level", "State", "City", "Property Count", "Percent of State", "Percent of Portfolio"]
    ]
    city_export = city_counts.assign(Section="City Distribution", Level="City")[
        ["Section", "Level", "State", "City", "Property Count", "Percent of State", "Percent of Portfolio"]
    ]
    organization_export = organization_df.assign(Section="Organization Rankings", Level="Organization", State="", City="", **{"Property Count": "", "Percent of State": "", "Percent of Portfolio": ""})
    export_df = pd.concat([total_row, state_export, city_export, organization_export], ignore_index=True)
    export_df = export_df.reindex(columns=snapshot_columns)
    return state_counts, city_counts, organization_df, export_df


def make_excel_bytes(df: pd.DataFrame, snapshot_df: pd.DataFrame | None = None) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Properties")
        if snapshot_df is not None:
            snapshot_df.to_excel(writer, index=False, sheet_name="Portfolio Snapshot")
    return output.getvalue()


st.set_page_config(page_title="Portfolio Discovery", layout="wide")
st.markdown(
    """
    <style>
    .block-container {
        max-width: 1360px;
        padding-top: 1.2rem;
    }
    .portfolio-discovery-title {
        color: #18212f;
        font-size: 2rem;
        font-weight: 700;
        line-height: 1.2;
        margin: 0 0 1.15rem;
        text-align: center;
    }
    .portfolio-snapshot-kicker {
        color: #5f6b7a;
        font-size: 0.78rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        margin-bottom: 0.15rem;
        text-transform: uppercase;
    }
    .portfolio-snapshot-title {
        color: #18212f;
        font-size: 1.45rem;
        font-weight: 700;
        line-height: 1.2;
        margin: 0 0 0.2rem;
    }
    .portfolio-snapshot-note {
        color: #5f6b7a;
        font-size: 0.86rem;
        margin-bottom: 0.7rem;
    }
    div[data-testid="stMetric"] {
        background: #f8fafc;
        border: 1px solid #dce3ea;
        border-radius: 8px;
        padding: 0.72rem 0.85rem;
    }
    div.stDownloadButton > button,
    div.stButton > button {
        border-radius: 6px;
        font-size: 0.78rem;
        min-height: 2rem;
        padding: 0.3rem 0.62rem;
    }
    div.stDownloadButton > button p,
    div.stButton > button p {
        font-size: 0.78rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)
st.markdown('<h1 class="portfolio-discovery-title">Portfolio Discovery</h1>', unsafe_allow_html=True)

with st.form("extractor", clear_on_submit=False):
    url = st.text_input("Portfolio website URL", placeholder="https://www.example.com/apartments/")
    submitted = st.form_submit_button("Generate", type="primary")

if submitted:
    with st.spinner("Extracting property portfolio..."):
        results_df, result_warnings = extract_properties(url)
    st.session_state["results_df"] = results_df
    st.session_state["warnings"] = result_warnings

results_df = st.session_state.get("results_df")
warnings = st.session_state.get("warnings", [])

if warnings:
    for warning in warnings:
        st.warning(warning)

if isinstance(results_df, pd.DataFrame):
    if results_df.empty:
        st.info("No downloadable results yet.")
    else:
        state_snapshot_df, city_snapshot_df, organization_snapshot_df, snapshot_export_df = portfolio_snapshot_tables(results_df)
        organization_name = results_df.attrs.get("organization_name", "portfolio")
        file_base = export_basename(organization_name)
        csv_bytes = results_df.to_csv(index=False).encode("utf-8-sig")
        snapshot_csv_bytes = snapshot_export_df.to_csv(index=False).encode("utf-8-sig")
        excel_bytes = make_excel_bytes(results_df, snapshot_export_df)

        snapshot_title, snapshot_downloads = st.columns([1.35, 1])
        with snapshot_title:
            st.markdown(
                """
                <div class="portfolio-snapshot-kicker">Portfolio Discovery</div>
                <div class="portfolio-snapshot-title">Portfolio Snapshot</div>
                <div class="portfolio-snapshot-note">Portfolio concentration, geography, and Top 50 owner/manager ranking context.</div>
                """,
                unsafe_allow_html=True,
            )
        with snapshot_downloads:
            download_left, download_middle, download_right = st.columns(3)
            with download_left:
                st.download_button(
                    "Properties CSV",
                    data=csv_bytes,
                    file_name=f"{file_base}.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            with download_middle:
                st.download_button(
                    "Snapshot CSV",
                    data=snapshot_csv_bytes,
                    file_name=f"{file_base}_portfolio_snapshot.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            with download_right:
                st.download_button(
                    "Excel",
                    data=excel_bytes,
                    file_name=f"{file_base}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )

        metric_left, metric_middle, metric_right = st.columns(3)
        metric_left.metric("Total properties", len(results_df))
        metric_middle.metric("States", len(state_snapshot_df))
        metric_right.metric("Cities", len(city_snapshot_df))

        snapshot_left, snapshot_right = st.columns(2)
        with snapshot_left:
            st.markdown("**State Distribution**")
            st.dataframe(state_snapshot_df, use_container_width=True, hide_index=True)
        with snapshot_right:
            st.markdown("**City Distribution**")
            st.dataframe(city_snapshot_df, use_container_width=True, hide_index=True)

        st.markdown("**Owner / Manager Ranking Context**")
        st.dataframe(organization_snapshot_df, use_container_width=True, hide_index=True)

        st.subheader("Preview")
        st.dataframe(results_df, use_container_width=True, hide_index=True)
