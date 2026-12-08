# ORALAMP

ORALAMP is an AI-based oral cancer early screening support application: a responsive React frontend,
a Flask REST API, a MySQL database, and the Hybrid ConvNeXt-EfficientNetV2 Cross-Attention classifier
with an image acceptance gate.

ORALAMP supports screening. It does not diagnose cancer.

## Features

- Registration and sign-in with Flask sessions (Gmail address, 10-digit Indian mobile, password with letters and numbers)
- Five screens with bottom navigation on phones and a sidebar on larger screens: **Input, Prediction, History, Specialists, Profile**
- English, Hindi and Telugu, saved to the user's profile
- Seven guided intraoral views. Each one can be uploaded (JPG/PNG) or captured with the camera. The browser asks for camera permission only after the user presses *Start camera*.
- Required lesion-duration and risk-habit answers before submission
- Protection against duplicate submissions: one submission per user at a time, and a repeated request ID returns the existing result
- **Image acceptance gate.** If any view does not look like the training images, the whole submission is rejected and the views to retake are highlighted. No prediction is made.
- Per-view model flags and classifier scores, presented as screening support, not diagnoses
- Transparent screening priority:
  - **High:** any model flag, or a lesion reported for more than three weeks
  - **Elevated:** risk habits reported, without a high-priority indicator
  - **Routine:** otherwise
- History with PDF reports (ReportLab) and deletion. Users can access only their own reports and photos.
- Nearby specialists from your location. The list shows **only providers an administrator has verified**, with directions and call links.
- No fallback, mock or made-up predictions. If the trained model files are missing, the app says the model is unavailable.

## Project layout

```
backend/
  app.py                 Flask app (API + serves frontend/dist when built)
  config.py, db.py       settings and MySQL access (PyMySQL)
  manage.py              admin: add / list / hide verified specialists
  routes/                auth, screenings, specialists, system
  services/              validation + priority rule, PDF reports
  ml/
    inference.py         loads model + threshold + gate; screens 7 views
    similarity_gate.py   in-distribution check
    layers.py            CrossAttentionFusion (custom layer)
    train_hybrid_classifier.py
    weights/             put the four trained files here
  tests/test_api.py      API tests (pytest)
database/oralamp.sql     MySQL schema
frontend/                React + Vite
notebooks/oralcancer.ipynb   training notebook (same model and gate)
```

## Setup (Windows with WAMP)

1. Install **Node.js 20.19 or newer** and **Python 3.10–3.12**.
2. Start WAMP and MySQL. Import `database/oralamp.sql` in phpMyAdmin (or run `mysql -u root -p < database/oralamp.sql`).
3. Configure the backend:

   ```powershell
   cd backend
   copy .env.example .env
   python -c "import secrets; print(secrets.token_hex(32))"   # paste into SECRET_KEY in .env
   ```

   Set `DB_USER` and `DB_PASSWORD` in `.env` if your MySQL is not `root` with an empty password.

   For legacy WAMP installations running MySQL 5.0, use `database/oralamp_wamp_dev.sql` instead. It creates a separate `oralamp_dev` database and leaves any existing `oralamp` tables untouched. Set `DB_PORT=3306`, `DB_NAME=oralamp_dev`, and `DB_CHARSET=utf8` in `.env`, and use a database account with access only to `oralamp_dev`. This compatibility path is for local development only; MySQL 5.0 is unsupported and should not be exposed or used for production.

4. Install and run the backend:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python app.py
   ```

5. In another terminal, start the frontend:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

Open `http://localhost:5173`. Vite forwards `/api` requests to Flask on port 5000, so sign-in cookies work without extra setup.

For a single server, run `npm run build` in `frontend/`. Flask then serves the built app at `http://localhost:5000`.

## Public deployment (Railway)

The production image serves the built React app and Flask API from one HTTPS origin, so the existing UI, session cookies, API routes, and language settings work without a separate frontend host. Railway is configured to build the root `Dockerfile`, run the idempotent schema bootstrap, and health-check `/api/health`.

1. Create a GitHub repository and push this project. Install Git LFS before adding files: `git lfs install`. The `.gitattributes` file stores the 418 MB classifier and its reference array in LFS; use `git add -f backend/ml/weights/hybrid_convnext_effv2_attention_BEST.keras backend/ml/weights/hybrid_convnext_effv2_attention_gate_reference.npy` to include them. The small threshold and gate JSON files are not ignored. The candidate weights, local `.env`, uploads, WAMP data, and notebook datasets must not be published.
2. In Railway, create a project from that GitHub repository and add a MySQL service. The Docker build fetches the two large model files from the public GitHub LFS media endpoint when the source context contains pointer files, and verifies their exact sizes and SHA-256 hashes before continuing.
3. Add a persistent volume to the web service mounted at `/data` so uploaded photos survive deploys and restarts.
4. Configure the web service variables using the MySQL service's private connection details:

   ```text
   DB_HOST=${{MySQL.MYSQLHOST}}
   DB_PORT=${{MySQL.MYSQLPORT}}
   DB_USER=${{MySQL.MYSQLUSER}}
   DB_PASSWORD=${{MySQL.MYSQLPASSWORD}}
   DB_NAME=${{MySQL.MYSQLDATABASE}}
   DB_CHARSET=utf8mb4
   SECRET_KEY=<a newly generated random secret>
   SESSION_COOKIE_SECURE=true
   TRUST_PROXY=true
   UPLOAD_DIR=/data/uploads
   ```

   Generate the secret locally with `python -c "import secrets; print(secrets.token_hex(32))"` and enter it as a Railway secret; never commit it. The startup command creates missing app tables in the provisioned database. Railway assigns the public HTTPS domain and `PORT`.
5. Before sharing the URL, confirm the deploy health check passes, `/api/model/status` reports the classifier available, registration and sign-in work, and uploads persist after a restart. Choose a service plan with enough memory for TensorFlow and the 109-million-parameter model; the inference worker is limited to one process to avoid loading duplicate model copies.

The model archive is large, so verify your Git LFS storage and hosting build limits before publishing. Railway account setup, resource billing, GitHub authorization, and issuing the public domain require access to your accounts and cannot be performed from this local workspace. MySQL 5.0/WAMP is for local development only and must not be used by the public deployment.

## Model files

Inference stays disabled until all four files are in `backend/ml/weights/`:

| File | Purpose |
| --- | --- |
| `hybrid_convnext_effv2_attention_BEST.keras` | Trained hybrid classifier |
| `hybrid_convnext_effv2_attention_threshold.json` | Classifier threshold chosen on validation data, plus class mapping (`Cancer=1`) |
| `hybrid_convnext_effv2_attention_gate_reference.npy` | Reference embeddings for the acceptance gate |
| `hybrid_convnext_effv2_attention_gate.json` | Gate threshold and calibration report |

To produce them, use either of these:

- **Notebook:** run `notebooks/oralcancer.ipynb` and copy the four files from its run's `checkpoints` folder.
- **Command line:** put the labelled dataset in `notebooks/dataset/` with `Cancer` and `Non-Cancer` folders, then run:

  ```sh
  cd backend
  python -m ml.train_hybrid_classifier --dataset ../notebooks/dataset
  ```

The backend refuses to load a checkpoint unless it is the ConvNeXtBase + EfficientNetV2-S model (`Hybrid_ConvNeXt_EfficientNetV2_Attention`) with matching threshold and gate files. Delete older checkpoints that were saved under this name but contain the MobileNetV2 + EfficientNetB0 model (about 8.5M parameters).

You can override the file locations with `HYBRID_MODEL_CHECKPOINT`, `HYBRID_MODEL_THRESHOLD_FILE` and `HYBRID_GATE_CONFIG`. Check whether the model is ready at `GET /api/model/status`.

Keep the notebook and backend aligned: 224×224 RGB, `resize_with_pad` (bilinear, antialias), pixel range 0–255, `Cancer=1` / `Non-Cancer=0`.

### How the acceptance gate works

Each view is compared with the training and validation images. The comparison uses the hybrid model's own backbone features (`convnext_gap` + `effv2_gap`) and cosine similarity.

The threshold is set so that about 5% of valid seven-view submissions are wrongly rejected, which is about 0.73% per image. The notebook reports how many held-out test images pass and how many unrelated images are rejected.

The gate is approximate. It reduces predictions on unsuitable images but does not eliminate them.

## Adding verified specialists

The Specialists screen shows only rows marked as verified. Before adding a provider, check them against an official source, such as the State Dental Council register, the NMC register, or the hospital's website:

```sh
cd backend
python manage.py add-specialist --name "Dr. ..." --specialty "Oral Medicine and Radiology" \
  --facility "..." --address "..." --city "..." --phone "..." --lat 16.5062 --lng 80.6480 \
  --source "State Dental Council reg. no. ..."
python manage.py list-specialists
python manage.py unverify-specialist 3
```

When no verified provider is within 50 km, the app offers a Google Maps search instead.

## Tests

```sh
cd backend
pip install pytest
python -m pytest tests -q
```

The tests use an in-memory SQLite stand-in for MySQL and a scripted engine in place of TensorFlow. Both exist only in the tests; the app itself has no substitute model.

## Security notes

- Passwords are hashed with Werkzeug. Session cookies are HttpOnly with SameSite=Lax. Set `SESSION_COOKIE_SECURE=true` behind HTTPS.
- Every request that changes data must include the `X-Requested-With: ORALAMP` header, and its origin is checked.
- Uploads are checked by file signature and must open with Pillow. Limits: 8 MB per photo, 200×200 minimum size.
- Photos are stored under `backend/uploads/<user>/<screening>/` and served only to their owner.
- Sign-in attempts are throttled (5 failures per 10 minutes per email, kept in memory).

## Limitations

- PDF reports are in English. The app interface is in English, Hindi and Telugu.
- The priority rule is transparent but not a validated risk score. Classifier scores are not probabilities of malignancy.
- A model trained on a few hundred images needs independent clinical validation before any real-world use.
