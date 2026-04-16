# Endpoint Extractor GUI

A dashboard-style Python desktop application for crawling websites and extracting endpoints from HTML and JavaScript.

## Features

- Recursive crawling with configurable depth and request rate
- Extraction of links, forms, script sources, data attributes, REST routes, GraphQL, and WebSocket URLs
- Live dashboard with results table, progress bar, and crawl log
- Filters for endpoint type, HTTP method, and status code
- Export to CSV, JSON, and TXT
- Optional screenshot capture for visited HTML pages
- Dark and light theme toggle

## Project Layout

- main.py — application entry point
- gui/ — UI layout, widgets, and themes
- core/ — crawler, parser, requester, and URL deduplication logic
- utils/ — exporting and logging helpers

## Requirements

- Python 3.11 recommended, though the app can also run on newer Python releases
- On Windows, Tk is usually included with the default Python installer
- For screenshot capture, Google Chrome or Chromium should be installed locally
- The HTML parser uses BeautifulSoup and falls back automatically if the lxml accelerator is unavailable

## How to Run

1. Create and activate a virtual environment if desired.
2. Install dependencies:
   - pip install -r requirements.txt
3. Launch the application:
   - python main.py

## Notes

- The crawler stays within the target domain unless the Allow External option is enabled.
- The robots.txt setting can be respected or bypassed from the UI.
- Some sites may block automated requests or require authentication headers.
