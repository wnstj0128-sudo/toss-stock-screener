from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from app.core.config import get_settings
from app.infrastructure.database.session import SessionLocal
from workers.morning import MorningPipelineWorker


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Refresh next-session PAPER candidates from the operational market cache."
    )
    parser.add_argument("markets", nargs="*", choices=["KR", "US"], default=["KR", "US"])
    args = parser.parse_args()
    settings = get_settings()
    results: list[dict[str, object]] = []
    for market in args.markets:
        with SessionLocal() as db:
            result = MorningPipelineWorker(
                db,
                settings.runtime_profile.value,
                settings.market_data_provider,
                settings.operational_api_url,
            ).run_overnight(market)
            results.append(asdict(result))
    print(json.dumps(results, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
