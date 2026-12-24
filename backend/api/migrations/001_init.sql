-- App state: inbox, notes, feedback, probes and jobs
CREATE TABLE inbox_status (
  item_id     TEXT PRIMARY KEY,
  status      TEXT NOT NULL CHECK (status IN ('new','investigating','confirmed_known','candidate_new','artefact')),
  note        TEXT CHECK (note IS NULL OR length(note) <= 2000),
  updated_by  TEXT,
  updated_at  TEXT NOT NULL
);
CREATE TABLE manual_items (
  item_id TEXT PRIMARY KEY, title TEXT NOT NULL, note TEXT, obs_ids TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  obs_id TEXT NOT NULL, action TEXT NOT NULL CHECK (action IN ('confirm','relabel','noise')),
  species_key TEXT, created_at TEXT NOT NULL, used_in_retrain TEXT
);
CREATE TABLE probes (
  probe_id TEXT PRIMARY KEY, name TEXT NOT NULL, positives TEXT NOT NULL, negatives TEXT NOT NULL,
  threshold REAL, val_auc REAL, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE probe_detections (
  probe_id TEXT NOT NULL REFERENCES probes(probe_id), obs_id TEXT NOT NULL, score REAL NOT NULL,
  PRIMARY KEY (probe_id, obs_id)
);
CREATE TABLE registered_classes (
  species_key TEXT PRIMARY KEY, probe_id TEXT NOT NULL REFERENCES probes(probe_id),
  display_name TEXT NOT NULL, registered_at TEXT NOT NULL
);
CREATE TABLE jobs (
  job_id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL, params TEXT NOT NULL,
  result_ref TEXT, error TEXT, created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT
);
CREATE TABLE job_events (
  job_id TEXT NOT NULL REFERENCES jobs(job_id), seq INTEGER NOT NULL, event TEXT NOT NULL,
  PRIMARY KEY (job_id, seq)
);
CREATE TABLE live_observations (
  obs_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE robustness_results (
  result_id TEXT PRIMARY KEY, obs_id TEXT NOT NULL, request TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL
);
