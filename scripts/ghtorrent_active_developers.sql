-- GHTorrent (BigQuery): developers with commits in 2018, for the ten test cities.
-- "commits" should reproduce the earlier spreadsheet (Berlin de: 1441875).
WITH per_author AS (
  SELECT author_id, COUNT(*) AS n
  FROM `ghtorrent-bq.ght.commits`
  WHERE created_at >= TIMESTAMP('2018-01-01') AND created_at < TIMESTAMP('2019-01-01')
  GROUP BY author_id
)
SELECT
  u.city,
  u.country_code,
  SUM(p.n) AS commits,
  COUNTIF(u.type = 'USR') AS developers_1plus,
  COUNTIF(u.type = 'USR' AND p.n >= 10) AS developers_10plus
FROM per_author AS p
JOIN `ghtorrent-bq.ght.users` AS u ON u.id = p.author_id
WHERE CONCAT(u.city, '|', u.country_code) IN (
  'London|gb', 'Berlin|de', 'Amsterdam|nl', 'Stockholm|se', 'Helsinki|fi',
  'Lagos|ng', 'Nairobi|ke', 'Jakarta|id', 'Buenos Aires|ar', 'Tallinn|ee')
GROUP BY u.city, u.country_code
ORDER BY developers_1plus DESC;
