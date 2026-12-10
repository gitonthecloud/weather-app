-- NOTE: keep columns in sync with COLUMNS in src/sync/sync.py
CREATE TABLE IF NOT EXISTS weather_observation (
  city          TEXT        NOT NULL,
  observed_at   TIMESTAMPTZ NOT NULL,
  humidity_pct  NUMERIC(5,2),
  temperature_c NUMERIC(5,2),
  wind_kmh      NUMERIC(6,2),
  PRIMARY KEY (city, observed_at)
);

CREATE INDEX IF NOT EXISTS idx_obs_time ON weather_observation (observed_at DESC);
