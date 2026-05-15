# PowerShell setup script for rural_semiurban_crawler
# Usage: Right-click -> Run with PowerShell or run in terminal after navigating to the folder.

# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# Upgrade pip and install requirements
python -m pip install --upgrade pip
pip install -r requirements.txt

# Install Playwright browsers
npx playwright install --with-deps || playwright install

Write-Host "Setup complete. Activate the venv with '. .venv\Scripts\Activate.ps1' and run: python rural_semiurban_crawler.py --diagnose" -ForegroundColor Green
