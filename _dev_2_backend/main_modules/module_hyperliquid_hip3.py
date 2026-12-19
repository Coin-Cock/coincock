from exchanges.futures.hyperliquid.hip3_registry import hyperliquid_hip3_registry


async def bootstrap():
    return await hyperliquid_hip3_registry.bootstrap()


def start_background_refresh_loop():
    hyperliquid_hip3_registry.start_background_refresh_loop()


async def shutdown():
    await hyperliquid_hip3_registry.shutdown()


def get_catalog():
    return hyperliquid_hip3_registry.get_public_snapshot()


async def refresh_catalog():
    return await hyperliquid_hip3_registry.refresh(reason="manual")


async def update_settings(refresh_interval_days: int):
    return await hyperliquid_hip3_registry.update_refresh_interval_days(refresh_interval_days)
