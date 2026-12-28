"""
Sensitivity analysis is performed for the rolling horizon model. 
The objective weights C1, C2 and C3 are varied with a fixes window size, to see the effects on the outcome of the individual objective functions, 
and the overal objecive function. 

The results are saved in a csv file for further analysis. Where the individual objective values are stored for each of the prediction windows
The overal objective is also stored, for each prediction window, and the total objective for the entire rolling horizon.

Run = True -> Run the sensitivity analysis and save the results to a csv file
Plot = True -> Plot the results of the sensitivity analysis, using the csv file as input
"""

import itertools
import os
import traceback
import pandas as pd
from Main import solve_rolling_horizon, WINDOW_MIN
from Instance_builder import build_instance

Run = True
Plot = False   #Set True to plot after a run has produced the csv

#Sensitivity analysis parameters. Always a full grid (every combination of the three lists).
#For a one-at-a-time analysis, give the other two weights a single value, e.g. C2_values = [1].
C1_values = [0.5, 1, 2, 5, 10, 20, 50, 100] #Taxi time cost weight
C2_values = [1]                             #Robustness cost weight
C3_values = [1]                             #Remote gate cost weight

Case = "paper_case_manuel_instance_fixed" # "test_case" or "paper_case_manuel"
RESULTS_FILE = "sensitivity_analysis_results.csv"   #one row per run and window, plus a TOTAL row per run
ASSIGNMENTS_FILE = "sensitivity_assignments.csv"    #flight -> gate for every run

def append_csv(rows, filename):
    """Append rows to a csv (header only when the file is new) so nothing is lost if a later run crashes."""
    if rows:
        pd.DataFrame(rows).to_csv(filename, mode="a", header=not os.path.exists(filename), index=False)

#Run the sensitivity analysis and save the results to csv files
if Run:
    instance = build_instance(Case, seed=1)
    flights = instance["flights"]
    gates = instance["gates"]

    #Start fresh so results of different sweeps are not mixed.
    for f in (RESULTS_FILE, ASSIGNMENTS_FILE):
        if os.path.exists(f):
            os.remove(f)

    grid = list(itertools.product(C1_values, C2_values, C3_values))
    for n, (c1, c2, c3) in enumerate(grid, start=1):
        print(f"\n##### Sensitivity run {n}/{len(grid)}: C1={c1}, C2={c2}, C3={c3} #####")
        try:
            result = solve_rolling_horizon(flights, gates, Case, instance["seed"], WINDOW_MIN,
                                           weights=(c1, c2, c3), save_results=False,
                                           write_lp=False, verbose=False)
            status = result["status"]
        except Exception as e:   #one bad run must not kill the whole sweep
            traceback.print_exc()
            result = {"windows": [], "totals": {}, "assignments": []}
            status = f"error: {e}"

        def row(window, d):
            return {"C1": c1, "C2": c2, "C3": c3, "Window": window, "Status": status,
                    "New Flights": d.get("new_flights"), "Carried Flights": d.get("carried_flights"),
                    "Taxi Time Cost": d.get("taxi_weighted"), "Robustness Cost": d.get("robust_weighted"),
                    "Remote Gate Cost": d.get("remote_weighted"), "Total Objective": d.get("total"),
                    "Taxi Time Raw": d.get("taxi_raw"), "Robustness Raw": d.get("robust_raw"), "Remote Gate Raw": d.get("remote_raw"),
                    "MIP Gap": d.get("mip_gap"), "Runtime (s)": d.get("runtime")}

        rows = [row(w["window"], w) for w in result["windows"]]
        #TOTAL row: whole rolling horizon. Also written for failed runs (empty values) so the failure is on record.
        total = dict(result["totals"])
        total["new_flights"] = sum(w["new_flights"] for w in result["windows"]) if result["windows"] else None
        total["runtime"] = sum(w["runtime"] for w in result["windows"]) if result["windows"] else None
        rows.append(row("TOTAL", total))
        append_csv(rows, RESULTS_FILE)

        append_csv([{"C1": c1, "C2": c2, "C3": c3, "Status": status, **a} for a in result["assignments"]], ASSIGNMENTS_FILE)
        print(f"Run {n}/{len(grid)} finished ({status}); results appended to {RESULTS_FILE}")

#Plot
if Plot:
    import matplotlib.pyplot as plt
    import seaborn as sns

    #Load the results from the csv file
    results = pd.read_csv("sensitivity_analysis_results.csv")
    results = results[results["Window"] == "TOTAL"]   #one row per run (whole rolling horizon)

    #Plot the results
    sns.set(style="whitegrid")
    plt.figure(figsize=(12, 8))
    sns.lineplot(data=results, x="C1", y="Total Objective", marker="o", label="Total Objective")
    sns.lineplot(data=results, x="C1", y="Taxi Time Cost", marker="o", label="Taxi Time Cost")
    sns.lineplot(data=results, x="C1", y="Robustness Cost", marker="o", label="Robustness Cost")
    sns.lineplot(data=results, x="C1", y="Remote Gate Cost", marker="o", label="Remote Gate Cost")
    plt.title("Sensitivity Analysis of Objective Weights (C1)")
    plt.xlabel("Taxi Time Cost Weight (C1)")
    plt.ylabel("Objective Value")
    plt.legend()
    plt.xscale("log")
    plt.yscale("log")
    plt.grid(True)
    plt.savefig("sensitivity_analysis_plot.png")
    plt.show()