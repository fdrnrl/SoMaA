"""Однократная загрузка опубликованного снимка НИКО в локальную СоМаА."""

import logging
from pathlib import Path
from tempfile import TemporaryDirectory

import requests

from sma.generator.writer import endpoint_file_stem
from sma.loader.cycle import ALL_ENDPOINTS, LoaderSettings
from sma.loader.run import PlatformJob, run_once
from sma.loader.sources import LIVE_STATUS, FetchError, FileSource, unwrap_page
from sma.loader.validate import validate_live_status, validate_record

BASE_URL = "https://sgxtgr.github.io/niko.hub/api/v1/analytics"


def download_snapshot(folder: Path) -> None:
    with requests.Session() as session:
        for endpoint in ALL_ENDPOINTS:
            url = f"{BASE_URL}/{endpoint}.json"
            response = session.get(url, timeout=(10, 60))
            response.raise_for_status()
            items, page, pages = unwrap_page(response.json(), endpoint, url)
            if (page, pages) != (1, 1):
                raise ValueError(f"{endpoint}: ожидалась одна страница, получено {page}/{pages}")
            if endpoint == LIVE_STATUS:
                checks = [validate_live_status(items, "NIKO")]
            else:
                checks = (validate_record(row, endpoint, "NIKO") for row in items)
            for idx, check in enumerate(checks, start=1):
                if not check.ok:
                    problem = check.problems[0]
                    raise ValueError(
                        f"{endpoint}, запись {idx}: {problem.field} {problem.reason_code}"
                    )
            (folder / f"{endpoint_file_stem(endpoint)}.json").write_bytes(response.content)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with TemporaryDirectory(prefix="somaa-niko-") as tmp:
        folder = Path(tmp)
        try:
            download_snapshot(folder)
        except (requests.RequestException, FetchError, ValueError) as error:
            raise SystemExit(f"Снимок НИКО не загружен: {error}") from error
        job = PlatformJob("NIKO", FileSource(folder), {}, LoaderSettings())
        results = run_once([job])
        if any(result.status != "ok" or result.rejected for result in results):
            raise SystemExit("Ошибки при загрузке НИКО: см. ops.load_log")
        print(f"НИКО: обработано адресов {len(results)}, отклонено 0.")


if __name__ == "__main__":
    main()
