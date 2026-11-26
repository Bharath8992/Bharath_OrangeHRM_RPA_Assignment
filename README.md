# OrangeHRM automation console (Flask + Selenium)

Dashboard-driven RPA. The bot runs only when the user clicks the button on the dashboard.

## Setup
```
python -m venv venv
venv\Scripts\activate            (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env           (Mac/Linux: cp .env.example .env)
python app.py
```
Open http://127.0.0.1:5000 (Google Chrome must be installed). Use a unique Employee ID each run.

## Flow
1. Entry page: enter login details and employee details.
2. Bot: open site, login, PIM, add employee, verify, extract list (all pages), logout.
3. Dashboard: success/failure popup, execution log, extracted employee table.
4. Search, sort (newly added / A to Z / Z to A), download CSV or Excel.

## Files
| Path | Purpose |
|---|---|
| app.py | Flask backend and API routes |
| automation.py | Selenium bot, explicit waits, exception handling, logging |
| templates/index.html | Dashboard UI |
| static/style.css, static/app.js | Styling and front-end logic |
| output/employees.csv | Extracted data (created on each run) |
| logs/automation.log | Step-by-step logs |
| screenshots/ | Before and after screenshots |
