(() => {
  const $ = (id) => document.getElementById(id);
  const PAGE_SIZE = 10;
  const state = { rows: [], newId: null, query: "", sort: "new", page: 1 };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fullName = (r) => `${r.first_name} ${r.last_name}`.trim().toLowerCase();

  /* view pipeline: filter -> sort -> paginate */
  function filtered() {
    const q = state.query.trim().toLowerCase();
    let list = state.rows;
    if (q) list = list.filter((r) => Object.values(r).some((v) => String(v).toLowerCase().includes(q)));
    const out = [...list];
    if (state.sort === "az") out.sort((a, b) => fullName(a).localeCompare(fullName(b)));
    if (state.sort === "za") out.sort((a, b) => fullName(b).localeCompare(fullName(a)));
    if (state.sort === "new") {
      out.sort((a, b) => (b.seq || 0) - (a.seq || 0));
      if (state.newId) out.sort((a, b) => (b.id === state.newId) - (a.id === state.newId)); // stable: just-added first
    }
    return out;
  }

  function highlight(text) {
    const q = state.query.trim();
    if (!q) return esc(text);
    const lower = String(text ?? "").toLowerCase(), needle = q.toLowerCase();
    let i = 0, html = "", idx;
    const src = String(text ?? "");
    while ((idx = lower.indexOf(needle, i)) !== -1) {
      html += esc(src.slice(i, idx)) + "<mark>" + esc(src.slice(idx, idx + needle.length)) + "</mark>";
      i = idx + needle.length;
    }
    return html + esc(src.slice(i));
  }

  const cell = (v) => (v ? highlight(v) : '<span class="dash">-</span>');

  function render() {
    const view = filtered();
    const pages = Math.max(1, Math.ceil(view.length / PAGE_SIZE));
    state.page = Math.min(state.page, pages);
    const start = (state.page - 1) * PAGE_SIZE;
    const slice = view.slice(start, start + PAGE_SIZE);

    $("listCount").textContent = `(${state.rows.length})`;
    $("tbody").innerHTML = slice.map((r) => `
      <tr class="${r.id === state.newId ? "is-new" : ""}">
        <td>${highlight(r.id)}${r.id === state.newId ? '<span class="tag">New</span>' : ""}</td>
        <td>${highlight(r.first_name)}</td><td>${highlight(r.last_name)}</td>
        <td>${cell(r.job_title)}</td><td>${cell(r.status)}</td>
        <td>${cell(r.sub_unit)}</td><td>${cell(r.supervisor)}</td>
      </tr>`).join("");

    const empty = $("empty");
    empty.hidden = slice.length > 0;
    if (!slice.length && state.rows.length) {
      empty.innerHTML = `<strong>No matches for "${esc(state.query)}"</strong><span>Try a different name, ID or job title.</span>`;
    }
    const has = state.rows.length > 0;
    ["search", "sort", "dlBtn"].forEach((id) => ($(id).disabled = !has));
    $("showing").textContent = view.length ? `Showing ${start + 1}-${start + slice.length} of ${view.length}` : "";
    $("pageInfo").textContent = view.length ? `Page ${state.page} of ${pages}` : "";
    $("prev").disabled = state.page <= 1;
    $("next").disabled = state.page >= pages;
  }

  /* toolbar */
  let timer;
  $("search").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.query = e.target.value; state.page = 1; render(); }, 150);
  });
  $("sort").addEventListener("change", (e) => { state.sort = e.target.value; state.page = 1; render(); });
  $("prev").addEventListener("click", () => { state.page--; render(); });
  $("next").addEventListener("click", () => { state.page++; render(); });

  /* download */
  const COLS = [["id", "Employee ID"], ["first_name", "First name"], ["last_name", "Last name"],
    ["job_title", "Job title"], ["status", "Employment status"], ["sub_unit", "Sub unit"], ["supervisor", "Supervisor"]];
  const csvCell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  function saveBlob(blob, name) {
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name });
    document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(a.href);
  }
  async function download(fmt) {
    const rows = filtered(); // exactly what the user sees: search + sort applied
    if (fmt === "csv") {
      const lines = [COLS.map(([, l]) => csvCell(l)).join(",")]
        .concat(rows.map((r) => COLS.map(([k]) => csvCell(r[k])).join(",")));
      saveBlob(new Blob(["\ufeff" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" }), "employees.csv");
    } else {
      try {
        const res = await fetch("/api/export/xlsx", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rows }) });
        if (!res.ok) throw new Error();
        saveBlob(await res.blob(), "employees.xlsx");
      } catch { showModal(false, "Download failed", "Could not create the Excel file. Try CSV instead."); }
    }
  }
  $("dlBtn").addEventListener("click", (e) => {
    e.stopPropagation();
    const open = $("dlMenu").hidden;
    $("dlMenu").hidden = !open;
    $("dlBtn").setAttribute("aria-expanded", String(open));
  });
  $("dlMenu").addEventListener("click", (e) => { const f = e.target.dataset.fmt; if (f) { $("dlMenu").hidden = true; download(f); } });
  document.addEventListener("click", () => { $("dlMenu").hidden = true; });

  /* popup */
  const TICK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 13l4 4L19 7"/></svg>';
  const CROSS = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  function showModal(ok, title, text, details = []) {
    $("modalIcon").className = `icon ${ok ? "ok" : "fail"}`;
    $("modalIcon").innerHTML = ok ? TICK : CROSS;
    $("modalTitle").textContent = title;
    $("modalText").textContent = text;
    $("modalDetails").innerHTML = details.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("");
    $("modal").hidden = false;
    $("modalClose").focus();
  }
  const closeModal = () => { $("modal").hidden = true; };
  $("modalClose").addEventListener("click", closeModal);
  $("modal").addEventListener("click", (e) => { if (e.target === $("modal")) closeModal(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

  /* execution log */
  function renderSteps(steps) {
    $("stepsCard").hidden = !steps.length;
    $("stepsCount").textContent = `${steps.length} steps`;
    $("steps").innerHTML = steps.map((s) =>
      `<li class="${s.level === "fail" ? "fail" : ""}"><time>${esc(s.time)}</time><i class="dot"></i><span>${esc(s.text)}</span></li>`).join("");
  }
  $("stepsToggle").addEventListener("click", () => {
    const c = $("stepsCard").classList.toggle("collapsed");
    $("stepsToggle").setAttribute("aria-expanded", String(!c));
  });

  /* move the one form from the first-visit page into the dashboard's left panel */
  function dockForm() {
    const f = $("runForm");
    if (f.dataset.docked) return;
    $("panelSlot").appendChild(f);
    f.classList.replace("entry-card", "panel-form");
    f.dataset.docked = "1";
  }

  /* form */
  const fields = ["username", "password", "first_name", "last_name", "emp_id"];
  const labels = { username: "Username", password: "Password", first_name: "First name", last_name: "Last name", emp_id: "Employee ID" };
  function validate(d) {
    fields.forEach((f) => $(f).classList.remove("invalid"));
    const bad = [];
    fields.forEach((f) => { if (!d[f].trim()) bad.push(f); });
    ["first_name", "last_name"].forEach((f) => { if (d[f].trim() && !/^[A-Za-z][A-Za-z .'-]*$/.test(d[f].trim())) bad.push(f); });
    if (d.emp_id.trim() && !/^[A-Za-z0-9]{1,10}$/.test(d.emp_id.trim())) bad.push("emp_id");
    bad.forEach((f) => $(f).classList.add("invalid"));
    return [...new Set(bad)];
  }

  $("runForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = Object.fromEntries(fields.map((f) => [f, $(f).value]));
    const bad = validate(data);
    const err = $("formError");
    if (bad.length) {
      err.hidden = false;
      err.textContent = `Check: ${bad.map((f) => labels[f]).join(", ")}. Names take letters only; the ID takes up to 10 letters or digits.`;
      $(bad[0]).focus();
      return;
    }
    err.hidden = true;
    $("runBtn").disabled = true;
    $("overlay").hidden = false;
    $("statStatus").className = "badge idle";
    $("statStatus").textContent = "Running";

    let result;
    try {
      const res = await fetch("/api/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
      result = await res.json();
    } catch {
      result = { success: false, message: "Could not reach the server. Is the Flask app still running?", steps: [], employees: [], duration: 0 };
    }
    $("overlay").hidden = true;
    $("runBtn").disabled = false;

    const name = `${data.first_name.trim()} ${data.last_name.trim()}`;
    renderSteps(result.steps || []);
    $("statStatus").className = `badge ${result.success ? "ok" : "fail"}`;
    $("statStatus").textContent = result.success ? "Success" : "Failed";
    $("statTime").textContent = result.duration ? `${result.duration} s` : "-";

    if (result.success) {
      state.rows = result.employees || [];
      state.newId = data.emp_id.trim();
      state.sort = "new"; state.query = ""; state.page = 1;
      $("sort").value = "new"; $("search").value = "";
      $("statAdded").textContent = `${name} (${state.newId})`;
      render();
      dockForm();
      $("entryView").hidden = true;   // success: switch to the dashboard
      $("dashView").hidden = false;
      if (window.scrollTo) { try { window.scrollTo(0, 0); } catch (e) {} }
      showModal(true, "Employee added successfully", `${name} was created in OrangeHRM and the list has been refreshed.`, [
        ["Name", name], ["Employee ID", state.newId], ["Total employees", String(state.rows.length)], ["Run time", `${result.duration} s`],
      ]);
      ["first_name", "last_name", "emp_id"].forEach((f) => { $(f).value = ""; });
    } else {
      showModal(false, "Automation failed", result.message || "Something went wrong.");
    }
  });

  $("resetBtn").addEventListener("click", () => {
    ["first_name", "last_name", "emp_id"].forEach((f) => { $(f).value = ""; $(f).classList.remove("invalid"); });
    $("formError").hidden = true;
    $("first_name").focus();
  });

  render();
  window.__appReady = true;
})();
