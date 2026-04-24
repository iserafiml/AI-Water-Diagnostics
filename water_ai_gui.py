"""
Water Quality AI Analyzer — standalone GUI.

Flow:
  ① Select application scenario
  ② Upload a water quality report (PDF or image)
  ③ Claude vision extracts parameters → editable table
  ④ RAG knowledge base supplies relevant reference chunks
  ⑤ Claude analyzes data → Markdown report
  ⑥ Export to PDF
"""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

import customtkinter as ctk

_BASE       = Path(__file__).parent
_CONFIG_DIR = _BASE / "config"
_API_CFG    = _CONFIG_DIR / "api_config.json"
_SOURCES    = _BASE / "data_sources"

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

_SCENARIOS = [
    "Irrigation Water",
    "Spray Tank Mixing",
    "Post-Harvest Wash",
    "CIP / Industrial",
    "Livestock",
]

_SCENARIO_EXTRA_FIELDS: dict[str, list[tuple[str, str, str]]] = {
    "Irrigation Water":  [],
    "Spray Tank Mixing": [
        ("Iron_ppm",      "Iron",          "ppm"),
        ("Hardness_ppm",  "Total Hardness","ppm CaCO3"),
        ("Free_Cl_ppm",   "Free Chlorine", "ppm"),
    ],
    "Post-Harvest Wash": [
        ("Free_Cl_ppm",   "Free Chlorine", "ppm"),
        ("ORP_mV",        "ORP",           "mV"),
        ("Turbidity_NTU", "Turbidity",     "NTU"),
        ("Iron_ppm",      "Iron",          "ppm"),
    ],
    "CIP / Industrial":  [
        ("Iron_ppm",      "Iron",          "ppm"),
        ("Manganese_ppm", "Manganese",     "ppm"),
        ("Silica_ppm",    "Silica",        "ppm"),
        ("Hardness_ppm",  "Total Hardness","ppm CaCO3"),
    ],
    "Livestock":         [
        ("Fluoride_ppm",  "Fluoride",      "ppm"),
        ("Nitrate_N_ppm", "Nitrate-N",     "mg/L"),
        ("Iron_ppm",      "Iron",          "ppm"),
        ("Manganese_ppm", "Manganese",     "ppm"),
    ],
}

# Water quality parameter display config: (key, label, unit)
_PARAM_FIELDS = [
    ("pH",              "pH",               ""),
    ("EC",              "EC",               "dS/m"),
    ("TDS",             "TDS",              "mg/L"),
    ("Temperature_F",   "Temperature",      "°F"),
    ("Alkalinity_ppm",  "Alkalinity",       "ppm"),
    ("Ca_ppm",          "Calcium",          "ppm"),
    ("Mg_ppm",          "Magnesium",        "ppm"),
    ("K_ppm",           "Potassium",        "ppm"),
    ("Na_ppm",          "Sodium",           "ppm"),
    ("HCO3_CO3_ppm",    "HCO3+CO3",         "ppm"),
    ("SO4_ppm",         "Sulfate",          "ppm"),
    ("Cl_ppm",          "Chloride",         "ppm"),
    ("NO3_ppm",         "Nitrate",          "ppm"),
    ("Boron_ppm",       "Boron",            "ppm"),
    ("Na_meqL",         "Na",               "meq/L"),
    ("Cl_meqL",         "Cl",               "meq/L"),
    ("HCO3_CO3_meqL",   "HCO3+CO3",         "meq/L"),
    ("SAR",             "SAR",              ""),
]

_META_FIELDS = [
    ("Sample_ID",      "Sample ID"),
    ("Grower",         "Grower"),
    ("Lab_Name",       "Lab Name"),
    ("Date_Sampled",   "Date Sampled"),
    ("Date_Analyzed",  "Date Analyzed"),
]


class WaterAIApp(ctk.CTk):

    def __init__(self):
        super().__init__()
        self.title("Water Quality AI Analyzer")
        self.geometry("820x960")
        self.resizable(False, False)

        self._LABEL_FONT  = ctk.CTkFont(weight="bold", size=13)
        self._SMALL_FONT  = ctk.CTkFont(size=12)
        self._MONO_FONT   = ctk.CTkFont(family="Courier", size=11)

        self._report_path: Path | None = None
        self._api_key: str = ""
        self._extracted: dict = {}
        self._param_vars: dict[str, ctk.StringVar] = {}
        self._meta_vars:  dict[str, ctk.StringVar] = {}
        self._extra_vars: dict[str, ctk.StringVar] = {}
        self._last_pdf: Path | None = None

        self._load_api_key()
        self._build_ui()
        self._refresh_kb_status()

    # -----------------------------------------------------------------------
    # UI construction
    # -----------------------------------------------------------------------

    def _build_ui(self):
        hdr = ctk.CTkFrame(self, corner_radius=0, fg_color="#0A5C8A")
        hdr.pack(fill="x")
        ctk.CTkLabel(hdr, text="Water Quality AI Analyzer",
                     font=ctk.CTkFont(size=20, weight="bold"),
                     text_color="white").pack(pady=12)

        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=10)

        # ① Application Scenario
        self._section(body, "① Application Scenario  水质应用场景")
        self._scenario_var = ctk.StringVar(value=_SCENARIOS[0])
        self._scenario_var.trace_add("write", self._on_scenario_changed)
        ctk.CTkOptionMenu(body, variable=self._scenario_var,
                          values=_SCENARIOS, width=320).pack(anchor="w", pady=(0, 6))

        # ② Upload report
        self._section(body, "② Upload Report  上传报告")
        row1 = ctk.CTkFrame(body, fg_color="transparent")
        row1.pack(fill="x", pady=(0, 4))
        self._file_label = ctk.CTkLabel(row1, text="No file selected",
                                        text_color="gray", wraplength=560,
                                        font=self._SMALL_FONT)
        self._file_label.pack(side="left")
        ctk.CTkButton(row1, text="Browse…", width=90,
                      command=self._browse_report).pack(side="right")

        ctk.CTkButton(row1, text="Extract Parameters",
                      command=self._on_extract, width=150).pack(
            side="right", padx=(0, 8))

        # ③ Extracted parameters (editable)
        self._section(body, "③ Extracted Parameters  提取参数（可编辑）")
        params_frame = ctk.CTkFrame(body, corner_radius=8,
                                    fg_color="#F0F4F8", border_width=1,
                                    border_color="#C8D8E8")
        params_frame.pack(fill="x", pady=(0, 6))

        # Meta fields (single row)
        meta_row = ctk.CTkFrame(params_frame, fg_color="transparent")
        meta_row.pack(fill="x", padx=12, pady=(8, 4))
        for i, (key, label) in enumerate(_META_FIELDS):
            var = ctk.StringVar()
            self._meta_vars[key] = var
            ctk.CTkLabel(meta_row, text=label + ":", font=self._SMALL_FONT,
                         anchor="e", width=90).grid(row=0, column=i*2,
                                                    sticky="e", padx=(8, 2))
            ctk.CTkEntry(meta_row, textvariable=var, width=110).grid(
                row=0, column=i*2+1, sticky="w", padx=(0, 4))

        sep = ctk.CTkFrame(params_frame, height=1, fg_color="#C8D8E8")
        sep.pack(fill="x", padx=12, pady=4)

        # Numeric parameter grid (3 columns)
        grid = ctk.CTkFrame(params_frame, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=(0, 4))
        for i, (key, label, unit) in enumerate(_PARAM_FIELDS):
            var = ctk.StringVar()
            self._param_vars[key] = var
            col = (i % 3) * 3
            row = i // 3
            lbl_text = f"{label}" + (f" ({unit})" if unit else "")
            ctk.CTkLabel(grid, text=lbl_text, font=self._SMALL_FONT,
                         anchor="e", width=115).grid(
                row=row, column=col, sticky="e", padx=(8, 2), pady=2)
            ctk.CTkEntry(grid, textvariable=var, width=90).grid(
                row=row, column=col+1, sticky="w", padx=(0, 12), pady=2)

        # Auto-calculate Alkalinity from HCO3+CO3
        self._param_vars["HCO3_CO3_ppm"].trace_add(
            "write", lambda *_: self._auto_calc_alkalinity())
        self._param_vars["HCO3_CO3_meqL"].trace_add(
            "write", lambda *_: self._auto_calc_alkalinity())

        # Scenario-specific extra fields (populated by _on_scenario_changed)
        self._extra_sep = ctk.CTkFrame(params_frame, height=1, fg_color="#C8D8E8")
        self._extra_frame = ctk.CTkFrame(params_frame, fg_color="transparent")

        # ④ Knowledge base
        self._section(body, "④ Knowledge Base  参考知识库")
        kb_frame = ctk.CTkFrame(body, corner_radius=8,
                                fg_color="#F0F4F8", border_width=1,
                                border_color="#C8D8E8")
        kb_frame.pack(fill="x", pady=(0, 6))
        kb_inner = ctk.CTkFrame(kb_frame, fg_color="transparent")
        kb_inner.pack(fill="x", padx=12, pady=8)

        self._kb_status = ctk.CTkLabel(
            kb_inner,
            text="Checking knowledge base…",
            font=self._SMALL_FONT, text_color="gray", anchor="w")
        self._kb_status.pack(side="left", expand=True, fill="x")

        ctk.CTkButton(kb_inner, text="Open Folder", width=100,
                      command=lambda: subprocess.run(
                          ["open", str(_SOURCES / self._scenario_var.get())])
                      ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(kb_inner, text="Re-index", width=90,
                      command=self._on_reindex).pack(side="left")

        # Analyze button + API key
        btn_row = ctk.CTkFrame(body, fg_color="transparent")
        btn_row.pack(fill="x", pady=6)
        self._analyze_btn = ctk.CTkButton(
            btn_row, text="Analyze  AI 分析",
            font=ctk.CTkFont(size=15, weight="bold"), height=46,
            command=self._on_analyze)
        self._analyze_btn.pack(side="left", expand=True, fill="x", padx=(0, 8))
        ctk.CTkButton(btn_row, text="API Key", width=90,
                      fg_color="gray", hover_color="#555",
                      command=self._set_api_key).pack(side="right")

        self._progress = ctk.CTkProgressBar(body)
        self._progress.set(0)
        self._progress.pack(fill="x", pady=(0, 2))
        self._status = ctk.CTkLabel(body, text="Ready.", text_color="gray",
                                    font=self._SMALL_FONT)
        self._status.pack(anchor="w", pady=(0, 4))

        # ⑤ Analysis results
        self._section(body, "⑤ Analysis Results  分析结果")
        self._result_box = ctk.CTkTextbox(
            body, width=740, height=340,
            font=self._MONO_FONT, state="disabled")
        self._result_box.pack(fill="x", pady=(0, 6))

        export_row = ctk.CTkFrame(body, fg_color="transparent")
        export_row.pack(anchor="e")
        self._export_btn = ctk.CTkButton(
            export_row, text="Export PDF", width=120,
            command=self._export_pdf, state="disabled")
        self._export_btn.pack()

    def _section(self, parent, text):
        ctk.CTkLabel(parent, text=text, font=self._LABEL_FONT,
                     anchor="w").pack(anchor="w", pady=(10, 2))

    # -----------------------------------------------------------------------
    # Scenario handling
    # -----------------------------------------------------------------------

    def _on_scenario_changed(self, *_):
        for w in self._extra_frame.winfo_children():
            w.destroy()
        self._extra_vars.clear()

        scenario = self._scenario_var.get()
        fields = _SCENARIO_EXTRA_FIELDS.get(scenario, [])

        if not fields:
            self._extra_sep.pack_forget()
            self._extra_frame.pack_forget()
            self._refresh_kb_status()
            return

        self._extra_sep.pack(fill="x", padx=12, pady=4)
        self._extra_frame.pack(fill="x", padx=12, pady=(0, 8))

        grid = ctk.CTkFrame(self._extra_frame, fg_color="transparent")
        grid.pack(fill="x")
        for i, (key, label, unit) in enumerate(fields):
            var = ctk.StringVar()
            self._extra_vars[key] = var
            col = (i % 3) * 3
            row = i // 3
            lbl_text = f"{label}" + (f" ({unit})" if unit else "")
            ctk.CTkLabel(grid, text=lbl_text, font=self._SMALL_FONT,
                         anchor="e", width=115).grid(
                row=row, column=col, sticky="e", padx=(8, 2), pady=2)
            ctk.CTkEntry(grid, textvariable=var, width=90).grid(
                row=row, column=col+1, sticky="w", padx=(0, 12), pady=2)

        self._refresh_kb_status()

    # -----------------------------------------------------------------------
    # Actions
    # -----------------------------------------------------------------------

    def _browse_report(self):
        path = filedialog.askopenfilename(
            title="Select water quality report",
            filetypes=[
                ("Report files", "*.pdf *.png *.jpg *.jpeg"),
                ("PDF", "*.pdf"), ("Images", "*.png *.jpg *.jpeg"),
            ],
        )
        if path:
            self._report_path = Path(path)
            self._file_label.configure(
                text=self._report_path.name, text_color="black")

    def _on_extract(self):
        if not self._report_path:
            messagebox.showwarning("No file", "Please select a report file first.")
            return
        if not self._api_key:
            messagebox.showwarning("No API key",
                                   "Please set your Anthropic API key first.")
            self._set_api_key()
            return
        self._set_status(0.2, "Extracting parameters via Claude vision…")
        self._analyze_btn.configure(state="disabled")
        threading.Thread(target=self._extract_worker, daemon=True).start()

    def _extract_worker(self):
        try:
            import report_extractor
            result = report_extractor.extract(self._report_path, self._api_key)
            if "error" in result:
                self.after(0, self._on_error, result["error"])
                return
            self._extracted = result
            self.after(0, self._populate_fields, result)
            self.after(0, self._set_status, 1.0, "Parameters extracted. Review and click Analyze.")
            self.after(0, lambda: self._analyze_btn.configure(state="normal"))
        except Exception as exc:
            self.after(0, self._on_error, exc)

    def _populate_fields(self, data: dict):
        for key, var in self._meta_vars.items():
            val = data.get(key, "")
            var.set("" if val is None else str(val))
        for key, var in self._param_vars.items():
            val = data.get(key)
            var.set("" if val is None else str(val))
        for key, var in self._extra_vars.items():
            val = data.get(key)
            var.set("" if val is None else str(val))

    def _auto_calc_alkalinity(self):
        """Auto-fill Alkalinity from HCO3+CO3 ppm (×50/61.02) or meq/L (×50)."""
        try:
            hco3_ppm = float(self._param_vars["HCO3_CO3_ppm"].get())
            alk = round(hco3_ppm * (50 / 61.02), 1)
        except ValueError:
            try:
                hco3_meql = float(self._param_vars["HCO3_CO3_meqL"].get())
                alk = round(hco3_meql * 50, 1)
            except ValueError:
                return
        self._param_vars["Alkalinity_ppm"].set(str(alk))

    def _on_analyze(self):
        if not self._api_key:
            messagebox.showwarning("No API key",
                                   "Please set your Anthropic API key first.")
            self._set_api_key()
            return
        data = self._collect_data()
        if not any(v for k, v in data.items() if k not in ("Sample_ID", "Grower")):
            messagebox.showwarning("No data",
                                   "No parameters found. Extract from a report first, "
                                   "or fill in the fields manually.")
            return
        scenario = self._scenario_var.get()
        self._set_status(0.15, f"Running AI analysis ({scenario})…")
        self._analyze_btn.configure(state="disabled")
        threading.Thread(target=self._analyze_worker,
                         args=(data, scenario), daemon=True).start()

    def _analyze_worker(self, data: dict, scenario: str = "Irrigation Water"):
        try:
            import water_ai_analyzer
            self.after(0, self._set_status, 0.4, "Retrieving relevant knowledge…")
            result = water_ai_analyzer.analyze(data, self._api_key, scenario)
            self.after(0, self._show_result, result)
        except Exception as exc:
            self.after(0, self._on_error, exc)

    def _show_result(self, text: str):
        self._result_box.configure(state="normal")
        self._result_box.delete("1.0", "end")
        self._result_box.insert("1.0", text)
        self._result_box.configure(state="disabled")
        self._export_btn.configure(state="normal")
        self._analyze_btn.configure(state="normal")
        self._set_status(1.0, "Analysis complete.")
        self._analysis_text = text

    def _on_reindex(self):
        scenario = self._scenario_var.get()
        self._kb_status.configure(
            text=f"Indexing [{scenario}]…", text_color="#1F6AA5")
        threading.Thread(target=self._reindex_worker,
                         args=(scenario,), daemon=True).start()

    def _reindex_worker(self, scenario: str):
        try:
            import knowledge_base

            def progress(i, total, name):
                msg = f"Indexing {i+1}/{total}: {name}…"
                self.after(0, lambda m=msg: self._kb_status.configure(
                    text=m, text_color="#1F6AA5"))

            count = knowledge_base.ingest(scenario=scenario, progress_cb=progress)
            self.after(0, self._refresh_kb_status)
            self.after(0, messagebox.showinfo, "Done",
                       f"[{scenario}] Re-index complete. {count} file(s) updated.")
        except Exception as exc:
            err = str(exc)
            self.after(0, lambda e=err: self._kb_status.configure(
                text=f"Index error: {e}", text_color="red"))

    def _refresh_kb_status(self):
        try:
            import knowledge_base
            scenario  = self._scenario_var.get()
            sc_docs   = knowledge_base.doc_count(scenario)
            gen_docs  = knowledge_base.doc_count("General")
            parts = []
            if sc_docs:
                parts.append(f"{sc_docs} doc(s) in [{scenario}]")
            if gen_docs:
                parts.append(f"{gen_docs} doc(s) in [General]")
            if parts:
                self._kb_status.configure(
                    text="  |  ".join(parts), text_color="green")
            else:
                self._kb_status.configure(
                    text=f"No docs — add files to  data_sources/{scenario}/  or  data_sources/General/  then Re-index",
                    text_color="gray")
        except Exception:
            self._kb_status.configure(
                text="Knowledge base not initialised yet", text_color="gray")

    def _export_pdf(self):
        if not hasattr(self, "_analysis_text"):
            return
        save_path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")],
            initialfile="water_analysis.pdf",
        )
        if not save_path:
            return
        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.units import inch

            doc = SimpleDocTemplate(save_path, pagesize=letter,
                                    rightMargin=inch, leftMargin=inch,
                                    topMargin=inch, bottomMargin=inch)
            styles = getSampleStyleSheet()
            story = []
            for line in self._analysis_text.split("\n"):
                line = line.strip()
                if line.startswith("## "):
                    story.append(Paragraph(line[3:], styles["Heading2"]))
                elif line.startswith("# "):
                    story.append(Paragraph(line[2:], styles["Heading1"]))
                elif line:
                    story.append(Paragraph(line.replace("&", "&amp;")
                                           .replace("<", "&lt;")
                                           .replace(">", "&gt;"),
                                           styles["Normal"]))
                else:
                    story.append(Spacer(1, 6))
            doc.build(story)
            self._last_pdf = Path(save_path)
            subprocess.run(["open", save_path])
        except Exception as exc:
            messagebox.showerror("Export failed", str(exc))

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------

    def _collect_data(self) -> dict:
        data = {}
        for key, var in self._meta_vars.items():
            v = var.get().strip()
            if v:
                data[key] = v
        for key, var in self._param_vars.items():
            v = var.get().strip()
            if v:
                try:
                    data[key] = float(v)
                except ValueError:
                    data[key] = v
        for key, var in self._extra_vars.items():
            v = var.get().strip()
            if v:
                try:
                    data[key] = float(v)
                except ValueError:
                    data[key] = v
        return data

    def _set_api_key(self):
        key = simpledialog.askstring(
            "Anthropic API Key",
            "Enter your Anthropic API key:\n(stored locally in config/api_config.json)",
            show="*",
        )
        if key and key.strip():
            self._api_key = key.strip()
            self._save_api_key()

    def _load_api_key(self):
        if _API_CFG.exists():
            try:
                with open(_API_CFG, encoding="utf-8") as f:
                    self._api_key = json.load(f).get("api_key", "")
            except Exception:
                pass

    def _save_api_key(self):
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(_API_CFG, "w", encoding="utf-8") as f:
            json.dump({"api_key": self._api_key}, f, indent=2)

    def _set_status(self, value: float, msg: str):
        self.after(0, lambda v=value, m=msg: (
            self._progress.set(v),
            self._status.configure(text=m),
        ))

    def _on_error(self, exc):
        self._analyze_btn.configure(state="normal")
        self._set_status(0, f"Error: {exc}")
        messagebox.showerror("Error", str(exc))


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app = WaterAIApp()
    app.mainloop()
