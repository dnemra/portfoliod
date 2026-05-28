# Portfolio Discovery

A Streamlit app for extracting property portfolio data from a company website and exporting the results as CSV or Excel.

## Workflow

1. Paste a portfolio website URL.
2. Click **Generate Snapshot**.
3. Review the Portfolio Snapshot.
4. Download the properties CSV, snapshot CSV, or Excel workbook.

## Extracted Columns

- Property Name
- Address
- City
- Zip
- State
- Source URL
- Total Units
- Owner/Manager
- Lease-Up/Future Community
- Property Type
- Construction Type
- PMS Type
- Student Housing
- Senior Living
- Retail/Commercial Units
- Affordable Units
- Average Property Rent
- Confidence

If enrichment fails for optional fields, the app still exports the core property columns when it can find names, locations, or property URLs.

## Extraction Strategy

The app checks, in order:

1. JSON-LD / schema.org data on the submitted page and property pages
2. HTML microdata and RDFa structured data
3. Embedded website app data, including Next.js payloads, Nuxt/Apollo/Redux-style state objects, inline property arrays, and LeaseLabs property APIs
4. Google My Maps KML feeds plus Mapbox/Leaflet/ArcGIS/OpenStreetMap-style inline map payloads
5. External community links and repeatable listing cards whose labels include property name, city, and state
6. Table layouts, linked CSV/XLSX/JSON data files, and discoverable REST-style JSON property APIs
7. Sitemap URLs, robots.txt sitemap hints, site indexes, and state/city/property path patterns, such as `/alabama/birmingham/maa-eagle-ridge/` or `/apartments/nashville-tn/camden-west-nashville/`
8. Visible HTML address blocks, including full-state formats such as `4240 East Camelback Rd, Phoenix, Arizona 85018`
9. Property-page enrichment for addresses and optional attributes

The extractor also includes learned handlers for common multifamily portfolio platforms and site patterns, including Repli360, LiveBH, MAAC, Greystar, G5, LeaseLabs, RPM Living cards, Cortland apartment sitemaps, Camden Next.js metro data, Bozzuto, WinnCompanies, ZRS, Bell Partners, and The Michaels Organization.

Generic page parsers are registered in a parser registry so new parser functions can be added without rewriting the main extraction flow. Host-specific handlers remain separate from generic parsers.

For SPI Advisory Google My Maps portfolios, the app keeps the current-properties layer and excludes sold/advisory-client layers from the export.

Known moved portfolio URLs are normalized before extraction, including Asset Living's old `/case-studies` page to the current `/resources/case-studies` listing.

It also deduplicates results and flags missing addresses with warnings in the UI.

The Portfolio Snapshot summarizes total properties, state and city distribution, and Top 50 owner/manager ranking context when the local 2026 ranking files include the organization.

## Setup

```bash
pip install -r requirements.txt
streamlit run app.py
```
