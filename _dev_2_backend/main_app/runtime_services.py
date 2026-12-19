"""Runtime service functions."""

from main_modules import module_position
from main_modules.runtime_scene import SCENE_TASK_END_REFRESH, normalize_runtime_scene


async def update_account_cache(
    exchange: str,
    account: str,
    market_type: str,
    *,
    scene: str = SCENE_TASK_END_REFRESH,
    reconnect: bool = False,
):
    scene = normalize_runtime_scene(scene, default=SCENE_TASK_END_REFRESH)
    return await module_position.update_account_cache(
        exchange,
        account,
        market_type,
        scene=scene,
        reconnect=reconnect,
    )
