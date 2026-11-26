import io
import os

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

load_dotenv()
from automation import log, run_automation, validate  # noqa: E402  (after load_dotenv)

app = Flask(__name__)

COLUMNS = [("id", "Employee ID"), ("first_name", "First name"), ("last_name", "Last name"),
           ("job_title", "Job title"), ("status", "Employment status"),
           ("sub_unit", "Sub unit"), ("supervisor", "Supervisor")]


@app.get("/")
def index():
    defaults = {"username": os.getenv("DEFAULT_USERNAME", ""), "password": os.getenv("DEFAULT_PASSWORD", "")}
    return render_template("index.html", defaults=defaults)


@app.post("/api/run")
def api_run():
    data = request.get_json(silent=True) or {}
    errors = validate(data)
    if errors:
        return jsonify({"success": False, "message": " ".join(errors), "steps": [], "employees": []}), 400
    log.info("Run requested for %s %s (ID %s)", data["first_name"], data["last_name"], data["emp_id"])
    result = run_automation(data["username"].strip(), data["password"], data["first_name"].strip(),
                            data["last_name"].strip(), data["emp_id"].strip())
    return jsonify(result)


@app.post("/api/export/xlsx")
def export_xlsx():
    rows = (request.get_json(silent=True) or {}).get("rows", [])
    wb = Workbook()
    ws = wb.active
    ws.title = "Employees"
    ws.append([label for _, label in COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="17212B")
        cell.alignment = Alignment(vertical="center")
    for r in rows:
        ws.append([r.get(key, "") for key, _ in COLUMNS])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = max(len(str(c.value or "")) for c in col) + 3
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="employees.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


if __name__ == "__main__":
    app.run(debug=False, threaded=True)  # debug off: reloader would restart mid-automation
