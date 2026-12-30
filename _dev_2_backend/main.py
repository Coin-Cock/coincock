# main.py | V11.5 - Complete Wick parameter parsing
import asyncio

from fastapi import FastAPI, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from exchanges.utils import GLOBAL_RATE_LIMIT_TS, dlog

from main_modules import (
    module_api_accounts,
    module_fund_transfer,
    module_profit_loss_ledgers,
    profit_loss_ledger_import,
    module_restart_log_ack,
    module_system_log_settings,
)
from main_app.auth import verify_trade_token
from main_app.auth_ip_guard import AuthIPGate
from main_app.control_request import ControlRequest
from main_app.authorization_store import expire_auth_codes_loop
from main_app.log_text import log_message
from main_app.runtime_binding import (
    bind_main_module_runtime,
)
from main_app import lifecycle
from main_app.software_update import after_startup as finish_software_update
from main_app.update_state import is_trial as is_software_update_trial
from main_app.power import PowerGate, install_task_tracking
from main_app.runtime_services import update_account_cache
from main_routers.market import router as market_router
from main_routers.authorization import router as authorization_router
from main_routers.market_rule_data import router as market_rule_data_router
from main_routers.bayes_statistics import router as bayes_statistics_router
from main_routers.discord_monitor import router as discord_monitor_router
from main_routers.history_processes import router as history_processes_router
from main_routers.kol_history import price_worker as kol_price_worker, router as kol_history_router
from main_routers.notification_center import router as notification_center_router
from main_routers.prediction_market import router as prediction_market_router
from main_routers.position_stats import router as position_stats_router
from main_routers.runtime import router as runtime_router
from main_routers.settings import router as settings_router
from main_routers.system import router as system_router
from main_routers.software_update import router as software_update_router
from main_routers.telegram_monitor import router as telegram_monitor_router
from main_routers.trading import router as trading_router
from main_routers.twitter_monitor import router as twitter_monitor_router
from strategies.alert_modules.webhook_api import router as webhook_router, public_app as webhook_app
from strategies.alert_modules.web_push import alert_web_push_loop
from strategies.alert_modules.web_push_api import router as alert_web_push_router

# Inject global dependencies.
app = FastAPI(dependencies=[Depends(verify_trade_token)])


@app.get("/ready", include_in_schema=False)
async def ready():
    return {"ready": True}


module_restart_log_ack.configure(
    is_transport_enabled_getter=module_system_log_settings.is_transport_enabled
)

@app.on_event("startup")
async def startup_event(): 
    install_task_tracking()
    if is_software_update_trial():
        await asyncio.wait_for(lifecycle.startup_event(), timeout=120)
    else:
        await lifecycle.startup_event()
    finish_software_update(getattr(app.state, "request_service_shutdown", None))
    app.state.auth_expiry_task = asyncio.create_task(expire_auth_codes_loop())
    lifecycle.spawn_startup_background_task(alert_web_push_loop())
    lifecycle.spawn_startup_background_task(kol_price_worker())

@app.on_event("shutdown")
async def shutdown_event(): 
    auth_expiry_task = getattr(app.state, "auth_expiry_task", None)
    if auth_expiry_task is not None:
        auth_expiry_task.cancel()
        await asyncio.gather(auth_expiry_task, return_exceptions=True)
    if getattr(app.state, "standard_service_restart", False):
        try:
            return await asyncio.wait_for(lifecycle.shutdown_event(), timeout=20)
        except asyncio.TimeoutError:
            dlog("SYS", log_message("lifecycle_audit.shutdown_timeout"))
            return None
    return await lifecycle.shutdown_event()

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": exc.errors()})

origins = [
    "http://localhost:27740", "http://127.0.0.1:27740",
    "http://localhost:27741", "http://127.0.0.1:27741",
    "http://localhost:5175", "http://127.0.0.1:5175",
]
app.add_middleware(PowerGate)
app.add_middleware(ControlRequest)
app.add_middleware(AuthIPGate)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(authorization_router)
app.include_router(module_fund_transfer.router)
app.include_router(module_api_accounts.router)
app.include_router(module_profit_loss_ledgers.router)
app.include_router(profit_loss_ledger_import.router)
app.include_router(bayes_statistics_router)
app.include_router(history_processes_router)
app.include_router(kol_history_router)
app.include_router(notification_center_router)
app.include_router(system_router)
app.include_router(software_update_router)
app.include_router(telegram_monitor_router)
app.include_router(discord_monitor_router)
app.include_router(twitter_monitor_router)
app.include_router(market_router)
app.include_router(market_rule_data_router)
app.include_router(runtime_router)
app.include_router(prediction_market_router)
app.include_router(position_stats_router)
app.include_router(settings_router)
app.include_router(trading_router)
app.include_router(webhook_router)
app.include_router(alert_web_push_router)
app.mount("/webhooks", webhook_app)

bind_main_module_runtime(update_account_cache_cb=update_account_cache)




