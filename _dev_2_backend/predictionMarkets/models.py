
from main_app.frontend_i18n import frontend_i18n as fi18n
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


PredictionMarketSide = Literal["BUY", "SELL"]
PredictionMarketExecutionMode = Literal["LIMIT", "MARKET"]
PredictionMarketValidityType = Literal["GTC", "GTD", "FOK", "FAK", "IOC"]
PredictionMarketFeedMode = Literal["THRIFTY", "SAVER", "PRECISION"]
PredictionMarketOrderMode = Literal["BY_QUOTE", "BY_BASE"]
PredictionMarketTaskType = Literal["ORDER", "ALERT"]
PredictionMarketAlertMonitorMode = Literal["SINGLE", "FORMULA"]
PredictionMarketAlertTriggerCondition = Literal[">=", "<=", "CROSS"]


class PredictionMarketInstrumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_identifier: Optional[str] = None
    token_id: Optional[str] = None
    condition_id: Optional[str] = None
    market_slug: Optional[str] = None
    outcome: Optional[str] = None


class PredictionMarketOrderPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_id: str
    account_id: Optional[str] = None
    trigger_expression: Optional[str] = None
    instrument: PredictionMarketInstrumentInput
    side: PredictionMarketSide
    execution_mode: PredictionMarketExecutionMode = "LIMIT"
    validity_type: PredictionMarketValidityType = "GTC"
    post_only: bool = False
    order_mode: Optional[PredictionMarketOrderMode] = None
    limit_price: Optional[float] = None
    market_price_protection: Optional[float] = None
    amount: float = Field(gt=0)
    expire_at: Optional[datetime] = None
    feed_mode: Optional[PredictionMarketFeedMode] = None


class PredictionMarketAlertTokenBindingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alias: str
    raw_identifier: str
    token_id: Optional[str] = None
    outcome: Optional[str] = None


class PredictionMarketAlertPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_id: str
    account_id: Optional[str] = None
    monitor_mode: PredictionMarketAlertMonitorMode = "SINGLE"
    instrument: Optional[PredictionMarketInstrumentInput] = None
    formula: Optional[str] = None
    token_bindings: List[PredictionMarketAlertTokenBindingInput] = Field(default_factory=list)
    trigger_condition: PredictionMarketAlertTriggerCondition = "CROSS"
    trigger_value: float
    trigger_freq: float = Field(default=15, ge=0)
    is_once: bool = False
    expiry: str = "FOREVER"
    feed_mode: PredictionMarketFeedMode = "SAVER"
    enable_audio: bool = True
    enable_notify: bool = False
    audio_file: str = fi18n('ui.backend.text.models_text_001')


class PredictionMarketProviderAccountSummary(BaseModel):
    id: str
    label: str
    can_submit: bool = False
    auth_type_label: str = ""


class PredictionMarketProviderSummary(BaseModel):
    id: str
    label: str
    description: str
    input_hint: str
    accounts: List[PredictionMarketProviderAccountSummary] = Field(default_factory=list)


class PredictionMarketCatalogResponse(BaseModel):
    providers: List[PredictionMarketProviderSummary] = Field(default_factory=list)
    default_provider_id: str = ""
    default_account_id: str = ""


class PredictionMarketParsedTokenRow(BaseModel):
    market_index: int
    outcome_index: int
    event_slug: str = ""
    event_title: str = ""
    market_slug: str = ""
    market_question: str = ""
    market_group_title: str = ""
    market_group_threshold: Optional[Any] = None
    market_label_display: str = ""
    outcome_label_display: str = ""
    outcome_label_raw: str = ""
    token_id: str
    raw_asset_id: str = ""


class PredictionMarketParsedTokenListResponse(BaseModel):
    event_slug: str = ""
    event_title: str = ""
    count: int = 0
    items: List[PredictionMarketParsedTokenRow] = Field(default_factory=list)


class PredictionMarketResolvedInstrument(BaseModel):
    provider_id: str
    label: str
    token_id: str
    raw_asset_id: str = ""
    market_ref: str = ""
    market_slug: str = ""
    condition_id: str = ""
    selected_outcome: str = ""
    market_label_display: str = ""
    market_group_label: str = ""
    market_option_label: str = ""
    outcome_label_display: str = ""
    outcome_label_raw: str = ""


class PredictionMarketAlertResolvedToken(BaseModel):
    alias: str
    label: str
    token_id: str
    raw_asset_id: str = ""
    current_value: Optional[float] = None


class PredictionMarketMarketSnapshot(BaseModel):
    best_bid: Optional[float] = None
    best_ask: Optional[float] = None
    midpoint: Optional[float] = None
    last_trade_price: Optional[float] = None
    tick_size: Optional[float] = None
    min_order_size: Optional[float] = None
    neg_risk: Optional[bool] = None


class PredictionMarketOrderPreviewResponse(BaseModel):
    provider_id: str
    provider_label: str
    instrument: PredictionMarketResolvedInstrument
    market: PredictionMarketMarketSnapshot
    side: PredictionMarketSide
    execution_mode: PredictionMarketExecutionMode
    validity_type: PredictionMarketValidityType
    post_only: bool = False
    amount: float
    order_mode: Optional[PredictionMarketOrderMode] = None
    limit_price: Optional[float] = None
    market_price_protection: Optional[float] = None
    effective_price: float
    target_shares: float
    target_notional: float
    estimated_shares: float
    estimated_notional: float
    market_order_input_amount: Optional[float] = None
    expire_at: Optional[str] = None
    expire_at_ts: Optional[int] = None
    warnings: List[str] = Field(default_factory=list)


class PredictionMarketAlertPreviewResponse(BaseModel):
    provider_id: str
    provider_label: str
    monitor_mode: PredictionMarketAlertMonitorMode
    current_value: float
    trigger_condition: PredictionMarketAlertTriggerCondition
    trigger_value: float
    formula: Optional[str] = None
    resolved_tokens: List[PredictionMarketAlertResolvedToken] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class PredictionMarketTaskRecord(BaseModel):
    task_id: str
    task_type: PredictionMarketTaskType
    status: str
    created_at: str
    updated_at: str
    provider_id: str
    provider_label: str
    account_id: Optional[str] = None
    account_label: Optional[str] = None
    title: str = ""
    subtitle: str = ""
    feed_mode: PredictionMarketFeedMode = "SAVER"
    fs: str = "-"
    progress: str = ""
    trigger_signal: bool = False
    params: Dict[str, Any] = Field(default_factory=dict)
    realtime_stats: Dict[str, Any] = Field(default_factory=dict)
    notifications: Dict[str, Any] = Field(default_factory=dict)
    instrument_label: Optional[str] = None
    token_id: Optional[str] = None
    raw_asset_id: Optional[str] = None
    side: Optional[PredictionMarketSide] = None
    execution_mode: Optional[PredictionMarketExecutionMode] = None
    validity_type: Optional[PredictionMarketValidityType] = None
    post_only: bool = False
    amount: Optional[float] = None
    limit_price: Optional[float] = None
    effective_price: Optional[float] = None
    estimated_shares: Optional[float] = None
    provider_order_id: Optional[str] = None
    response_excerpt: Optional[str] = None
    error_message: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)


class PredictionMarketTaskListResponse(BaseModel):
    items: List[PredictionMarketTaskRecord] = Field(default_factory=list)


class PredictionMarketOrderSubmitResponse(BaseModel):
    task: PredictionMarketTaskRecord
    preview: PredictionMarketOrderPreviewResponse
    provider_response: Dict[str, Any] = Field(default_factory=dict)


class PredictionMarketAlertSubmitResponse(BaseModel):
    task: PredictionMarketTaskRecord
    preview: PredictionMarketAlertPreviewResponse
