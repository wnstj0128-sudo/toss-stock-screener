import logging

logger = logging.getLogger(__name__)


async def refresh_market_data() -> None:
    logger.info("시장 데이터 갱신 작업 인터페이스 호출")
