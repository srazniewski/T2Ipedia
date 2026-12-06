# VLMpedia

A world atlas and navigable infographic knowledge base, published at
**https://srazniewski.github.io/VLMpedia/**.

This website contains the complete published Paris-seeded FLUX 3 Image Klein crawl, including unexpanded frontier entities. Current counts and location methods are recorded in `data/catalog.json`. The original $5 crawl was continued with an additional $20 API budget. Local OCR and cached Wikipedia/Wikidata geocoding prepare the clickable atlas.

## Explore

- **Atlas:** clustered markers for all entities. Direct locations,
  associated places, and discovery-context fallbacks are distinguished.
- **Entity pages:** original generated infographics compressed as WebP, with
  red clickable OCR frames over names mentioned in each image.
- **Navigation:** linked names, incoming links, discovery breadcrumbs, search,
  stored assertion sentences, transcripts, downloads, and links back to the map.
- Names outside the full collection are displayed separately, without broken
  links or ungenerated pages.

These are **model assertions, including false ones**, not verified encyclopedia
entries. OCR and name resolution can be wrong. The raw names preserve model
spelling; no semantic alias merging is silently applied.

## Run locally

Use any static HTTP server, for example:

```sh
python -m http.server 8765
```

Open http://localhost:8765/. Hash-based routes work on GitHub project Pages;
no server-side routing, build step, API key, or backend is needed. Leaflet and
markercluster are vendored. Map tiles come from OpenStreetMap; fonts from Google
Fonts, with local system-font fallbacks.

## Rebuild the collection

The prepared data and images are committed. Rebuilding requires the original
`infographic_queue_crawl` folder (not included here) containing `state.json` and
the source PNGs. Credentials and original API response files are not included.

```sh
pip install -r requirements-prepare.txt
python scripts/geocode.py /path/to/infographic_queue_crawl/state.json
python scripts/ocr.py /path/to/infographic_queue_crawl
python scripts/prepare.py /path/to/infographic_queue_crawl
python scripts/check.py
```

Geocoding caches Wikipedia title/redirect matches and Wikidata items. Places use
coordinate location; other entities try birthplace, headquarters, location,
administrative area, country, foundation place, country of origin, or capital.
Unresolved labels inherit the nearest located discovery ancestor. **This is a
context marker, not a resolved entity coordinate.** Methods and sources are
included for every marker. No invented latitude/longitude is presented as an
exact match.

Local RapidOCR detects text and bounding regions. Matching uses the already
extracted names, normalized for accents, case, and punctuation, with cautious
OCR spelling tolerance. Each overlay records its OCR matching method. Missed
names remain accessible through the entity link list. Frames are approximate.

## Deployment

GitHub Pages publishes the repository's `main` branch from `/` (repository root).
The `.nojekyll` file keeps this buildless static site unchanged. Pushes to `main`
automatically update the website; no custom build workflow is needed.

## Attribution

Leaflet (BSD-2-Clause) and Leaflet.markercluster (MIT) licenses are in `vendor/`.
Map data © OpenStreetMap contributors (ODbL), with tile attribution in the UI.
Geolocation data use Wikidata (CC0) and Wikipedia title/coordinate metadata;
source links are retained. The generated images and model assertions are
research output; no factual correctness or blanket image rights are implied.
