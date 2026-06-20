"""
main.py  -  CPU Scheduling Simulator (Tkinter Desktop GUI)
==========================================================
Operating Systems - Final Project

A desktop front-end for the scheduling engines in scheduling_algorithms.py.

Features
--------
  * Editable process table  (Process ID / Arrival / Burst / Priority)
  * Add / delete rows, clear, and random workload generation
  * Seven scheduling engines: FCFS, SJF, SRTF, Round Robin,
    Priority (non-preemptive & preemptive), and Multilevel Queue
  * Per-process metrics table (Completion / Turnaround / Waiting time)
  * Average Waiting Time + Average Turnaround Time summary
  * Embedded Matplotlib Gantt chart
  * Real-time tick-by-tick animation of the timeline
  * "Compare All" window: side-by-side bar chart + summary table
  * Export results to a multi-sheet Excel file (CSV fallback)

Run with:  python main.py
Requires:  Python 3.x, tkinter, pandas, matplotlib  (openpyxl for Excel export)
"""

import random
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import pandas as pd

import matplotlib
matplotlib.use("TkAgg")  # bind Matplotlib to the Tkinter event loop
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

import scheduling_algorithms as sa


# ---------------------------------------------------------------------------
# Shared plotting palette
# ---------------------------------------------------------------------------
COLORS_POOL = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd',
               '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf']
IDLE_COLOR = "#cfd8dc"


def build_color_map(gantt_log):
    """Map every process ID in a log to a stable colour (IDLE -> grey)."""
    unique_processes = sorted({entry[0] for entry in gantt_log if entry[0] != "IDLE"})
    cmap = {pid: COLORS_POOL[i % len(COLORS_POOL)] for i, pid in enumerate(unique_processes)}
    cmap["IDLE"] = IDLE_COLOR
    return cmap


def draw_gantt(ax, gantt_log, upto=None, title="CPU Scheduling Timeline (Gantt Chart)"):
    """
    Render a Gantt chart onto a Matplotlib Axes.
    If `upto` is given, only the timeline up to that tick is drawn (used for animation).
    """
    ax.clear()
    if not gantt_log:
        ax.set_title("No simulation run yet")
        ax.set_yticks([])
        return

    color_map = build_color_map(gantt_log)
    max_time = gantt_log[-1][2]

    for pid, start, end in gantt_log:
        if upto is not None:
            if start >= upto:
                continue
            end = min(end, upto)
        duration = end - start
        if duration <= 0:
            continue
        ax.barh(y=0, width=duration, left=start, align='center',
                color=color_map[pid], edgecolor='black', alpha=0.85)
        if duration > 0.4:
            ax.text(start + duration / 2, 0, pid, va='center', ha='center',
                    color='white' if pid != "IDLE" else 'black',
                    fontweight='bold', fontsize=10)

    ax.set_yticks([])
    ax.set_xlabel('Time (ms)', fontsize=11, fontweight='bold')
    ax.set_title(title, fontsize=12, fontweight='bold', pad=12)
    ax.set_xlim(0, max_time + 1)
    if max_time <= 50:
        ax.set_xticks(range(0, max_time + 1, 2 if max_time > 25 else 1))
    else:
        ax.set_xticks(range(0, max_time + 1, 5))
    ax.grid(axis='x', linestyle='--', alpha=0.5)
    for spine in ['top', 'left', 'right']:
        ax.spines[spine].set_visible(False)


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------
class SchedulerApp:
    COLUMNS = ("Process ID", "Arrival Time", "Burst Time", "Priority")

    def __init__(self, root):
        self.root = root
        self.root.title("CPU Scheduling Simulator")
        self.root.geometry("1180x820")
        self.root.minsize(1000, 720)

        self.process_rows = []      # list of dicts {entry widgets...}
        self._anim_job = None       # tkinter .after() handle for animation
        self.last_log = None        # cache of most recent gantt_log
        self.last_metrics = None    # cache of most recent metrics DataFrame

        self._build_styles()
        self._build_layout()

        # Seed three sample processes so the table is never empty
        for i in range(1, 4):
            self._add_row(f"P{i}", arrival=i - 1, burst=4, priority=1)

    # -- styling -----------------------------------------------------------
    def _build_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"))
        style.configure("Section.TLabel", font=("Segoe UI", 11, "bold"))
        style.configure("Summary.TLabel", font=("Segoe UI", 11, "bold"), foreground="#1565c0")
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

    # -- layout ------------------------------------------------------------
    def _build_layout(self):
        ttk.Label(self.root, text="CPU Scheduling Simulator",
                  style="Title.TLabel").pack(pady=(10, 2))
        ttk.Label(self.root,
                  text="Operating Systems Final Project  -  Priority convention: lower number = higher priority"
                  ).pack(pady=(0, 8))

        # Single 2x2 grid body:
        #   row 0:  [ input table ]   [ controls ]
        #   row 1:  [ gantt chart ]   [ per-process metrics ]
        body = ttk.Frame(self.root)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        body.columnconfigure(0, weight=3)   # left column (input + gantt)
        body.columnconfigure(1, weight=2)   # right column (controls + metrics)
        body.rowconfigure(1, weight=1)      # bottom row grows to fill the window

        self._build_input_panel(body)       # -> row 0, col 0
        self._build_control_panel(body)     # -> row 0, col 1

        # Gantt chart canvas (bottom-left, now smaller / no longer full width)
        chart_frame = ttk.LabelFrame(body, text="Gantt Chart")
        chart_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(8, 0))
        self.fig = Figure(figsize=(7.0, 2.2), dpi=100)
        self.ax = self.fig.add_subplot(111)
        draw_gantt(self.ax, [])  # placeholder
        self.canvas = FigureCanvasTkAgg(self.fig, master=chart_frame)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        # Per-process metrics table (bottom-right)
        self._build_results_panel(body)     # -> row 1, col 1

    def _build_input_panel(self, parent):
        frame = ttk.LabelFrame(parent, text="Process Table")
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        header = ttk.Frame(frame)
        header.pack(fill="x", padx=6, pady=(6, 0))
        widths = (12, 12, 12, 10)
        for col, w in zip(self.COLUMNS, widths):
            ttk.Label(header, text=col, width=w, style="Section.TLabel",
                      anchor="center").pack(side="left", padx=2)
        ttk.Label(header, text="", width=4).pack(side="left")

        # Scrollable area for the dynamic rows
        canvas = tk.Canvas(frame, height=190, highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        self.rows_container = ttk.Frame(canvas)
        self.rows_container.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.rows_container, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=4)
        scrollbar.pack(side="right", fill="y")

        # Row management buttons
        btns = ttk.Frame(frame)
        btns.pack(fill="x", padx=6, pady=(0, 6))
        ttk.Button(btns, text="+ Add Process", command=lambda: self._add_row()).pack(side="left", padx=2)
        ttk.Button(btns, text="Clear All", command=self._clear_rows).pack(side="left", padx=2)
        ttk.Label(btns, text="Random:").pack(side="left", padx=(12, 2))
        self.random_count = tk.IntVar(value=5)
        ttk.Spinbox(btns, from_=1, to=10, width=4,
                    textvariable=self.random_count).pack(side="left")
        ttk.Button(btns, text="Generate",
                   command=self._generate_random).pack(side="left", padx=4)

    def _build_control_panel(self, parent):
        frame = ttk.LabelFrame(parent, text="Simulation Controls")
        frame.grid(row=0, column=1, sticky="nsew")

        ttk.Label(frame, text="Algorithm:", style="Section.TLabel").pack(anchor="w", padx=8, pady=(8, 2))
        self.algo_var = tk.StringVar(value="FCFS")
        self.algo_menu = ttk.Combobox(frame, textvariable=self.algo_var, state="readonly",
                                      values=list(sa.ALGORITHMS.keys()))
        self.algo_menu.pack(fill="x", padx=8)

        q_frame = ttk.Frame(frame)
        q_frame.pack(fill="x", padx=8, pady=8)
        ttk.Label(q_frame, text="Time Quantum (RR / MLQ):").pack(side="left")
        self.quantum_var = tk.IntVar(value=3)
        ttk.Spinbox(q_frame, from_=1, to=20, width=5,
                    textvariable=self.quantum_var).pack(side="left", padx=6)

        ttk.Button(frame, text="Run Simulation",
                   command=self.run_simulation).pack(fill="x", padx=8, pady=3)
        ttk.Button(frame, text="Animate Timeline",
                   command=self.animate_timeline).pack(fill="x", padx=8, pady=3)
        ttk.Button(frame, text="Compare All Algorithms",
                   command=self.compare_all).pack(fill="x", padx=8, pady=3)
        ttk.Button(frame, text="Export Results...",
                   command=self.export_results).pack(fill="x", padx=8, pady=3)

        ttk.Separator(frame).pack(fill="x", padx=8, pady=8)
        self.avg_wt_label = ttk.Label(frame, text="Average Waiting Time:  -",
                                      style="Summary.TLabel")
        self.avg_wt_label.pack(anchor="w", padx=8, pady=2)
        self.avg_tat_label = ttk.Label(frame, text="Average Turnaround Time:  -",
                                       style="Summary.TLabel")
        self.avg_tat_label.pack(anchor="w", padx=8, pady=2)
        self.order_label = ttk.Label(frame, text="Execution Order:  -", wraplength=300)
        self.order_label.pack(anchor="w", padx=8, pady=(6, 8))

    def _build_results_panel(self, parent):
        frame = ttk.LabelFrame(parent, text="Per-Process Metrics")
        frame.grid(row=1, column=1, sticky="nsew", pady=(8, 0))
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        # (column id, heading text, min width). Columns stretch to fill the panel.
        cols = [
            ("Process ID", "PID", 55),
            ("Arrival Time", "Arrival", 60),
            ("Burst Time", "Burst", 55),
            ("Priority", "Prio", 50),
            ("Completion Time", "Compl.", 60),
            ("Turnaround Time", "TAT", 50),
            ("Waiting Time", "WT", 50),
        ]
        col_ids = [c[0] for c in cols]
        self.metrics_tree = ttk.Treeview(frame, columns=col_ids, show="headings", height=8)
        for cid, text, w in cols:
            self.metrics_tree.heading(cid, text=text)
            self.metrics_tree.column(cid, width=w, minwidth=40, anchor="center", stretch=True)

        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.metrics_tree.yview)
        hsb = ttk.Scrollbar(frame, orient="horizontal", command=self.metrics_tree.xview)
        self.metrics_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.metrics_tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=(6, 0))
        vsb.grid(row=0, column=1, sticky="ns", pady=(6, 0))
        hsb.grid(row=1, column=0, sticky="ew", padx=(6, 0))

        ttk.Label(frame, text="PID=Process ID   Compl.=Completion   TAT=Turnaround   WT=Waiting",
                  font=("Segoe UI", 8)).grid(row=2, column=0, columnspan=2,
                                             sticky="w", padx=8, pady=(2, 6))

    # -- process-table helpers --------------------------------------------
    def _add_row(self, pid=None, arrival=0, burst=1, priority=1):
        if pid is None:
            pid = f"P{len(self.process_rows) + 1}"
        row_frame = ttk.Frame(self.rows_container)
        row_frame.pack(fill="x", pady=1)

        pid_var = tk.StringVar(value=str(pid))
        arr_var = tk.StringVar(value=str(arrival))
        burst_var = tk.StringVar(value=str(burst))
        prio_var = tk.StringVar(value=str(priority))

        ttk.Entry(row_frame, textvariable=pid_var, width=12, justify="center").pack(side="left", padx=2)
        ttk.Entry(row_frame, textvariable=arr_var, width=12, justify="center").pack(side="left", padx=2)
        ttk.Entry(row_frame, textvariable=burst_var, width=12, justify="center").pack(side="left", padx=2)
        ttk.Entry(row_frame, textvariable=prio_var, width=10, justify="center").pack(side="left", padx=2)

        row = {"frame": row_frame, "pid": pid_var, "arrival": arr_var,
               "burst": burst_var, "priority": prio_var}
        ttk.Button(row_frame, text="X", width=3,
                   command=lambda: self._delete_row(row)).pack(side="left", padx=2)
        self.process_rows.append(row)

    def _delete_row(self, row):
        row["frame"].destroy()
        self.process_rows.remove(row)

    def _clear_rows(self):
        for row in list(self.process_rows):
            row["frame"].destroy()
        self.process_rows.clear()

    def _generate_random(self):
        self._clear_rows()
        for i in range(1, self.random_count.get() + 1):
            self._add_row(f"P{i}",
                          arrival=random.randint(0, 10),
                          burst=random.randint(1, 15),
                          priority=random.randint(1, 5))

    def _collect_dataframe(self):
        """Validate the table and return a pandas DataFrame, or None on error."""
        if not self.process_rows:
            messagebox.showwarning("No processes",
                                   "Add at least one process or generate a random workload.")
            return None
        data = []
        for idx, row in enumerate(self.process_rows, start=1):
            pid = row["pid"].get().strip() or f"P{idx}"
            try:
                arrival = int(row["arrival"].get())
                burst = int(row["burst"].get())
                priority = int(row["priority"].get())
            except ValueError:
                messagebox.showerror("Invalid input",
                                     f"Row {idx}: Arrival, Burst and Priority must be whole numbers.")
                return None
            if burst <= 0:
                messagebox.showerror("Invalid input",
                                     f"Row {idx}: Burst Time must be greater than 0.")
                return None
            if arrival < 0:
                messagebox.showerror("Invalid input",
                                     f"Row {idx}: Arrival Time cannot be negative.")
                return None
            data.append({"Process ID": pid, "Arrival Time": arrival,
                         "Burst Time": burst, "Priority": priority})
        return pd.DataFrame(data)

    # -- simulation actions ------------------------------------------------
    def run_simulation(self):
        self._cancel_animation()
        df = self._collect_dataframe()
        if df is None:
            return
        name = self.algo_var.get()
        gantt_log, metrics = sa.run_algorithm(name, df, quantum=self.quantum_var.get())

        self.last_log = gantt_log
        self.last_metrics = metrics

        # Metrics table
        for item in self.metrics_tree.get_children():
            self.metrics_tree.delete(item)
        for _, r in metrics.iterrows():
            self.metrics_tree.insert("", "end", values=(
                r["Process ID"], r["Arrival Time"], r["Burst Time"], r["Priority"],
                r["Completion Time"], r["Turnaround Time"], r["Waiting Time"]))

        # Summary
        self.avg_wt_label.config(text=f"Average Waiting Time:  {metrics['Waiting Time'].mean():.2f} ms")
        self.avg_tat_label.config(text=f"Average Turnaround Time:  {metrics['Turnaround Time'].mean():.2f} ms")
        order = "  ".join(e[0] for e in gantt_log)
        self.order_label.config(text=f"Execution Order:  {order}")

        # Gantt
        draw_gantt(self.ax, gantt_log, title=f"{name} - Gantt Chart")
        self.fig.tight_layout()
        self.canvas.draw()

    def animate_timeline(self):
        """Step through the cached timeline tick-by-tick using root.after()."""
        if not self.last_log:
            self.run_simulation()
            if not self.last_log:
                return
        self._cancel_animation()
        max_time = self.last_log[-1][2]
        name = self.algo_var.get()

        def step(tick):
            draw_gantt(self.ax, self.last_log, upto=tick,
                       title=f"{name} - Live Execution (t = {tick} ms)")
            self.fig.tight_layout()
            self.canvas.draw()
            if tick < max_time:
                self._anim_job = self.root.after(250, lambda: step(tick + 1))
            else:
                self._anim_job = None

        step(1)

    def _cancel_animation(self):
        if self._anim_job is not None:
            self.root.after_cancel(self._anim_job)
            self._anim_job = None

    def compare_all(self):
        df = self._collect_dataframe()
        if df is None:
            return
        q = self.quantum_var.get()

        rows = []
        for name in sa.ALGORITHMS:
            _, m = sa.run_algorithm(name, df, quantum=q)
            label = name + (f" (Q={q})" if sa.ALGORITHMS[name][1] else "")
            rows.append({"Algorithm": label,
                         "Avg Waiting Time": m["Waiting Time"].mean(),
                         "Avg Turnaround Time": m["Turnaround Time"].mean()})
        comp = pd.DataFrame(rows)

        win = tk.Toplevel(self.root)
        win.title("Algorithm Performance Comparison")
        win.geometry("960x640")

        # Summary table
        tbl = ttk.Treeview(win, columns=("Algorithm", "Avg WT", "Avg TAT"),
                           show="headings", height=8)
        for c, w in (("Algorithm", 320), ("Avg WT", 140), ("Avg TAT", 140)):
            tbl.heading(c, text=c)
            tbl.column(c, width=w, anchor="center")
        for _, r in comp.iterrows():
            tbl.insert("", "end", values=(r["Algorithm"],
                                          f"{r['Avg Waiting Time']:.2f}",
                                          f"{r['Avg Turnaround Time']:.2f}"))
        tbl.pack(fill="x", padx=10, pady=10)

        # Grouped bar chart
        fig = Figure(figsize=(9, 4.2), dpi=100)
        ax = fig.add_subplot(111)
        x = range(len(comp))
        width = 0.38
        ax.bar([i - width / 2 for i in x], comp["Avg Waiting Time"], width,
               label="Avg Waiting Time", color='#2196f3', edgecolor='black', alpha=0.9)
        ax.bar([i + width / 2 for i in x], comp["Avg Turnaround Time"], width,
               label="Avg Turnaround Time", color='#4caf50', edgecolor='black', alpha=0.9)
        ax.set_ylabel("Time (ms)", fontweight='bold')
        ax.set_title("Comparative CPU Scheduling Performance", fontweight='bold', pad=14)
        ax.set_xticks(list(x))
        ax.set_xticklabels(comp["Algorithm"], rotation=20, ha='right', fontsize=8)
        ax.legend()
        ax.grid(axis='y', linestyle='--', alpha=0.4)
        for spine in ['top', 'right']:
            ax.spines[spine].set_visible(False)
        fig.tight_layout()
        FigureCanvasTkAgg(fig, master=win).get_tk_widget().pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def export_results(self):
        df = self._collect_dataframe()
        if df is None:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel workbook", "*.xlsx"), ("CSV file", "*.csv")],
            title="Save simulation results")
        if not path:
            return

        # Build a metrics sheet for every algorithm
        sheets = {"Input_Workload": df}
        for name in sa.ALGORITHMS:
            _, m = sa.run_algorithm(name, df, quantum=self.quantum_var.get())
            safe = name.replace(" ", "_").replace("(", "").replace(")", "").replace("/", "")[:31]
            sheets[safe] = m

        try:
            if path.lower().endswith(".csv"):
                # CSV cannot hold multiple sheets -> write the active algorithm's metrics
                _, m = sa.run_algorithm(self.algo_var.get(), df, quantum=self.quantum_var.get())
                m.to_csv(path, index=False)
            else:
                with pd.ExcelWriter(path, engine="openpyxl") as writer:
                    for sheet_name, frame in sheets.items():
                        frame.to_excel(writer, sheet_name=sheet_name, index=False)
            messagebox.showinfo("Export complete", f"Results saved to:\n{path}")
        except Exception as exc:
            messagebox.showerror("Export failed", f"Could not save file:\n{exc}")


def main():
    root = tk.Tk()
    SchedulerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()