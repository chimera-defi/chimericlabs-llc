"""Display facts and the pins on each claim."""


def derive(data, need):
    n, passes = data["n"], data["passes"]
    total = n["tasks"]
    pct = lambda x, of=total: "%.1f" % (100 * x / of)
    need(passes[-1][-1] == n["after"], "round 4 last pass is the headline")
    need(passes[0][2] < passes[0][1], "the third pass of round 1 did not help")
    need(n["before"] < n["manual_at_once"] < n["manual_think"] < n["after"], "order of the headline chart")
    need(n["p_before"] == 0 and n["p_r2"] == 0, "no whole program solved at once before round 3")
    need(n["p_think_before"] < n["p_think_after"], "manual and thinking: after beats before")
    need(n["tools_original"] > n["tools_after"], "the original wins on dev tools")
    need(n["algo_tasks"] + n["feature_tasks"] == total, "task kinds add up")
    for key in ("grid_before", "grid_manual", "grid_after"):
        need(len(data[key]) == total, key + " has one mark per task")
    need(data["grid_before"].count("1") == n["before"], "before grid")
    need(data["grid_manual"].count("1") == n["manual_think"], "manual grid")
    need(data["grid_after"].count("1") == n["after"], "after grid")
    f = {k: "{:,}".format(v) for k, v in n.items()}
    for k in ("before", "manual_at_once", "manual_think", "after"):
        f["w_" + k] = pct(n[k])
    for k in ("p_before", "p_r2", "p_r3", "p_r4", "p_think_before", "p_think_after"):
        f["w_" + k] = pct(n[k], n["programs"])
    for k in ("tok_before", "tok_manual", "tok_after"):
        f["w_" + k] = pct(n[k], n["tok_manual"])
    f["times_fewer"] = str(round(n["tok_manual"] / n["tok_after"]))
    for i, p in enumerate(passes, 1):
        for j, v in enumerate(p, 1):
            f["r%d_p%d" % (i, j)] = str(v)
            f["w_r%d_p%d" % (i, j)] = pct(v)
    rl = data["rl"]
    need(set(rl or ()) >= {"solved", "of", "before", "control", "source"}, "rl needs solved, of, before, control and source")
    for k, v in (("before", rl["before"]), ("after", rl["solved"]), ("control", rl["control"])):
        f["rl_" + k] = str(v)
        f["w_rl_" + k] = pct(v, rl["of"])
    rlt = data["rlt"]
    for k in ("once", "think", "base_think", "ctrl_once", "ctrl_think"):
        f["rlt_" + k] = str(rlt[k])
        f["w_rlt_" + k] = pct(rlt[k], rlt["of"])
    o = data.get("others") or {}
    for k in ("manual_before", "manual_after", "tasks_of", "tasks_before", "tasks_after", "tasks_control",
              "new_of", "new_before", "new_after", "new_control", "fun_of", "fun_before", "fun_after", "fun_control",
              "py_of", "py_before", "py_after", "py_control", "think_of", "think_cut", "ctrl_of", "ctrl_cut",
              "rl_examples", "rl_updates", "rl_hours", "rl_step", "rl_of", "rlt_examples", "rlt_updates"):
        if k in o: f["o_" + k] = "{:,}".format(o[k]) if o[k] >= 1000 else str(o[k])
    for k in ("think_once", "think_think", "ctrl_once", "ctrl_think"):
        if k in o: f["o_" + k] = "{:,}".format(o[k])
    return f
