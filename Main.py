from Instance_builder import build_instance, save_to_excel, populate_sets, build_compatibility, build_overlaps
from Model import build_model
import pandas as pd

#Model parameters to set and possibly change if needed/wanted
Case = "paper_case_manuel_instance_fixed" # "test_case" or "paper_case_manuel"
WINDOW_MIN = 90   #Length of each rolling-horizon window in minutes 

def solve_rolling_horizon(all_flights, gates, case, seed, window_min, max_windows=None,
                          weights=None, save_results=True, write_lp=True, verbose=True):
    """Solve the day window by window.

    weights      : (C1, C2, C3) or None for the defaults in Variables.py.
    save_results : write gate_assignment_results.xlsx (set False for sensitivity runs).
    Returns a dict: status ("ok" or "failed: ..."), assignments (list of rows), windows (list of
    per-window breakdown dicts) and totals (summed breakdown). A failed window no longer raises:
    the partial results are returned so the caller decides what to do.
    """
    if not all_flights:
        print("No flights to schedule; nothing to do.")
        return {"status": "ok", "assignments": [], "windows": [], "totals": {}}
    if window_min <= 0:
        raise ValueError(f"window_min must be positive, got {window_min}")
    all_flights = sorted(all_flights, key=lambda f: f.arrival_time)
    flight_by_id = {f.flight_id: f for f in all_flights}

    t_start = all_flights[0].arrival_time
    t_end   = max(f.departure_time for f in all_flights)   #horizon ends at the last departure, not the last arrival

    carried_pins = {}   #flight_id -> gate_id, occupants held from earlier windows
    results = []        #one row per flight for the whole day
    window_count = 0
    window_rows = []   #one breakdown dict per solved window
    status = "ok"

    lo = t_start
    while lo <= t_end:
        if max_windows is not None and window_count >= max_windows:
            break
        hi = lo + window_min

        #Drop pins of flights that already departed (covers empty windows too).
        carried_pins = {fid: h for fid, h in carried_pins.items()
                        if flight_by_id[fid].departure_time > lo}
        #Flights arriving in this window, plus carried-over occupants still parked.
        window_flights = [f for f in all_flights if lo <= f.arrival_time < hi]
        carried_flights = [flight_by_id[fid] for fid in carried_pins]
        sub_flights = carried_flights + window_flights

        #print hi and low hour in hour:minute format
        hi_hour = hi // 60
        hi_minute = hi % 60
        lo_hour = lo // 60
        lo_minute = lo % 60
        if window_flights:
            window_count += 1
            print(f"\n=== Window {lo_hour}:{lo_minute:02d}-{hi_hour}:{hi_minute:02d} min: {len(window_flights)} new + {len(carried_flights)} carried flights ===")

            #Build the sub-instance for this window and solve it.
            sub_instance = {
                "case_name": case, "seed": seed,
                "flights": sub_flights, "gates": gates,
                "compat": build_compatibility(sub_flights, gates),
                "overlaps": build_overlaps(sub_flights),
            }
            sets = populate_sets(sub_instance)
            m, assignments, window_obj, breakdown = build_model(sets, pinned=carried_pins, weights=weights, write_lp=write_lp, verbose=verbose)

            label = f"{lo_hour}:{lo_minute:02d}-{hi_hour}:{hi_minute:02d}"

            #No solution in this window: stop this run, keep what we have.
            if m.SolCount == 0:
                status = f"failed: window {label} produced no solution (Gurobi status {m.Status})"
                print(f"ERROR: {status}. Stopping this run with {len(results)} flights assigned.")
                break

            #Objective counting each flight only in the window it was first assigned.
            window_rows.append({"window": label, "new_flights": len(window_flights),
                                "carried_flights": len(carried_flights), **breakdown})

            #Record the flights newly decided in this window (carried ones were already recorded in the window where they first arrived).
            for f in window_flights:
                if f.flight_id in assignments:
                    results.append({"flight_id": f.flight_id, "gate_id": assignments[f.flight_id]})

            #Carry forward every flight still parked at the window end.
            carried_pins = {fid: assignments[fid] for fid in assignments
                            if flight_by_id[fid].departure_time > hi}

        lo = hi

    if save_results:
        pd.DataFrame(results).to_excel("gate_assignment_results.xlsx", index=False)
    print(f"\nRolling horizon done ({status}): {len(results)} flights assigned across {len(window_rows)} window(s).")

    totals = {k: sum(r[k] for r in window_rows)
              for k in ("taxi_raw", "robust_raw", "remote_raw", "taxi_weighted", "robust_weighted", "remote_weighted", "total")}
    print("\n=== Final objective values ===")
    for r in window_rows:
        print(f"   Window {r['window']}: {r['total']:.2f}")
    print(f"   Total objective across {len(window_rows)} window(s): {totals['total']:.2f}")
    return {"status": status, "assignments": results, "windows": window_rows, "totals": totals}

if __name__ == "__main__":   #only run when executed directly, not when imported (e.g. by Sensitivity.py)
    #See what instance to use
    if Case == "test_case":
        instance = build_instance("test_case", seed=1)
    elif Case == "paper_case_manuel":
        instance = build_instance("paper_case_manuel", seed=1)
    elif Case in ("paper_case_manuel_fixed", "paper_case_manuel_instance_fixed"):
        instance = build_instance(Case, seed=1)
    elif Case ==  "paper_case_manuel_instance_updated":
        instance = build_instance("paper_case_manuel_instance_updated", seed=1)

    #Populate sets from instances
    flights = instance["flights"]
    gates = instance["gates"]

    #Save the instance data to an Excel file
    if Case not in ("paper_case_manuel_fixed", "paper_case_manuel_instance_fixed"): #Don't overwrite the fixed instance, which is used for testing
        save_to_excel(flights, gates, filename=f"{Case}_instance.xlsx")

    #Run the model with rolling horizon over WINDOW_MIN-minute windows.
    result = solve_rolling_horizon(flights, gates, Case, instance["seed"], WINDOW_MIN)
    if result["status"] != "ok":
        raise SystemExit(f"ERROR: {result['status']}. Partial results were saved to gate_assignment_results.xlsx.")