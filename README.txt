WATER ML PROJECT - Groundwater Level Prediction (website + Python server)

RUN LOCALLY (Windows, in this folder):
    py server.py
    then open http://localhost:8000
(The site also works without the server: double-click index.html and data is kept in the browser only.)

USE
1. Open the site. It starts empty: go to Upload Data, choose a CSV or text-based PDF table, check the preview, click "Use this data & train models".
2. Needed columns: depth + year + month (or one date column).
   Optional: district, state, rainfall, temperature, latitude, longitude.
3. Districts and states in the Districts & Map tab come from your file. Add latitude/longitude columns for a geographic map.
4. Your dataset, thresholds and prediction history are stored by the server in a SQLite database (storage/groundwater.db) under a private random session ID linked to your browser.
   "Remove data" on the Upload page deletes the dataset. There are no logins: anyone with your session ID could read it.

DEPLOY ONLINE (needs only Python, no pip packages)
Render.com (easy):  push this folder to a GitHub repo -> Render -> New Web Service -> pick the repo ->
    Runtime Python, Build Command: pip install -r requirements.txt, Start Command: python server.py
    (render.yaml is included). Free plan storage is NOT permanent; add a Disk and set DATA_DIR to keep data.
Railway / Fly.io / any Docker host: a Dockerfile is included (set a volume mounted at /data).
Any host with Python: run  python server.py  (reads PORT and DATA_DIR environment variables; MAX_MB limits uploads, default 40).
Static-only hosts (Netlify, GitHub Pages): upload index.html, css, js. It then runs in browser-storage mode.

PRETRAINED MODEL (new)
- The site now has a "Pretrained model" page that works with NO upload. It predicts two things:
    1. Depth to water (metres)                              - Gradient Boosting Regressor
    2. Risk status (Normal/Warning/Critical) + probabilities - Gradient Boosting Classifier
  Inputs: district (or latitude/longitude), month, rainfall, temperature, previous month depth.
- IMPORTANT: the bundled model is a DEMO trained on SYNTHETIC data (no real dataset was supplied). The page says so.
- To make it a REAL model, train it on your own CSV (needs Python + packages, one time, on your PC):
      pip install -r requirements-train.txt
      python train_model.py --csv yourdata.csv            (optional: --warn 10 --crit 14)
  This rewrites model/pretrained_model.json and js/pretrained_model.js. Refresh the site; nothing else to change.
  Your CSV needs District, Year, Month, Depth (+ optional Rainfall, Temperature, Latitude, Longitude), consecutive months per district.
- model/reference_check.json holds scikit-learn outputs; the browser version was verified to match them (diff < 1e-6).

DATABASE
- Online: Supabase (Postgres). Set env SUPABASE_URL and SUPABASE_SERVICE_KEY and run supabase_setup.sql once in Supabase.
- Local fallback: if those variables are not set, a SQLite file (storage/groundwater.db) is used. No extra packages needed.
- Health check: /api/health shows which database is active.  Full GitHub + deploy steps: see DEPLOY.txt
