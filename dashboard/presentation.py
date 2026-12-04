"""Правила представления без Streamlit и без повторного расчета аналитики."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from dashboard.data import MSK

EXAM_NAMES = {"EGE": "ЕГЭ", "OGE": "ОГЭ", "VPR": "ВПР", "NIKO": "НИКО"}
RULE_NAMES = {"A1": "А1 · Аномальный результат школы",
              "A2": "А2 · Совпадение ответов", "A3": "А3 · События прокторинга"}


def run_covers_exam(run, exam):
    """None — старый источник без области расчета; пустая область не означает все экзамены."""
    if run is None:
        return None
    scope = run.get("scope")
    if isinstance(scope, list):
        return any(item.get("exam_type") == exam for item in scope)
    named_exam = run.get("params", {}).get("exam_type")
    return named_exam == exam if named_exam else None


def live_school_state(exam, run, schools, progress=None):
    """Число и пояснение без подмены неизвестной области или пустого входа нулем."""
    if schools and schools["error"]:
        return "—", "Не удалось получить результаты расчета школ."
    if run is None:
        return "—", "Расчет школ еще не выполнен."
    covered = run_covers_exam(run, exam)
    if covered is False:
        return "—", "Экзамен не входит в выбранный расчет."
    row = next((r for r in (schools or {}).get("rows", []) or []
                if r["exam_type"] == exam), None)
    if row and row.get("schools") is not None:
        count = row["schools"]
        evaluated = row.get("evaluated_schools", 0)
        if count > 0:
            return count, "Расчет завершен; показано число школ для дополнительной проверки."
        if evaluated > 0:
            return 0, f"Рассчитано школ: {evaluated}. Школ для дополнительной проверки нет."
    if covered is None:
        return "—", "Нет сведений об области или полноте выбранного расчета."
    if progress and progress.get("awaiting_results", 0) > 0 and not progress.get("finalized"):
        return "—", "Ожидаются окончательные результаты. Показателей школ в расчете пока нет."
    return "—", "В выбранном расчете нет показателей подходящих школ."


def live_rule_state(rule, rules, run, progress=None):
    """Нулевой результат правила отличается от отсутствия подтвержденного расчета."""
    if rules is None:
        return "—", "Нет сведений об аномалиях."
    value = rules.get(rule, 0)
    if value:
        return value, None
    if rule == "A1" and progress and not progress.get("finalized"):
        return "—", "А1: ожидаются окончательные результаты для сравнения школ."
    if run is None:
        return "—", "Нет подтвержденного завершенного расчета аномалий."
    return 0, None


def distribution_stats(rows):
    """Статистика участников по частотам; равномерный набор не имеет выраженной моды."""
    frequencies = defaultdict(int)
    for row in rows:
        count = row["participants"]
        if count < 0:
            raise ValueError("Частота балла не может быть отрицательной")
        if count:
            frequencies[row["primary_score"]] += count
    ranked = sorted(frequencies.items())
    total = sum(frequencies.values())
    if not total:
        return {"participants": 0, "mean": None, "median": None, "modes": []}
    middle = []
    for rank in ((total + 1) // 2, (total + 2) // 2):
        cumulative = 0
        for score, count in ranked:
            cumulative += count
            if cumulative >= rank:
                middle.append(score)
                break
    largest = max(frequencies.values())
    modes = [score for score, count in ranked if count == largest]
    if len(modes) == len(ranked) and len(ranked) > 1:
        modes = []
    return {
        "participants": total,
        "mean": sum(score * count for score, count in ranked) / total,
        "median": sum(middle) / 2,
        "modes": modes,
    }


def score_text(value):
    if value is None:
        return "—"
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def comparison_rows(rows):
    """Объединение предметов: средний процент, взвешенный числом участников."""
    groups = defaultdict(list)
    for row in rows:
        groups[(row["exam_type"], row["region_code"])].append(row)
    result = []
    for (exam, region), values in sorted(groups.items()):
        valid = [r for r in values if r["mean_pct"] is not None and r["participants"] > 0]
        count = sum(r["participants"] for r in valid)
        result.append({
            "exam_type": exam, "region_code": region,
            "region_name": values[0]["region_name"], "participants": count,
            "mean_pct": sum(r["mean_pct"] * r["participants"] for r in valid) / count
            if count else None,
        })
    return result


def variant_gaps(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["share_score"] is not None and row["participants"] > 0:
            key = (row["exam_type"], row["subject_code"], row["task_number"])
            groups[key].append(row)
    result = []
    for key, values in sorted(groups.items()):
        shares = [Decimal(str(r["share_score"])) for r in values]
        gap = max(shares) - min(shares)
        enough = len({r["variant_id"] for r in values}) >= 2
        result.append({
            "exam_type": key[0], "subject_code": key[1], "task_number": key[2],
            "gap_pp": float(gap * 100) if enough else None,
            "flagged": enough and gap > Decimal("0.15"),
        })
    return result


def time_text(value):
    if value is None:
        return "Нет сведений"
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.astimezone(MSK).strftime("%d.%m.%Y %H:%M:%S МСК")


STALE_SEC = 120  # NFR-01: от события на платформе до экрана — не более 120 с
# Адреса, которые загрузчик опрашивает реже раза в минуту (config/platforms.yaml,
# intervals_sec): для них задержка — интервал опроса плюс те же 120 с.
SLOW_ENDPOINTS = {
    "dictionaries/kim": 600, "dictionaries/scales": 600,
    "dictionaries/regions": 3600, "dictionaries/schools": 3600,
    "dictionaries/subjects": 3600,
}


def freshness_limit(endpoint):
    """Допустимая задержка адреса, секунды: факты и сводка — 120 с, справочники — дольше."""
    return SLOW_ENDPOINTS.get(endpoint, 0) + STALE_SEC


def is_stale(value, now, limit=STALE_SEC):
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return (now - value).total_seconds() > limit


def is_delayed(row, now):
    """Строка mart.data_freshness: задержка больше допустимой для ее адреса."""
    limit = freshness_limit(row["endpoint"])
    return bool((row["lag_sec"] is not None and row["lag_sec"] > limit)
                or is_stale(row["last_ok_at"], now, limit))


def operational_sources(rows):
    """Справочники опрашиваются по отдельному расписанию, не по порогу live 120 с."""
    return [row for row in rows if not row["endpoint"].startswith("dictionaries/")]


def anomaly_feed(state, rows, source):
    """Первое чтение — базовая линия; новым является только ранее не встречавшийся ID."""
    key = "_sma_seen_anomalies_" + source
    current = {r["anomaly_id"] for r in rows}
    previous = state.get(key)
    new = current - previous if previous is not None else set()
    state[key] = current | (previous or set())
    ordered = sorted(rows, key=lambda r: (r["detected_at"], r["anomaly_id"]), reverse=True)
    ordered.sort(key=lambda r: r["anomaly_id"] not in new)
    return [(row, row["anomaly_id"] in new) for row in ordered]
