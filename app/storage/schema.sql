PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS capture_profile (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  params_json TEXT NOT NULL,       -- exposure, gain, LED, focus, resolution, ROI
  params_sha256 TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calibration_session (  -- a calibration being built
  id INTEGER PRIMARY KEY,
  profile_id INTEGER NOT NULL REFERENCES capture_profile(id),
  reagent_batch TEXT NOT NULL,
  operator TEXT,
  created_at TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open','activated','abandoned')),
  calibration_id INTEGER REFERENCES calibration(id)
);

CREATE TABLE IF NOT EXISTS calibration (
  id INTEGER PRIMARY KEY,
  profile_id INTEGER NOT NULL REFERENCES capture_profile(id),
  session_id INTEGER REFERENCES calibration_session(id),
  reagent_batch TEXT NOT NULL,
  channel TEXT NOT NULL CHECK (channel IN ('R','G','B')),
  slope REAL NOT NULL, intercept REAL NOT NULL, r2 REAL NOT NULL,
  s_yx REAL NOT NULL, sd_blank REAL NOT NULL,
  n INTEGER NOT NULL, x_mean REAL NOT NULL, sxx REAL NOT NULL,
  x_min REAL NOT NULL, x_max REAL NOT NULL,
  ref_r REAL NOT NULL, ref_g REAL NOT NULL, ref_b REAL NOT NULL,  -- reference ROI
  basis_factor REAL NOT NULL DEFAULT 1.0,
  operator TEXT, created_at TEXT NOT NULL,
  is_active INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_calibration
  ON calibration(is_active) WHERE is_active = 1;

CREATE TABLE IF NOT EXISTS run (   -- one cuvette: sample, standard or blank
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL CHECK (kind IN ('sample','standard','blank')),
  label TEXT NOT NULL,
  operator TEXT,
  std_conc_mM REAL,                -- standards only, concentration of the 1 mL added
  dilution REAL NOT NULL DEFAULT 1.0 CHECK (dilution >= 1),
  calibration_id INTEGER REFERENCES calibration(id),
  session_id INTEGER REFERENCES calibration_session(id),
  profile_id INTEGER REFERENCES capture_profile(id),
  repeat_of INTEGER REFERENCES run(id),
  created_at TEXT NOT NULL,
  prereaction_start TEXT, incubation_start TEXT, captured_at TEXT,
  timing_skipped INTEGER NOT NULL DEFAULT 0,
  curve_mM REAL, sample_mM REAL, u_mM REAL,
  status TEXT, qc_json TEXT, note TEXT,
  excluded_reason TEXT,            -- standards left out of the fit, kept for the record
  app_version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS run_open ON run(status, kind);

CREATE TABLE IF NOT EXISTS capture (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL REFERENCES run(id),
  seq INTEGER NOT NULL,
  replicate INTEGER NOT NULL DEFAULT 1,
  r REAL NOT NULL, g REAL NOT NULL, b REAL NOT NULL,
  sd_r REAL, sd_g REAL, sd_b REAL,
  ref_r REAL, ref_g REAL, ref_b REAL,
  exposure_us INTEGER, analogue_gain REAL,
  image_path TEXT,
  UNIQUE (run_id, seq)
);

CREATE TABLE IF NOT EXISTS setting (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
