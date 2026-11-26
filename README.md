# Car Sales CRM + AI Marketing Studio

A local CRM for car dealerships, built with Streamlit. It tells the sales team **who to call, which car to offer
and which channel to use**, and it has an **AI Marketing Studio** that turns a request like
*"make a car advertisement for the Togg T10X"* into a ready-to-post video ad and social post.

## Modules

| Page | What it does |
|---|---|
| Call List | Customers whose next purchase is due, with the recommended car and contact channel |
| Analysis | Each customer's replacement cycle, calculated from their purchase history |
| Customers | Purchase and contact history, log calls/visits, add sales |
| Cars (Content) | Car catalogue and stock |
| Communication | Which contact method works best |
| Lead / Media | Which lead source brings the most revenue |
| **Marketing (AI)** | Animated video ad (MP4, with music and sound effects), social post (PNG), caption and hashtags |
| Data | Import the company's Excel file, export everything |

## Run it

macOS / Linux:

```bash
./run_app.command
```

Windows: double-click `run_app.bat`.

Both scripts create a virtual environment and install `requirements.txt` the first time. The app opens at
http://127.0.0.1:8501 and listens only on this computer. Video rendering needs `ffmpeg`; if it is not
installed, the bundled binary from `imageio-ffmpeg` is used.

On first start the app creates `car_sales_data.xlsx` with **made-up demo data** (`make_sample_data.py`).
Replace it with your own data from the Data page.

## AI copywriting (optional)

Without an API key the Marketing Studio uses built-in ad templates (English and Turkish). For ads written by
Claude, provide an Anthropic API key in one of these ways - **never commit it**:

- type it in *Marketing (AI) → Settings* (kept only for the browser session), or
- `export ANTHROPIC_API_KEY=...` before starting the app, or
- put `ANTHROPIC_API_KEY = "..."` in `.streamlit/secrets.toml` (ignored by git).

Only the request text and the car list are sent to the Claude API. Customer data, photos and the finished
videos stay on your computer.

## Privacy

`car_sales_data.xlsx`, backups, uploaded car photos (`static/cars/`) and generated ads (`marketing_output/`)
are listed in `.gitignore`, so real customer data is never pushed to the repository.
