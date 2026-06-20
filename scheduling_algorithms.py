"""
scheduling_algorithms.py
========================
Core CPU scheduling engines for the simulator.

Each function takes a pandas DataFrame with the columns
    ['Process ID', 'Arrival Time', 'Burst Time', 'Priority']
and returns a tuple:
    gantt_log  -> list of (Process_ID, Start_Time, End_Time)
    df_metrics -> DataFrame with Completion / Turnaround / Waiting times per process

This module contains NO user-interface code so it can be imported by the GUI,
by tests, or by any other script. All scheduling logic is identical to the
original notebook implementation.
"""

import pandas as pd


# ---------------------------------------------------------------------------
# First Come First Serve (FCFS)
# ---------------------------------------------------------------------------
def simulate_fcfs(df_input):
    """
    Simulates First Come First Serve (FCFS) CPU Scheduling.
    Input: Pandas DataFrame from the UI with columns: ['Process ID', 'Arrival Time', 'Burst Time', 'Priority']
    Outputs:
        - gantt_log: List of tuples (Process_ID, Start_Time, End_Time)
        - df_metrics: DataFrame containing WT, TAT, and completion stats for each process
    """
    # 1. Work on a copy and sort by Arrival Time to ensure FCFS order
    df = df_input.copy()
    df = df.sort_values(by="Arrival Time").reset_index(drop=True)

    # Initialize list tracking variables
    gantt_log = []
    completion_times = []
    waiting_times = []
    turnaround_times = []

    current_time = 0

    for i, row in df.iterrows():
        pid = row["Process ID"]
        arrival = row["Arrival Time"]
        burst = row["Burst Time"]

        # If the CPU is idle waiting for the next process to arrive
        if current_time < arrival:
            # Document the idle period in our Gantt log
            gantt_log.append(("IDLE", current_time, arrival))
            current_time = arrival

        start_time = current_time
        end_time = start_time + burst

        # Log the process execution timeline
        gantt_log.append((pid, start_time, end_time))

        # Calculate OS performance metrics
        comp_time = end_time
        tat = comp_time - arrival
        wt = tat - burst

        # Append calculated values
        completion_times.append(comp_time)
        turnaround_times.append(tat)
        waiting_times.append(wt)

        # Fast-forward the CPU timeline clock
        current_time = end_time

    # 2. Bind the new metrics back to our structural dataframe
    df["Completion Time"] = completion_times
    df["Turnaround Time"] = turnaround_times
    df["Waiting Time"] = waiting_times

    return gantt_log, df


# ---------------------------------------------------------------------------
# Non-Preemptive Shortest Job First (SJF)
# ---------------------------------------------------------------------------
def simulate_sjf_non_preemptive(df_input):
    """
    Simulates Non-Preemptive Shortest Job First (SJF) CPU Scheduling.
    Handles dynamic arrival times and CPU idle gaps cleanly.

    Input: Pandas DataFrame from the UI
    Outputs:
        - gantt_log: List of tuples (Process_ID, Start_Time, End_Time)
        - df_metrics: DataFrame containing WT, TAT, and completion stats
    """
    # 1. Prepare tracking data from input
    processes = []
    for i, row in df_input.iterrows():
        processes.append({
            "Process ID": row["Process ID"],
            "Arrival Time": int(row["Arrival Time"]),
            "Burst Time": int(row["Burst Time"]),
            "Priority": int(row["Priority"]),
            "Remaining Burst": int(row["Burst Time"])  # Essential for status tracking
        })

    gantt_log = []
    completed_processes = []
    current_time = 0
    total_processes = len(processes)

    # 2. Main Simulation Loop
    while len(completed_processes) < total_processes:
        # Filter out all processes that have arrived up to 'current_time' and are not finished
        ready_queue = [p for p in processes if p["Arrival Time"] <= current_time and p["Remaining Burst"] > 0]

        if not ready_queue:
            # If nothing is in the ready queue, check if any processes remain in the system
            uncompleted = [p for p in processes if p["Remaining Burst"] > 0]
            if uncompleted:
                # Fast forward the timeline clock to the next process arrival point
                next_arrival = min(p["Arrival Time"] for p in uncompleted)
                gantt_log.append(("IDLE", current_time, next_arrival))
                current_time = next_arrival
                continue

        # Non-Preemptive Rule: Select the process with the SHORTEST burst time
        # If there's a tie, it falls back to whoever arrived first (FCFS)
        current_process = min(ready_queue, key=lambda x: (x["Burst Time"], x["Arrival Time"]))

        # Execute the process entirely without interruption
        pid = current_process["Process ID"]
        arrival = current_process["Arrival Time"]
        burst = current_process["Burst Time"]

        start_time = current_time
        end_time = start_time + burst

        # Record into execution matrix
        gantt_log.append((pid, start_time, end_time))

        # Calculate standard system performance metrics
        comp_time = end_time
        tat = comp_time - arrival
        wt = tat - burst

        current_process["Completion Time"] = comp_time
        current_process["Turnaround Time"] = tat
        current_process["Waiting Time"] = wt
        current_process["Remaining Burst"] = 0  # Marks as finished

        completed_processes.append(current_process)

        # Advance system clock
        current_time = end_time

    # 3. Format outputs back into a clean Pandas DataFrame matching FCFS layout
    df_metrics = pd.DataFrame(completed_processes)
    # Drop internal execution tracking column before output
    df_metrics = df_metrics.drop(columns=["Remaining Burst"])

    # Sort by Process ID or completion timeline to stay clean
    df_metrics = df_metrics.sort_values(by="Arrival Time").reset_index(drop=True)

    return gantt_log, df_metrics


# ---------------------------------------------------------------------------
# Preemptive SJF / Shortest Remaining Time First (SRTF)
# ---------------------------------------------------------------------------
def simulate_srtf(df_input):
    """
    Simulates Preemptive Shortest Job First / Shortest Remaining Time First (SRTF).
    Evaluates context switches at every clock boundary.

    Input: Pandas DataFrame containing standard process vectors
    Outputs:
        - gantt_log: List of tuples (Process_ID, Start_Time, End_Time)
        - df_metrics: DataFrame tracking final performance states
    """
    # 1. Structure internal tracking metrics dictionary mapping
    processes = []
    for i, row in df_input.iterrows():
        processes.append({
            "Process ID": row["Process ID"],
            "Arrival Time": int(row["Arrival Time"]),
            "Burst Time": int(row["Burst Time"]),
            "Priority": int(row["Priority"]),
            "Remaining Burst": int(row["Burst Time"]),
            "First Start Time": -1,
            "Completion Time": 0
        })

    raw_gantt_slices = []
    current_time = 0
    total_processes = len(processes)
    completed_count = 0

    # 2. Clock Tick Simulation Loop
    while completed_count < total_processes:
        # Filter processes currently residing in the Ready Queue
        ready_queue = [p for p in processes if p["Arrival Time"] <= current_time and p["Remaining Burst"] > 0]

        if not ready_queue:
            # Check if there are any future arrivals left
            uncompleted = [p for p in processes if p["Remaining Burst"] > 0]
            if uncompleted:
                next_arrival = min(p["Arrival Time"] for p in uncompleted)
                raw_gantt_slices.append(("IDLE", current_time, next_arrival))
                current_time = next_arrival
                continue
            else:
                break

        # Preemptive Selection Criterion: Evaluate SHORTEST REMAINING BURST TIME
        # Tie-breaker handles earliest arrival (FCFS)
        current_process = min(ready_queue, key=lambda x: (x["Remaining Burst"], x["Arrival Time"]))

        # Track initial execution touchpoint
        if current_process["First Start Time"] == -1:
            current_process["First Start Time"] = current_time

        # Execute for a single discrete clock tick increment
        start_tick = current_time
        current_time += 1
        current_process["Remaining Burst"] -= 1
        raw_gantt_slices.append((current_process["Process ID"], start_tick, current_time))

        # Post-execution lifecycle checks
        if current_process["Remaining Burst"] == 0:
            current_process["Completion Time"] = current_time
            current_process["Turnaround Time"] = current_time - current_process["Arrival Time"]
            current_process["Waiting Time"] = current_process["Turnaround Time"] - current_process["Burst Time"]
            completed_count += 1

    # 3. Compress consecutive identical slices for clean Gantt plotting
    gantt_log = []
    if raw_gantt_slices:
        prev_pid, prev_start, prev_end = raw_gantt_slices[0]

        for i in range(1, len(raw_gantt_slices)):
            curr_pid, curr_start, curr_end = raw_gantt_slices[i]
            if curr_pid == prev_pid:
                prev_end = curr_end  # Merge contiguous block fragments
            else:
                gantt_log.append((prev_pid, prev_start, prev_end))
                prev_pid, prev_start, prev_end = curr_pid, curr_start, curr_end
        gantt_log.append((prev_pid, prev_start, prev_end))

    # 4. Format metrics response vector matches matching prior layouts
    df_metrics = pd.DataFrame(processes)
    df_metrics = df_metrics.drop(columns=["Remaining Burst", "First Start Time"])
    df_metrics = df_metrics.sort_values(by="Arrival Time").reset_index(drop=True)

    return gantt_log, df_metrics


# ---------------------------------------------------------------------------
# Round Robin (RR)
# ---------------------------------------------------------------------------
def simulate_round_robin(df_input, quantum):
    """
    Simulates Round Robin (RR) CPU Scheduling without priority.
    Properly handles process preemption using a FIFO ready queue structure.

    Input:
        - df_input: Pandas DataFrame containing standard process vectors
        - quantum: Integer tracking the maximum allowed continuous execution burst
    Outputs:
        - gantt_log: List of tuples (Process_ID, Start_Time, End_Time)
        - df_metrics: DataFrame tracking final performance states
    """
    # 1. Structure internal tracking metrics
    processes = []
    for i, row in df_input.iterrows():
        processes.append({
            "Process ID": row["Process ID"],
            "Arrival Time": int(row["Arrival Time"]),
            "Burst Time": int(row["Burst Time"]),
            "Priority": int(row["Priority"]),
            "Remaining Burst": int(row["Burst Time"]),
            "Completion Time": 0
        })

    # Sort processes strictly by arrival time initially
    processes = sorted(processes, key=lambda x: x["Arrival Time"])

    gantt_log = []
    ready_queue = []
    current_time = 0
    completed_count = 0
    total_processes = len(processes)

    # Track which processes have already entered the ready queue to avoid duplicates
    visited = [False] * total_processes

    # Helper to push newly arrived processes into our FIFO queue
    def check_new_arrivals(c_time):
        for idx, p in enumerate(processes):
            if p["Arrival Time"] <= c_time and not visited[idx] and p["Remaining Burst"] > 0:
                ready_queue.append(p)
                visited[idx] = True

    # Seed the ready queue with the first process(es) at time 0 or earliest arrival
    check_new_arrivals(current_time)

    # If no process starts at time 0, find the earliest arrival time
    if not ready_queue and total_processes > 0:
        earliest_arrival = min(p["Arrival Time"] for p in processes)
        gantt_log.append(("IDLE", current_time, earliest_arrival))
        current_time = earliest_arrival
        check_new_arrivals(current_time)

    # 2. Simulation Loop
    while completed_count < total_processes:
        if ready_queue:
            # Pop the first process from the FIFO queue
            current_process = ready_queue.pop(0)
            pid = current_process["Process ID"]
            arrival = current_process["Arrival Time"]
            rem_burst = current_process["Remaining Burst"]

            # Determine execution time based on the Time Quantum
            exec_time = min(rem_burst, quantum)

            start_time = current_time
            current_time += exec_time
            current_process["Remaining Burst"] -= exec_time

            # Record into Gantt history log
            gantt_log.append((pid, start_time, current_time))

            # CRITICAL ROUND ROBIN STEP:
            # 1. Check if any new processes arrived *while* this process was running
            check_new_arrivals(current_time)

            # 2. If the current process isn't finished, put it at the back of the queue
            if current_process["Remaining Burst"] > 0:
                ready_queue.append(current_process)
            else:
                # Process completed! Calculate metrics
                current_process["Completion Time"] = current_time
                current_process["Turnaround Time"] = current_time - arrival
                current_process["Waiting Time"] = current_process["Turnaround Time"] - current_process["Burst Time"]
                completed_count += 1

        else:
            # CPU is IDLE waiting for a future process to arrive
            uncompleted = [p for p in processes if p["Remaining Burst"] > 0]
            if uncompleted:
                next_arrival = min(p["Arrival Time"] for p in uncompleted)
                gantt_log.append(("IDLE", current_time, next_arrival))
                current_time = next_arrival
                check_new_arrivals(current_time)
            else:
                break

    # 3. Format outputs into matching layout
    df_metrics = pd.DataFrame(processes)
    df_metrics = df_metrics.drop(columns=["Remaining Burst"])
    df_metrics = df_metrics.sort_values(by="Arrival Time").reset_index(drop=True)

    return gantt_log, df_metrics


# ---------------------------------------------------------------------------
# Non-Preemptive Priority Scheduling
# ---------------------------------------------------------------------------
def simulate_priority_non_preemptive(df_input):
    """
    Simulates Non-Preemptive Priority CPU Scheduling.
    Handles dynamic arrival times and CPU idle gaps cleanly.
    Convention: Lower priority number = Higher priority.

    Input: Pandas DataFrame from the UI
    Outputs:
        - gantt_log: List of tuples (Process_ID, Start_Time, End_Time)
        - df_metrics: DataFrame containing WT, TAT, and completion stats
    """
    # 1. Prepare internal tracking data from input
    processes = []
    for i, row in df_input.iterrows():
        processes.append({
            "Process ID": row["Process ID"],
            "Arrival Time": int(row["Arrival Time"]),
            "Burst Time": int(row["Burst Time"]),
            "Priority": int(row["Priority"]),
            "Remaining Burst": int(row["Burst Time"])
        })

    gantt_log = []
    completed_processes = []
    current_time = 0
    total_processes = len(processes)

    # 2. Main Simulation Loop
    while len(completed_processes) < total_processes:
        # Filter processes that have arrived and are not finished yet
        ready_queue = [p for p in processes if p["Arrival Time"] <= current_time and p["Remaining Burst"] > 0]

        if not ready_queue:
            # If the ready queue is empty, check if there are future processes arriving
            uncompleted = [p for p in processes if p["Remaining Burst"] > 0]
            if uncompleted:
                # Advance system clock to the next process arrival time
                next_arrival = min(p["Arrival Time"] for p in uncompleted)
                gantt_log.append(("IDLE", current_time, next_arrival))
                current_time = next_arrival
                continue
            else:
                break

        # Non-Preemptive Rule: Select the process with the HIGHEST priority (Lowest Priority Number)
        # Tie-breaker: If priorities are identical, fall back to First Come First Serve (Arrival Time)
        current_process = min(ready_queue, key=lambda x: (x["Priority"], x["Arrival Time"]))

        # Execute the chosen process to completion without interruption
        pid = current_process["Process ID"]
        arrival = current_process["Arrival Time"]
        burst = current_process["Burst Time"]

        start_time = current_time
        end_time = start_time + burst

        # Record into the Gantt chart log
        gantt_log.append((pid, start_time, end_time))

        # Calculate performance metrics
        comp_time = end_time
        tat = comp_time - arrival
        wt = tat - burst

        current_process["Completion Time"] = comp_time
        current_process["Turnaround Time"] = tat
        current_process["Waiting Time"] = wt
        current_process["Remaining Burst"] = 0  # Mark process as finished

        completed_processes.append(current_process)

        # Advance system clock
        current_time = end_time

    # 3. Format outputs into a clean Pandas DataFrame
    df_metrics = pd.DataFrame(completed_processes)
    df_metrics = df_metrics.drop(columns=["Remaining Burst"])
    df_metrics = df_metrics.sort_values(by="Arrival Time").reset_index(drop=True)

    return gantt_log, df_metrics


# ---------------------------------------------------------------------------
# Preemptive Priority Scheduling
# ---------------------------------------------------------------------------
def simulate_priority_preemptive(df_input):
    """
    Simulates Preemptive Priority CPU Scheduling.
    Evaluates context switches at every single 1ms clock tick boundary.
    Convention: Lower priority number = Higher priority.

    Input: Pandas DataFrame containing standard process vectors
    Outputs:
        - gantt_log: List of tuples (Process_ID, Start_Time, End_Time)
        - df_metrics: DataFrame tracking final performance states
    """
    # 1. Prepare internal tracking dictionary matrix structures
    processes = []
    for i, row in df_input.iterrows():
        processes.append({
            "Process ID": row["Process ID"],
            "Arrival Time": int(row["Arrival Time"]),
            "Burst Time": int(row["Burst Time"]),
            "Priority": int(row["Priority"]),
            "Remaining Burst": int(row["Burst Time"]),
            "Completion Time": 0
        })

    raw_gantt_slices = []
    current_time = 0
    total_processes = len(processes)
    completed_count = 0

    # 2. Clock Tick Simulation Loop
    while completed_count < total_processes:
        # Filter processes currently residing in the Ready Queue
        ready_queue = [p for p in processes if p["Arrival Time"] <= current_time and p["Remaining Burst"] > 0]

        if not ready_queue:
            # Check if there are future arrivals left to process
            uncompleted = [p for p in processes if p["Remaining Burst"] > 0]
            if uncompleted:
                next_arrival = min(p["Arrival Time"] for p in uncompleted)
                raw_gantt_slices.append(("IDLE", current_time, next_arrival))
                current_time = next_arrival
                continue
            else:
                break

        # Preemptive Selection Criterion: Evaluate HIGHEST PRIORITY (Lowest Priority Value)
        # Tie-breaker: Fall back to earliest arrival time (FCFS)
        current_process = min(ready_queue, key=lambda x: (x["Priority"], x["Arrival Time"]))

        # Execute for a single discrete clock tick increment (1ms)
        start_tick = current_time
        current_time += 1
        current_process["Remaining Burst"] -= 1
        raw_gantt_slices.append((current_process["Process ID"], start_tick, current_time))

        # Post-execution lifecycle checks
        if current_process["Remaining Burst"] == 0:
            current_process["Completion Time"] = current_time
            current_process["Turnaround Time"] = current_time - current_process["Arrival Time"]
            current_process["Waiting Time"] = current_process["Turnaround Time"] - current_process["Burst Time"]
            completed_count += 1

    # 3. Compress consecutive identical slices for clean Gantt plotting
    gantt_log = []
    if raw_gantt_slices:
        prev_pid, prev_start, prev_end = raw_gantt_slices[0]

        for i in range(1, len(raw_gantt_slices)):
            curr_pid, curr_start, curr_end = raw_gantt_slices[i]
            if curr_pid == prev_pid:
                prev_end = curr_end  # Merge consecutive tick fragments of the same process
            else:
                gantt_log.append((prev_pid, prev_start, prev_end))
                prev_pid, prev_start, prev_end = curr_pid, curr_start, curr_end
        gantt_log.append((prev_pid, prev_start, prev_end))

    # 4. Format metrics response vector to match prior layouts
    df_metrics = pd.DataFrame(processes)
    df_metrics = df_metrics.drop(columns=["Remaining Burst"])
    df_metrics = df_metrics.sort_values(by="Arrival Time").reset_index(drop=True)

    return gantt_log, df_metrics


# ---------------------------------------------------------------------------
# Multilevel Queue Scheduling (Advanced Feature)
# ---------------------------------------------------------------------------
def simulate_multilevel_queue(df_input, rr_quantum=3):
    """
    Simulates a 2-Level Multilevel Queue Scheduling System.
    Queue 1: High Priority (Priority <= 2) -> Managed via Round Robin
    Queue 2: Low Priority (Priority > 2)  -> Managed via FCFS
    """
    processes = []
    for i, row in df_input.iterrows():
        processes.append({
            "Process ID": row["Process ID"],
            "Arrival Time": int(row["Arrival Time"]),
            "Burst Time": int(row["Burst Time"]),
            "Priority": int(row["Priority"]),
            "Remaining Burst": int(row["Burst Time"]),
            "Completion Time": 0
        })

    gantt_log = []
    current_time = 0
    completed_count = 0
    total_processes = len(processes)

    # Structural Sub-Queues
    queue_1_rr = []   # High Priority Foreground
    queue_2_fcfs = []  # Low Priority Background

    visited = [False] * total_processes

    def update_sub_queues(c_time):
        for idx, p in enumerate(processes):
            if p["Arrival Time"] <= c_time and not visited[idx] and p["Remaining Burst"] > 0:
                if p["Priority"] <= 2:
                    queue_1_rr.append(p)   # Enqueue to High Priority
                else:
                    queue_2_fcfs.append(p)  # Enqueue to Low Priority
                visited[idx] = True

    while completed_count < total_processes:
        update_sub_queues(current_time)

        # 1. Check if High Priority Queue 1 has processes waiting
        if queue_1_rr:
            current_process = queue_1_rr.pop(0)
            exec_time = min(current_process["Remaining Burst"], rr_quantum)

            gantt_log.append((current_process["Process ID"], current_time, current_time + exec_time))
            current_time += exec_time
            current_process["Remaining Burst"] -= exec_time

            update_sub_queues(current_time)  # Check for new arrivals mid-run

            if current_process["Remaining Burst"] > 0:
                queue_1_rr.append(current_process)  # Return to back of RR queue
            else:
                current_process["Completion Time"] = current_time
                current_process["Turnaround Time"] = current_time - current_process["Arrival Time"]
                current_process["Waiting Time"] = current_process["Turnaround Time"] - current_process["Burst Time"]
                completed_count += 1

        # 2. If Queue 1 is empty, execute a single step of Queue 2 (FCFS)
        elif queue_2_fcfs:
            current_process = queue_2_fcfs.pop(0)

            # Because Queue 1 could preempt Queue 2 if a high priority item arrives,
            # we execute Queue 2 process for 1ms tick increments (Preemptive MLQ behavior)
            start_time = current_time

            # Run until a new high-priority process interrupts, or it finishes
            while current_process["Remaining Burst"] > 0:
                current_time += 1
                current_process["Remaining Burst"] -= 1
                update_sub_queues(current_time)

                # Preemption break check: if a high priority job lands in Queue 1, stop!
                if queue_1_rr:
                    break

            gantt_log.append((current_process["Process ID"], start_time, current_time))

            if current_process["Remaining Burst"] > 0:
                # Put back at the front of FCFS queue to resume later
                queue_2_fcfs.insert(0, current_process)
            else:
                current_process["Completion Time"] = current_time
                current_process["Turnaround Time"] = current_time - current_process["Arrival Time"]
                current_process["Waiting Time"] = current_process["Turnaround Time"] - current_process["Burst Time"]
                completed_count += 1

        # 3. CPU is Idle
        else:
            uncompleted = [p for p in processes if p["Remaining Burst"] > 0]
            if uncompleted:
                next_arrival = min(p["Arrival Time"] for p in uncompleted)
                gantt_log.append(("IDLE", current_time, next_arrival))
                current_time = next_arrival
            else:
                break

    # Compress adjacent fragments for clean plotting layout
    compressed_log = []
    if gantt_log:
        p_id, p_start, p_end = gantt_log[0]
        for i in range(1, len(gantt_log)):
            c_id, c_start, c_end = gantt_log[i]
            if c_id == p_id:
                p_end = c_end
            else:
                compressed_log.append((p_id, p_start, p_end))
                p_id, p_start, p_end = c_id, c_start, c_end
        compressed_log.append((p_id, p_start, p_end))

    df_metrics = pd.DataFrame(processes).drop(columns=["Remaining Burst"])
    return compressed_log, df_metrics.sort_values(by="Arrival Time").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Registry used by the GUI to look up engines by display name
# ---------------------------------------------------------------------------
# Each value is (function, needs_quantum) so the GUI knows whether to pass a quantum.
ALGORITHMS = {
    "FCFS":                       (simulate_fcfs, False),
    "SJF (Non-Preemptive)":       (simulate_sjf_non_preemptive, False),
    "SRTF (Preemptive SJF)":      (simulate_srtf, False),
    "Round Robin":                (simulate_round_robin, True),
    "Priority (Non-Preemptive)":  (simulate_priority_non_preemptive, False),
    "Priority (Preemptive)":      (simulate_priority_preemptive, False),
    "Multilevel Queue":           (simulate_multilevel_queue, True),
}


def run_algorithm(name, df_input, quantum=3):
    """Convenience dispatcher. Returns (gantt_log, df_metrics)."""
    func, needs_quantum = ALGORITHMS[name]
    if needs_quantum:
        return func(df_input, quantum)
    return func(df_input)
