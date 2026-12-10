-- Analytical queries over weather_observation (PostgreSQL).
-- Timestamps are interpreted in Australia/Melbourne for day boundaries.

-- 1. Daily min / max / average temperature per city, latest days first
SELECT
  city,
  (observed_at AT TIME ZONE 'Australia/Melbourne')::date AS day,
  MIN(temperature_c)           AS min_temp_c,
  MAX(temperature_c)           AS max_temp_c,
  ROUND(AVG(temperature_c), 1) AS avg_temp_c,
  COUNT(*)                     AS readings
FROM weather_observation
GROUP BY city, day
ORDER BY day DESC, city;

-- 2. 7-day rolling average of the daily mean temperature (window function)
WITH daily AS (
  SELECT
    city,
    (observed_at AT TIME ZONE 'Australia/Melbourne')::date AS day,
    AVG(temperature_c) AS avg_temp_c
  FROM weather_observation
  GROUP BY city, day
)
SELECT
  city,
  day,
  ROUND(avg_temp_c, 1) AS avg_temp_c,
  ROUND(AVG(avg_temp_c) OVER (
    PARTITION BY city
    ORDER BY day
    ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
  ), 1) AS rolling_7d_avg_c
FROM daily
ORDER BY city, day;

-- 3. The three hottest days per city (ranking with a window function)
WITH daily_max AS (
  SELECT
    city,
    (observed_at AT TIME ZONE 'Australia/Melbourne')::date AS day,
    MAX(temperature_c) AS max_temp_c
  FROM weather_observation
  GROUP BY city, day
),
ranked AS (
  SELECT *, RANK() OVER (PARTITION BY city ORDER BY max_temp_c DESC) AS hot_rank
  FROM daily_max
)
SELECT city, day, max_temp_c, hot_rank
FROM ranked
WHERE hot_rank <= 3
ORDER BY city, hot_rank, day;

-- 4. Most recent reading per city (uses the primary key index)
SELECT DISTINCT ON (city)
  city, observed_at, temperature_c, humidity_pct, wind_kmh
FROM weather_observation
ORDER BY city, observed_at DESC;
