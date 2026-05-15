Setup
-----

1) (optional) Create and activate virtualenv (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

2) Install dependencies:

```powershell
pip install -r requirements.txt
playwright install
```

3) Run quick diagnostic to verify search/discovery:

```powershell
python rural_semiurban_crawler.py --diagnose
```

4) To run full scraper:

```powershell
python rural_semiurban_crawler.py
```

Notes
-----
- `playwright-stealth` may require additional browser flags or manual install.
- If `playwright` binary isn't found, run `npx playwright install` first.
- The script writes incremental results to `rural_semiurban_companies.csv` and `.xlsx`.
