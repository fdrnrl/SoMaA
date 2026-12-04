"""Живой экран платформ, загрузок и ленты аномалий."""

from datetime import datetime

from dashboard import charts, data, ui
from dashboard.presentation import (
    EXAM_NAMES,
    RULE_NAMES,
    anomaly_feed,
    is_delayed,
    is_stale,
    live_rule_state,
    live_school_state,
    operational_sources,
    run_covers_exam,
    time_text,
)

from ._common import _begin, _chart_page, _choice, _plot, _read


def _status_read(call):
    try:
        return {"rows": call(), "error": None}
    except data.DataUnavailable as error:
        return {"rows": None, "error": str(error)}


def _live_read(reader, run_id):
    result = {"live": reader.live(), "freshness": reader.freshness(),
              "progress": _status_read(reader.live_progress),
              "runs": _status_read(reader.analysis_runs),
              "feed": _status_read(reader.anomalies),
              "schools": None, "run": None}
    runs = result["runs"]["rows"] or []
    selected = (runs[0] if runs else None) if run_id == "latest" else next(
        (run for run in runs if run["run_id"] == run_id), None)
    if selected:
        result["run"] = selected
        result["schools"] = _status_read(lambda: reader.school_counts(selected["run_id"]))
    return result


def _feed(st, mode, result):
    st.subheader("Лента аномалий")
    if result["error"]:
        st.info(result["error"])
        return
    feed = anomaly_feed(st.session_state, result["rows"], mode)
    if not feed:
        st.info("Сохраненных аномалий нет.")
        return
    for row, new in feed[:20]:
        text = ("НОВАЯ · " if new else "") + RULE_NAMES.get(row["rule"], row["rule"])
        text += " · " + row["exam_type"] + " · объект " + str(row["object_id"])
        text += " · " + time_text(row["detected_at"])
        (st.warning if new else st.info)(text)
    st.caption("Последние 20 записей; полный журнал — на странице «Аномалии». "
               "Новизна определяется по ID после первого чтения в текущем сеансе.")


def _live_body(st, service, mode):
    ui.require_user(st=st, service=service)
    before = st.session_state.get("live_run", "latest")
    result = _read(st, mode, ("live", before), lambda r: _live_read(r, before), provenance=True)
    if result is None:
        return
    runs = result["runs"]["rows"] or []
    lookup = {r["run_id"]: r for r in runs}
    run = _choice(
        st, service, "Расчет школ", ["latest", *lookup], "live_run",
        format_func=lambda value: "Последний завершенный (автоматически)" if value == "latest"
        else str(value) + " · " + time_text(lookup[value]["finished_at"]),
    )
    if run != before:
        result = _read(st, mode, ("live", run), lambda r: _live_read(r, run))
        if result is None:
            return
    if result["run"]:
        st.caption("Расчет школ №" + str(result["run"]["run_id"]) + " · завершен "
                   + time_text(result["run"]["finished_at"]))
        if result["run"].get("data_as_of"):
            st.caption("Данные расчета школ на " + time_text(result["run"]["data_as_of"]))
        if run != "latest":
            st.info("Выбран предыдущий расчет школ. Новые расчеты не заменяют его; "
                    "счетчики хода экзамена и аномалий продолжают обновляться.")
        with st.expander("Параметры расчета школ", expanded=False):
            st.write(result["run"]["params"])
    st.subheader("Платформы")
    now = datetime.now(data.MSK)
    st.caption("Экран обновлен: " + time_text(now) + " · автоматически каждые 30 с.")
    live = {r["exam_type"]: r for r in result["live"]}
    schools = result["schools"]
    progress = {r["exam_type"]: r for r in result["progress"]["rows"] or []}
    st.caption("Абсолютные количества из сводки. При неполной сводке платформа не сравнивается.")
    _plot(st, lambda: charts.platform_statuses(result["live"], data.EXAMS))
    for exam, column in zip(data.EXAMS, st.columns(4), strict=True):
        with column, st.container(border=True, key="sma_platform_" + exam):
            st.subheader(EXAM_NAMES[exam])
            row = live.get(exam)
            if row is None:
                st.info("Нет сводки платформы.")
                continue
            for key, label in (("in_progress", "Пишут"), ("finished", "Завершили работу"),
                               ("annulled", "Аннулированы"), ("absent", "Не явились")):
                st.metric(label, row[key] if row[key] is not None else "—")
            check = progress.get(exam)
            if check is None:
                st.caption("Нет сведений о состоянии проверки работ.")
            else:
                st.caption("Окончательных результатов: " + str(check["finalized"])
                           + ". Ожидают проверки: " + str(check["awaiting_results"]) + ".")
                if check["awaiting_results"] and not check["finalized"]:
                    st.info("Работы сданы; окончательные результаты еще не опубликованы.")
            latest_run = next((r for r in runs if run_covers_exam(r, exam) is True), None)
            rules = row["anomalies_by_rule"]
            notes = set()
            for rule in RULE_NAMES:
                value, note = live_rule_state(rule, rules, latest_run, check)
                st.write(RULE_NAMES[rule] + ": " + str(value))
                if note:
                    notes.add(note)
            for note in sorted(notes):
                st.caption(note)
            if latest_run:
                st.caption("Аномалии: расчет №" + str(latest_run["run_id"]) + " · "
                           + time_text(latest_run["finished_at"]))
            value, note = live_school_state(exam, result["run"], schools, check)
            st.metric("Школы в перечне", value)
            st.caption("Не удалось получить сведения о расчетах школ."
                       if result["runs"]["error"] else note)
            st.caption("Сводка: " + time_text(row["generated_at"]))
            st.caption("Загрузка: " + time_text(row["last_successful_load_at"]))
            if mode == "database":
                if row["last_successful_load_at"] is None:
                    st.warning("Нет времени последней успешной загрузки.")
                elif is_stale(row["last_successful_load_at"], now):
                    st.warning("Загрузка задерживается более чем на 120 с.")
                if is_stale(row["generated_at"], now):
                    st.warning("Сводка старше 120 с.")
    st.caption("Все времена — московские; «—» означает нет сведений. "
               "Число школ относится к выбранному расчету. Ноль показан, только если "
               "школы рассчитаны и ни одна не отобрана. А3 учитывает полученные события "
               "прокторинга; отсутствие событий не подтверждает наличие прокторинга у платформы.")
    if result["progress"]["error"]:
        st.warning("Состояние проверки работ недоступно: " + result["progress"]["error"])
    if result["runs"]["error"]:
        st.warning("Сведения о расчетах недоступны: " + result["runs"]["error"])
    elif not runs:
        st.info("Расчет школ еще не выполнен: нет завершенных расчетов.")
    if schools and schools["error"]:
        st.warning(schools["error"])
    _feed(st, mode, result["feed"])
    st.subheader("Свежесть загрузок")
    fresh = result["freshness"]
    if not fresh:
        st.info("Нет сведений о загрузках. Статический снимок не подтверждает работу live.")
    else:
        operational = operational_sources(fresh)
        delayed = [r for r in fresh if is_delayed(r, now)]
        if mode == "database" and delayed:
            st.warning("Есть источники с задержкой больше допустимой; подробности в таблице.")
        errors = [r for r in fresh if r.get("last_error_at") is not None
                  and (r["last_ok_at"] is None or r["last_error_at"] > r["last_ok_at"])]
        if mode == "database" and errors:
            st.warning("Есть ошибки последнего опроса источников; подробности в таблице.")
        ordered = sorted(operational, key=lambda r: (r["lag_sec"] is None,
                                               -(r["lag_sec"] or 0),
                                               r["platform"], r["endpoint"]))
        visible = _chart_page(st, service, ordered, "live_freshness_page",
                              label="Источники на графике")
        st.caption("График показывает возраст последней загрузки оперативных данных, "
                   "а не длительность запроса. Возраст больше 120 с выделен цветом; "
                   "неизвестное время не означает ноль.")
        if visible:
            _plot(st, lambda: charts.freshness_delays(visible))
        if len(operational) != len(fresh):
            st.caption("Справочники опрашиваются реже, по своему расписанию. Их время "
                       "загрузки сохранено в общей таблице; допустимая задержка — "
                       "интервал опроса плюс 120 с.")
        st.dataframe(fresh, hide_index=True)


def live_page(st, service, mode):
    _begin(st, service, "Живой экран", mode)

    @st.fragment(run_every="30s")
    def refresh():
        _live_body(st, service, mode)

    refresh()
