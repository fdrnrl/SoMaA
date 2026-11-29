-- 007: живой экран считает только действующие аномалии.
--
-- В 005 mart.live.anomalies_by_rule считал все строки analytics.anomalies. Аномалия
-- хранится один раз и не удаляется (FR-13), поэтому счетчик на экране включал и те,
-- которые последний расчет уже не подтвердил: число только росло. Теперь считаются
-- строки mart.anomalies с is_active — подтвержденные последним завершенным расчетом
-- своего экзамена (006). Столбцы витрины не меняются.

CREATE OR REPLACE VIEW mart.live AS
SELECT l.exam_type, l.in_progress, l.finished, l.annulled, l.absent, l.generated_at,
       (SELECT max(g.finished_at) FROM ops.load_log g
         WHERE g.platform = l.exam_type AND g.status IN ('ok', 'partial')) AS last_successful_load_at,
       coalesce((SELECT jsonb_object_agg(a.rule, a.anomalies)
                   FROM (SELECT rule, count(*) AS anomalies FROM mart.anomalies
                          WHERE exam_type = l.exam_type AND is_active
                          GROUP BY rule) a),
                '{}'::jsonb) AS anomalies_by_rule
FROM core.live_status l;
