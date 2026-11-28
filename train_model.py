"""Train the pretrained groundwater models and export them for the website.

Two predictions are made:
  1. DEPTH   - depth to water (metres)               (Gradient Boosting Regressor)
  2. STATUS  - Normal / Warning / Critical class      (Gradient Boosting Classifier)

Usage
  pip install -r requirements-train.txt
  python train_model.py                  # DEMO model, trained on synthetic data
  python train_model.py --csv mydata.csv # REAL model, trained on your CSV
  Optional: --warn 10 --crit 14   (depth thresholds in metres)

CSV columns (header names are matched loosely):
  District, Year, Month (1-12 or name), Depth   (required)
  Rainfall, Temperature, Latitude, Longitude, State (optional)

Output: model/pretrained_model.json and js/pretrained_model.js (the site loads the .js one).
"""
import argparse, json, math, os, sys
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor, GradientBoostingClassifier
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, accuracy_score

ROOT = os.path.dirname(os.path.abspath(__file__))
FEATS = ["Rainfall (mm)", "Temperature (C)", "Previous depth (m)", "Month (sin)", "Month (cos)", "Latitude", "Longitude"]
CLASSES = ["Normal", "Warning", "Critical"]
MON = ["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"]
RAINCLIM = [25,10,12,25,55,45,70,100,120,260,300,130]
TEMPCLIM = [26,27.5,29.5,32,33.5,32,31,30.5,30,28.5,27,26]
TN = {"Chengalpattu":(12.69,79.98),"Chennai":(13.08,80.27),"Coimbatore":(11.0,76.96),"Madurai":(9.92,78.12),"Tiruchirappalli":(10.8,78.69),"Salem":(11.66,78.15),"Tirunelveli":(8.73,77.7),"Thanjavur":(10.79,79.14),"Kanchipuram":(12.83,79.7),"Vellore":(12.92,79.13),"Tiruvallur":(13.14,79.91),"Erode":(11.34,77.72),"Tiruppur":(11.11,77.34),"Kanyakumari":(8.18,77.43),"Cuddalore":(11.75,79.77),"Villupuram":(11.94,79.49),"Dindigul":(10.37,77.98),"Thoothukudi":(8.76,78.13),"Ramanathapuram":(9.37,78.83),"Nagapattinam":(10.77,79.84),"Namakkal":(11.22,78.17),"Karur":(10.96,78.08),"Dharmapuri":(12.13,78.16),"Krishnagiri":(12.52,78.21),"Pudukkottai":(10.38,78.82),"Sivaganga":(9.85,78.48),"Virudhunagar":(9.59,77.96),"Theni":(10.01,77.48),"Tiruvannamalai":(12.23,79.07),"Ariyalur":(11.14,79.08),"Perambalur":(11.23,78.88),"Tenkasi":(8.96,77.31),"Ranipet":(12.93,79.33),"Tirupathur":(12.5,78.57),"Kallakurichi":(11.74,78.96),"Mayiladuthurai":(11.1,79.65),"Nilgiris":(11.41,76.7),"Tiruvarur":(10.77,79.64)}

def status_of(d, warn, crit):
    return np.where(d < warn, 0, np.where(d <= crit, 1, 2))

def synthetic(seed=7):
    """DEMO ONLY: invented data shaped like a monsoon-driven aquifer. Not real measurements."""
    r = np.random.default_rng(seed); rows = []
    for name, (la, lo) in TN.items():
        base = float(np.clip(r.normal(9.5, 3.8), 2.5, 22)); rs = r.uniform(.7, 1.3)
        toff = r.normal(0, .8) - (8 if name == "Nilgiris" else 0); trend = r.uniform(-.04, .22) / 12
        d = base
        for y in range(2005, 2025):
            for m in range(12):
                rain = max(0.0, RAINCLIM[m] * rs * r.lognormal(0, .45)); temp = TEMPCLIM[m] + toff + r.normal(0, .8)
                prev = d
                d = prev + .12 * (base - prev) - .45 * (rain - RAINCLIM[m]) / 100 - .5 * rain / 300 + .09 * (temp - 29) + trend * (y - 2005) * 0 + trend + r.normal(0, .25)
                d = float(np.clip(d, .5, 60))
                rows.append((name, y, m, rain, temp, prev, d, la, lo))
    return rows

def colmap(header):
    import re
    m = {}
    for i, c in enumerate(header):
        c = c.strip().lower()
        k = ("depth" if re.search(r"depth|water ?level|gwl|groundwater", c) else "rain" if re.search(r"rain|precip", c) else "temp" if "temp" in c
             else "lat" if re.match(r"lat", c) else "lon" if re.match(r"lon|lng", c) else "s" if re.search(r"state|province", c)
             else "d" if re.search(r"district|location|station|place|name", c) else "m" if re.search(r"month|^mon", c)
             else "y" if re.search(r"year|^yr", c) else None)
        if k and k not in m: m[k] = i
    return m

def from_csv(path):
    import csv
    with open(path, newline="", encoding="utf-8-sig") as f: t = list(csv.reader(f))
    m = colmap(t[0])
    for k in ("depth", "y", "m"):
        if k not in m: sys.exit("CSV needs depth, year and month columns. Found: " + ", ".join(t[0]))
    num = lambda s: float(s.replace(",", "")) if s.strip() not in ("", "NA", "nan") else float("nan")
    recs = {}
    for r in t[1:]:
        try:
            ms = r[m["m"]].strip(); mo = (MON.index(ms[:3].lower()) if ms[:1].isalpha() else int(float(ms)) - 1)
            y = int(float(r[m["y"]])); dep = num(r[m["depth"]])
        except (ValueError, IndexError): continue
        if not (0 <= mo < 12 and dep > 0): continue
        d = r[m["d"]].strip() if "d" in m else "Uploaded"
        g = lambda k: num(r[m[k]]) if k in m and m[k] < len(r) else float("nan")
        recs[(d, y, mo)] = (d, y, mo, g("rain"), g("temp"), dep, g("lat"), g("lon"))
    rows = []; byd = {}
    for k in sorted(recs, key=lambda k: (k[0], k[1], k[2])): byd.setdefault(k[0], []).append(recs[k])
    allrain = [v[3] for v in recs.values() if not math.isnan(v[3])]; alltemp = [v[4] for v in recs.values() if not math.isnan(v[4])]
    for d, L in byd.items():
        la = next((x[6] for x in L if not math.isnan(x[6])), TN.get(d, (float("nan"),) * 2)[0])
        lo = next((x[7] for x in L if not math.isnan(x[7])), TN.get(d, (float("nan"),) * 2)[1])
        for i in range(1, len(L)):
            _, y, mo, rain, temp, dep = L[i][:6]
            if math.isnan(rain): rain = RAINCLIM[mo]
            if math.isnan(temp): temp = TEMPCLIM[mo]
            rows.append((d, y, mo, rain, temp, L[i - 1][5], dep, la, lo))
    if not rows: sys.exit("No usable rows (need consecutive months per district).")
    las = [r[7] for r in rows if not math.isnan(r[7])]; los = [r[8] for r in rows if not math.isnan(r[8])]
    mla, mlo = (np.mean(las) if las else 0.0), (np.mean(los) if los else 0.0)
    if len(las) < len(rows): print("WARNING: some districts have no coordinates; using the dataset average.")
    return [(*r[:7], mla if math.isnan(r[7]) else r[7], mlo if math.isnan(r[8]) else r[8]) for r in rows]

def matrix(rows):
    a = np.array([[r[3], r[4], r[5], math.sin(2 * math.pi * r[2] / 12), math.cos(2 * math.pi * r[2] / 12), r[7], r[8]] for r in rows], float)
    return a, np.array([r[6] for r in rows], float), np.array([r[1] for r in rows])

def tree_json(t):
    s = t.tree_; v = s.value.reshape(len(s.value), -1)[:, 0]
    return {"f": s.feature.tolist(), "t": [round(float(x), 6) for x in s.threshold], "l": s.children_left.tolist(), "r": s.children_right.tolist(), "v": [round(float(x), 6) for x in v]}

def raw_sum(trees_cols, lr, X):
    """Sum of lr*leaf values, mirroring the JS evaluator, for computing the init offset."""
    out = np.zeros((len(X), len(trees_cols[0])))
    for stage in trees_cols:
        for k, t in enumerate(stage): out[:, k] += lr * t.predict(X)
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--csv"); ap.add_argument("--warn", type=float, default=10); ap.add_argument("--crit", type=float, default=14)
    ap.add_argument("--trees", type=int, default=120); a = ap.parse_args()
    demo = not a.csv; rows = synthetic() if demo else from_csv(a.csv)
    X, y, yrs = matrix(rows); cut = np.quantile(yrs, .75); tr = yrs < cut; te = ~tr
    if te.sum() < 5 or tr.sum() < 20: tr = np.arange(len(y)) % 4 != 0; te = ~tr
    st = status_of(y, a.warn, a.crit)
    reg = GradientBoostingRegressor(n_estimators=a.trees, max_depth=4, learning_rate=.08, subsample=.9, random_state=1).fit(X[tr], y[tr])
    clf = GradientBoostingClassifier(n_estimators=a.trees, max_depth=3, learning_rate=.1, subsample=.9, random_state=1).fit(X[tr], st[tr])
    p = reg.predict(X[te]); pc = clf.predict(X[te])
    metrics = {"mae": round(mean_absolute_error(y[te], p), 4), "rmse": round(math.sqrt(mean_squared_error(y[te], p)), 4), "r2": round(r2_score(y[te], p), 4),
               "accuracy": round(accuracy_score(st[te], pc), 4), "train_rows": int(tr.sum()), "test_rows": int(te.sum())}
    # classifier init offset (log-prior) = decision_function - tree contributions
    present = list(clf.classes_); K = len(present)
    stages = [[clf.estimators_[i][k] for k in range(clf.estimators_.shape[1])] for i in range(clf.estimators_.shape[0])]
    cinit = (clf.decision_function(X[:1]) - raw_sum(stages, clf.learning_rate, X[:1]))[0] if K > 2 else None
    if K == 2: sys.exit("Need all three statuses (Normal/Warning/Critical) in the data; adjust --warn/--crit.")
    if K < 3: sys.exit("Need all three statuses in the data; adjust --warn/--crit.")
    # sanity: scores must reproduce
    chk = raw_sum(stages, clf.learning_rate, X[:50]) + cinit
    assert np.allclose(chk, clf.decision_function(X[:50]), atol=1e-6)
    lo = X.min(0); hi = X.max(0)
    model = {"version": 1, "demo": demo, "source": "synthetic demo data (NOT real measurements)" if demo else os.path.basename(a.csv),
             "features": FEATS, "classes": [CLASSES[int(c)] for c in clf.classes_], "thresholds": {"warn": a.warn, "crit": a.crit},
             "metrics": metrics, "ranges": {"min": [round(float(v), 3) for v in lo], "max": [round(float(v), 3) for v in hi]},
             "districts": {n: list(c) for n, c in TN.items()} if demo else {},
             "depth": {"init": round(float(reg.init_.constant_.ravel()[0]), 6), "lr": reg.learning_rate, "trees": [tree_json(t[0]) for t in reg.estimators_]},
             "status": {"init": [round(float(v), 6) for v in cinit], "lr": clf.learning_rate, "trees": [[tree_json(t) for t in st_] for st_ in stages]}}
    os.makedirs(os.path.join(ROOT, "model"), exist_ok=True)
    js = json.dumps(model, separators=(",", ":"))
    open(os.path.join(ROOT, "model", "pretrained_model.json"), "w").write(js)
    open(os.path.join(ROOT, "js", "pretrained_model.js"), "w").write("const PRETRAINED=" + js + ";\n")
    # reference vectors so the JS evaluator can be verified against scikit-learn
    ref = [{"x": [float(v) for v in X[i]], "depth": float(reg.predict(X[i:i + 1])[0]), "proba": [float(v) for v in clf.predict_proba(X[i:i + 1])[0]]} for i in range(0, len(X), max(1, len(X) // 40))][:40]
    json.dump(ref, open(os.path.join(ROOT, "model", "reference_check.json"), "w"))
    print(("DEMO" if demo else "REAL") + " model saved.", metrics, "size KB:", round(len(js) / 1024))

if __name__ == "__main__": main()
