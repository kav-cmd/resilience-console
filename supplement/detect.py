#!/usr/bin/env python3
"""Evaluate three simple anomaly detectors on HAI 21.03 (https://github.com/icsdataset/hai).
Usage: python3 detect.py <path to hai-21.03>
Models are fitted on train1+train2, thresholds are set on train3 (all attack-free).
Test labels are used only for scoring. Writes detect_results.json."""
import sys, json, numpy as np, pandas as pd
from sklearn.decomposition import PCA

D = sys.argv[1]
STEP, WIN = 5, 30          # fit on every 5th row; trailing 30 s mean of scores
Q = 0.999                  # alarm threshold: quantile of train3 scores
LABELS = ["attack", "attack_P1", "attack_P2", "attack_P3"]

def load(n):
    return pd.read_csv(f"{D}/{n}.csv.gz")

train = pd.concat([load("train1"), load("train2")])
cols = [c for c in train.columns if c not in LABELS + ["time"]]
mu, sd = train[cols].mean(), train[cols].std()
cols = [c for c in cols if sd[c] > 1e-6]            # drop constant tags
mu, sd = mu[cols].values, sd[cols].values
proc = np.array([c.split("_")[0] for c in cols])

def z(df):
    return np.clip((df[cols].values - mu) / sd, -10, 10)

X = z(train)[::STEP]
# 1) range check: distance outside the training min-max envelope
lo, hi = X.min(0), X.max(0)
# 2) PCA reconstruction residual (99 % variance)
pca = PCA(n_components=0.99, svd_solver="full").fit(X)
# 3) consistency model: ridge regression of each tag on all other tags
G = X.T @ X + 1.0 * len(X) * 1e-3 * np.eye(X.shape[1])
P = np.linalg.inv(G)
B = -P / np.diag(P)[None, :]
np.fill_diagonal(B, 0)
rsd = np.maximum((X - X @ B).std(0), 0.05)

def residuals(Z):
    return {
        "Range check": np.maximum(Z - hi, 0) + np.maximum(lo - Z, 0),
        "PCA residual": np.abs(Z - pca.inverse_transform(pca.transform(Z))),
        "Consistency model": np.abs(Z - Z @ B) / rsd,
    }

def score(R):
    s = np.sqrt((R ** 2).mean(1))
    return pd.Series(s).rolling(WIN, min_periods=1).mean().values   # causal

thr = {k: float(np.quantile(score(R), Q)) for k, R in residuals(z(load("train3"))).items()}

acc = {k: dict(tp=0, fp=0, fn=0, events=0, hit=0, delays=[], false_ep=0, normal_s=0,
               loc_ok=0, loc_n=0) for k in thr}
for i in range(1, 6):
    df = load(f"test{i}")
    y = df["attack"].values.astype(bool)
    ylab = df[LABELS[1:]].values
    edges = np.diff(np.r_[0, y.astype(int), 0])
    events = list(zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)))
    for k, R in residuals(z(df)).items():
        a = score(R) > thr[k]
        m = acc[k]
        m["tp"] += int((a & y).sum()); m["fp"] += int((a & ~y).sum()); m["fn"] += int((~a & y).sum())
        # false-alarm episodes: alarm runs that never touch an attack (+60 s tail)
        near = y.copy()
        for s, e in events:
            near[s:e + 60] = True
        ae = np.diff(np.r_[0, a.astype(int), 0])
        for s, e in zip(np.flatnonzero(ae == 1), np.flatnonzero(ae == -1)):
            m["false_ep"] += int(not near[s:e].any())
        m["normal_s"] += int((~near).sum())
        for s, e in events:
            m["events"] += 1
            # detected only if an alarm STARTS or is present within the attack
            idx = np.flatnonzero(a[s:e])
            if idx.size:
                m["hit"] += 1; m["delays"].append(int(idx[0]))
                t = s + idx[0]
                truth = {f"P{j+1}" for j in range(3) if ylab[s:e, j].any()}
                if truth:
                    top = int(np.argmax(R[max(s, t - WIN + 1):t + 1].mean(0)))
                    m["loc_n"] += 1; m["loc_ok"] += int(proc[top] in truth)

def wilson(k, n, z_=1.96):
    p = k / n; d = 1 + z_**2 / n
    c = (p + z_**2 / (2 * n)) / d
    h = z_ * np.sqrt(p * (1 - p) / n + z_**2 / (4 * n * n)) / d
    return [float(c - h), float(c + h)]

out = {"n_tags": len(cols), "window_s": WIN, "quantile": Q, "detectors": {}}
for k, m in acc.items():
    pr = m["tp"] / max(m["tp"] + m["fp"], 1); rc = m["tp"] / (m["tp"] + m["fn"])
    out["detectors"][k] = dict(
        precision=pr, recall=rc, f1=2 * pr * rc / max(pr + rc, 1e-9),
        events=m["events"], detected=m["hit"], event_recall=m["hit"] / m["events"],
        event_ci=wilson(m["hit"], m["events"]),
        median_delay_s=float(np.median(m["delays"])) if m["delays"] else None,
        false_per_hour=m["false_ep"] / (m["normal_s"] / 3600),
        localised=m["loc_ok"], localisable=m["loc_n"])
json.dump(out, open("detect_results.json", "w"), indent=1)
print(json.dumps(out, indent=1))
