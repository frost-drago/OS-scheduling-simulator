# CPU Scheduling Simulator

Operating Systems Final Project — Python + Tkinter desktop application.

## Files

| File | Purpose |
|------|---------|
| `main.py` | Tkinter GUI. Run this. Handles the process table, controls, Gantt chart, animation, comparison window, and export. |
| `scheduling_algorithms.py` | All scheduling engines (pure logic, no UI). Imported by `main.py`. |

## How to run

```bash
python main.py
```

**Requirements:** Python 3.x with `tkinter`, `pandas`, `matplotlib`.
For Excel export you also need `openpyxl` (`pip install pandas matplotlib openpyxl`).
`tkinter` ships with standard Python on Windows/macOS. On Linux install it with
`sudo apt install python3-tk`.

## Algorithms implemented

Part 1 (required): FCFS, SJF (non-preemptive), Round Robin, Priority (non-preemptive).
Plus: SRTF (preemptive SJF), Priority (preemptive), and a 2-level Multilevel Queue.

## Advanced features (Part 2)

- Graphical user interface (Tkinter)
- Random workload generation
- Real-time tick-by-tick timeline animation ("Animate Timeline")
- Automatic algorithm comparison ("Compare All Algorithms") with bar chart + table
- Performance statistics visualisation (embedded Matplotlib)
- Export to multi-sheet Excel (CSV fallback)

## Notes

- Priority convention: **lower number = higher priority**.
- The Multilevel Queue places priority ≤ 2 in a Round Robin foreground queue and
  priority > 2 in an FCFS background queue, with the foreground preempting the background.
- Metrics: Turnaround Time = Completion − Arrival; Waiting Time = Turnaround − Burst.
