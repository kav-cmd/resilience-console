#!/usr/bin/env python3
"""Monte Carlo simulation for the Industry 5.0 CPS resilience paper.

All parameters are author assumptions, not plant measurements.
Run:  python3 simulate.py            (writes results.json and fig_*.png)
Requires numpy and matplotlib.
"""
import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SEED, RUNS = 2026, 2500
DT, T_END, ONSET = 0.05, 20.0, 3.0
T = np.arange(0, T_END + DT / 2, DT)
WINDOW = T >= ONSET

# name: (p_D, p_E, severity, is_attack)
EVENTS = {
    "DoS": (.85, .90, .80, True), "Spoofed cmd": (.90, .70, .85, True),
    "False data": (.78, .55, .90, True), "Ransomware": (.95, .90, .70, True),
    "AI attack": (.60, .35, .75, True), "Bearing fault": (.55, .80, .30, False),
    "Maint. burst": (.80, .60, .50, False),
}
SD, W = 0.08, (0.4, 0.3, 0.3)
HARD_FLOOR = 0.15            # output under hard isolation
UNCONTAINED_LEVEL = 0.1      # an uncontained attack drives output here ...
UNCONTAINED_RAMP = 3.0       # ... over this many units
CONTAIN_RAMP = 0.5           # time for a containment action to take effect
MANUAL = (8.0, 12.0)         # containment -> full restoration, same for P0 and P1
MANUAL_RAMP = 4.0
ENGINE_WAIT = 2.0            # engine holds at the floor before restoring
ESCALATE_AFTER = 2.5

BASE = dict(operator=True, explain=True, adapt=False, recover=False,
            escalate=False, avail=0.7, w=W, floor_blend=1.0, rate_mult=1.0)
POLICIES = {
    "P0": dict(BASE, operator=False, explain=False),
    "P1": dict(BASE),
    "P2": dict(BASE, adapt=True, recover=True, escalate=True),
}


def draw(event):
    """Common random numbers: every policy sees the same draws."""
    pd, pe, s, attack = EVENTS[event]
    rng = np.random.default_rng([SEED, list(EVENTS).index(event)])
    clip = lambda m: np.clip(rng.normal(m, SD, RUNS), 0, 1)
    d = dict(pD=clip(pd), pE=clip(pe), s=clip(s), attack=attack)
    for k in ("present", "confirm", "hold", "manual"):
        d[k] = rng.random(RUNS)
    return d


def one_run(d, i, c):
    """Return (output trace, exposure, isolated?)."""
    pD, s, attack = d["pD"][i], d["s"][i], d["attack"]
    pE = d["pE"][i] if c["explain"] else 0.0
    detected = pD > 0.5
    t_det = ONSET + 0.2 + 2.0 * (1 - pD)
    t_c, kind = None, None          # containment time and type

    if detected:
        if c.get("p0"):
            t_c, kind = t_det, "iso"
        else:
            w1, w2, w3 = c["w"]
            u = w1 * pD + w2 * (1 - pE) + w3 * s
            band = "safe" if u >= 0.65 else "iso" if u >= 0.45 else None
            if band:
                if c["operator"] and d["present"][i] < c["avail"]:
                    delay = 0.3 + 0.7 * d["confirm"][i] + (1 - pE)
                    held = (d["hold"][i] < 0.04 + 0.30 * (1 - pE)) if attack \
                        else (d["hold"][i] < pE)      # benign: dismissed
                    if not held:
                        t_c, kind = t_det + delay, band
                    elif attack and c["escalate"]:
                        t_c, kind = t_det + delay + ESCALATE_AFTER, "iso"
                else:
                    t_c = t_det + (0.5 if band == "safe" else 1.5)
                    kind = band

    if attack:
        ramp = np.clip((T - ONSET) / UNCONTAINED_RAMP, 0, 1)
        v = 1 - (1 - UNCONTAINED_LEVEL) * ramp
    else:
        v = np.ones_like(T)

    if t_c is not None and t_c < T_END:
        graceful = 1 - (0.3 + 0.4 * s) if kind == "safe" else 1 - (0.25 + 0.35 * s)
        floor = HARD_FLOOR
        if c["adapt"]:
            floor = HARD_FLOOR + c["floor_blend"] * (graceful - HARD_FLOOR)
        v_c = np.interp(t_c, T, v)
        after = T >= t_c
        down = v_c + (floor - v_c) * np.clip((T - t_c) / CONTAIN_RAMP, 0, 1)
        if c["recover"]:
            rate = (0.16 - 0.06 * s if kind == "safe" else 0.10) * c["rate_mult"]
            up = floor + rate * np.clip(T - t_c - ENGINE_WAIT, 0, None)
        else:
            dur = MANUAL[0] + (MANUAL[1] - MANUAL[0]) * d["manual"][i]
            up = floor + (1 - floor) * np.clip(
                (T - (t_c + dur - MANUAL_RAMP)) / MANUAL_RAMP, 0, 1)
        v = np.where(after, np.where(T < t_c + CONTAIN_RAMP, down,
                                     np.minimum(up, 1.0)), v)

    exposure = 0.0
    if attack:
        exposure = (t_c if t_c is not None and t_c < T_END else T_END) - ONSET
    return v, exposure, t_c is not None


def recovery_time(v):
    """One definition for every policy: time from onset until output is back
    at >= 0.9 for good; 0 if it never fell below 0.9; censored at window end."""
    low = np.flatnonzero((v < 0.9) & WINDOW)
    if low.size == 0:
        return 0.0
    return T[min(low[-1] + 1, len(T) - 1)] - ONSET


def simulate(c, runs=RUNS):
    out = {}
    for ev in EVENTS:
        d = draw(ev)
        ri, rec, exp, iso, trace = [], [], [], [], np.zeros_like(T)
        for i in range(runs):
            v, e, isolated = one_run(d, i, c)
            ri.append(v[WINDOW].mean()); rec.append(recovery_time(v))
            exp.append(e); iso.append(isolated); trace += v
        out[ev] = dict(ri=float(np.mean(ri)),
                       ci=float(1.96 * np.std(ri, ddof=1) / np.sqrt(runs)),
                       rec=float(np.mean(rec)), exp=float(np.mean(exp)),
                       iso=float(np.mean(iso)), trace=trace / runs,
                       attack=d["attack"])
    return out


def summary(r):
    a = [v for v in r.values() if v["attack"]]
    b = [v for v in r.values() if not v["attack"]]
    m = lambda g, k: float(np.mean([x[k] for x in g]))
    return dict(ri_attack=m(a, "ri"), ri_benign=m(b, "ri"), rec_attack=m(a, "rec"),
                exposure=m(a, "exp"), false_iso=m(b, "iso"),
                ri_all=m(list(r.values()), "ri"))


def main():
    cfg = {k: dict(v, p0=(k == "P0")) for k, v in POLICIES.items()}
    res = {k: simulate(c) for k, c in cfg.items()}
    p2 = cfg["P2"]
    ablations = {
        "Full architecture (P2)": p2,
        "No graceful degradation": dict(p2, adapt=False),
        "No recovery engine": dict(p2, recover=False),
        "No escalation": dict(p2, escalate=False),
        "No explanation layer": dict(p2, explain=False),
        "No operator": dict(p2, operator=False),
        "Operator always present": dict(p2, avail=1.0),
        "Detection-only urgency": dict(p2, w=(1, 0, 0)),
        "Severity-only urgency": dict(p2, w=(0, 0, 1)),
    }
    abl = {k: summary(simulate(c)) for k, c in ablations.items()}
    blends, mults = [0, .25, .5, .75, 1], [.25, .5, 1, 1.5, 2]
    base = summary(res["P0"])["ri_attack"]
    sens = [[summary(simulate(dict(p2, floor_blend=b, rate_mult=m), 600))["ri_attack"] - base
             for m in mults] for b in blends]
    avs, w3s = [0, .25, .5, .75, 1], [0, .15, .3, .45, .6]
    grid = [[summary(simulate(dict(p2, avail=a, w=(0.4 / 0.7 * (1 - w3),
             0.3 / 0.7 * (1 - w3), w3)), 600))["ri_all"] for w3 in w3s] for a in avs]

    out = dict(seed=SEED, runs=RUNS,
               policies={k: summary(r) for k, r in res.items()},
               events={k: {e: {x: v[x] for x in ("ri", "ci", "rec", "exp", "iso")}
                           for e, v in r.items()} for k, r in res.items()},
               ablation=abl,
               sensitivity_floor_rate=dict(floor_blend=blends, rate_mult=mults, gap_vs_P0=sens),
               sensitivity_operator_weight=dict(availability=avs, w3=w3s, ri_all=grid))
    json.dump(out, open("results.json", "w"), indent=1)
    figures(res, abl, blends, mults, np.array(sens))
    print(json.dumps({k: out[k] for k in ("policies", "ablation")}, indent=1))
    print(np.round(sens, 3)); print(np.round(grid, 3))
    for k in res:
        print(k, {e: (round(v["ri"], 2), round(v["ci"], 3), round(v["exp"], 2)) for e, v in res[k].items()})


def figures(res, abl, blends, mults, sens):
    plt.rcParams.update({"font.size": 9, "savefig.dpi": 300})
    col = {"P0": "#c0392b", "P1": "#e08a2c", "P2": "#2e8b57"}
    lab = {"P0": "P0 prevent-detect-isolate", "P1": "P1 detect and explain", "P2": "P2 full architecture"}
    fig, ax = plt.subplots(figsize=(3.5, 2.7))
    x = np.arange(len(EVENTS))
    for j, (k, r) in enumerate(res.items()):
        ax.bar(x + (j - 1) * .27, [v["ri"] for v in r.values()], .27,
               yerr=[v["ci"] for v in r.values()], color=col[k], label=lab[k])
    ax.set_xticks(x, list(EVENTS), rotation=30, ha="right"); ax.set_ylim(0, 1.3)
    ax.set_ylabel("Resilience index"); ax.legend(fontsize=7, loc="upper left")
    fig.tight_layout(); fig.savefig("fig_resilience.png"); plt.close(fig)

    fig, axs = plt.subplots(1, 2, figsize=(7, 2.4), sharey=True)
    for ax, ev in zip(axs, ["False data", "Spoofed cmd"]):
        for k in res:
            ax.plot(T, res[k][ev]["trace"], color=col[k], label=lab[k])
        ax.axvline(ONSET, ls="--", c="grey", lw=.8); ax.set_title(ev)
        ax.set_xlabel("Time (model units)"); ax.set_ylim(0, 1.05)
    axs[0].set_ylabel("Mean plant output"); axs[0].legend(fontsize=7)
    fig.tight_layout(); fig.savefig("fig_traces.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(3.5, 2.8))
    names = list(abl)[::-1]
    vals = [abl[n]["ri_attack"] for n in names]
    ax.barh(names, vals, color="#2b4c8c"); ax.set_xlim(0, 1)
    for i, v in enumerate(vals):
        ax.text(v + .01, i, f"{v:.3f}", va="center", fontsize=7)
    ax.set_xlabel("Mean resilience index, attacks"); ax.tick_params(axis="y", labelsize=7)
    fig.tight_layout(); fig.savefig("fig_ablation.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(3.5, 2.8))
    lim = np.abs(sens).max()
    ax.imshow(sens, origin="lower", cmap="RdYlGn", vmin=-lim, vmax=lim, aspect="auto")
    for i in range(len(blends)):
        for j in range(len(mults)):
            ax.text(j, i, f"{sens[i, j]:+.2f}", ha="center", va="center", fontsize=7)
    ax.set_xticks(range(len(mults)), mults); ax.set_yticks(range(len(blends)), blends)
    ax.set_xlabel("Engine restoration-rate multiplier")
    ax.set_ylabel("Graceful-floor strength (0 = hard isolation)")
    fig.tight_layout(); fig.savefig("fig_sensitivity.png"); plt.close(fig)


if __name__ == "__main__":
    main()
