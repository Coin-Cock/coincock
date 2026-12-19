"""Request and response models for Telegram monitor APIs."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class TelegramProxyConfig(BaseModel):
    enabled: bool = False
    type: str = "socks5"
    host: str = ""
    port: int = 0


class TelegramAccountCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    api_id: int = Field(alias="apiId")
    api_hash: str = Field(default="", alias="apiHash")
    phone: str = ""
    label: str = ""
    enabled: bool = True
    proxy: Optional[TelegramProxyConfig] = None


class TelegramAccountUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    api_id: Optional[int] = Field(default=None, alias="apiId")
    api_hash: Optional[str] = Field(default=None, alias="apiHash")
    phone: Optional[str] = None
    label: Optional[str] = None
    enabled: Optional[bool] = None
    proxy: Optional[TelegramProxyConfig] = None


class TelegramAuthStartRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    phone: str = ""
    force_sms: bool = Field(default=False, alias="forceSms")


class TelegramAuthCodeRequest(BaseModel):
    code: str = ""


class TelegramAuthPasswordRequest(BaseModel):
    password: str = ""


class TelegramAccountLayoutRow(BaseModel):
    id: str = ""
    items: List[str] = Field(default_factory=list)
    align: str = "left"


class TelegramAccountLayoutRequest(BaseModel):
    rows: List[TelegramAccountLayoutRow] = Field(default_factory=list)


class TelegramLogSettingsRequest(BaseModel):
    record_enabled: Optional[bool] = None
    transport_enabled: Optional[bool] = None


class TelegramMonitorCardCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    card_type: str = Field(alias="cardType")
    telegram_account_id: str = Field(default="", alias="telegramAccountId")
    source: Dict[str, Any] = Field(default_factory=dict)
    nickname: str = ""


class TelegramMonitorCardUpdateRequest(BaseModel):
    nickname: str = ""


class TelegramMonitorTaskCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    description: str = ""
    enabled: bool = True
    telegram_task_alias: str = Field(default="", alias="telegramTaskAlias")
    telegram_account_id: str = Field(default="", alias="telegramAccountId")
    telegram_task_group_id: str = Field(default="", alias="telegramTaskGroupId")
    telegram_target_kind: str = Field(default="private_chat", alias="telegramTargetKind")
    telegram_target_card_id: str = Field(default="", alias="telegramTargetCardId")
    telegram_sender_card_id: str = Field(default="", alias="telegramSenderCardId")
    telegram_chat_id: int = Field(default=0, alias="telegramChatId")
    telegram_sender_id: Optional[int] = Field(default=None, alias="telegramSenderId")
    telegram_sender_match_mode: str = Field(default="any", alias="telegramSenderMatchMode")
    telegram_topic_match_mode: str = Field(default="all", alias="telegramTopicMatchMode")
    telegram_topic_ids: List[int] = Field(default_factory=list, alias="telegramTopicIds")
    telegram_is_anonymous: bool = Field(default=False, alias="telegramIsAnonymous")
    telegram_enable_media: bool = Field(default=True, alias="telegramEnableMedia")
    telegram_enable_message_record: bool = Field(default=False, alias="telegramEnableMessageRecord")
    telegram_message_record_ever_enabled: bool = Field(default=False, alias="telegramMessageRecordEverEnabled")
    telegram_keyword_mode: str = Field(default="off", alias="telegramKeywordMode")
    telegram_enable_keyword: bool = Field(default=False, alias="telegramEnableKeyword")
    telegram_keyword_text: str = Field(default="", alias="telegramKeywordText")
    telegram_keyword_blacklist_text: str = Field(default="", alias="telegramKeywordBlacklistText")
    telegram_keyword_whitelist_text: str = Field(default="", alias="telegramKeywordWhitelistText")
    telegram_keywords: List[str] = Field(default_factory=list, alias="telegramKeywords")
    telegram_negative_keywords: List[str] = Field(default_factory=list, alias="telegramNegativeKeywords")
    telegram_use_global_keywords: bool = Field(default=True, alias="telegramUseGlobalKeywords")
    telegram_trigger_cool_down_seconds: float = Field(default=0.0, alias="telegramTriggerCoolDownSeconds")


class TelegramMonitorTaskUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    description: Optional[str] = None
    enabled: Optional[bool] = None
    telegram_task_alias: Optional[str] = Field(default=None, alias="telegramTaskAlias")
    telegram_account_id: Optional[str] = Field(default=None, alias="telegramAccountId")
    telegram_task_group_id: Optional[str] = Field(default=None, alias="telegramTaskGroupId")
    telegram_target_kind: Optional[str] = Field(default=None, alias="telegramTargetKind")
    telegram_target_card_id: Optional[str] = Field(default=None, alias="telegramTargetCardId")
    telegram_sender_card_id: Optional[str] = Field(default=None, alias="telegramSenderCardId")
    telegram_chat_id: Optional[int] = Field(default=None, alias="telegramChatId")
    telegram_sender_id: Optional[int] = Field(default=None, alias="telegramSenderId")
    telegram_sender_match_mode: Optional[str] = Field(default=None, alias="telegramSenderMatchMode")
    telegram_topic_match_mode: Optional[str] = Field(default=None, alias="telegramTopicMatchMode")
    telegram_topic_ids: Optional[List[int]] = Field(default=None, alias="telegramTopicIds")
    telegram_is_anonymous: Optional[bool] = Field(default=None, alias="telegramIsAnonymous")
    telegram_enable_media: Optional[bool] = Field(default=None, alias="telegramEnableMedia")
    telegram_enable_message_record: Optional[bool] = Field(default=None, alias="telegramEnableMessageRecord")
    telegram_message_record_ever_enabled: Optional[bool] = Field(default=None, alias="telegramMessageRecordEverEnabled")
    telegram_keyword_mode: Optional[str] = Field(default=None, alias="telegramKeywordMode")
    telegram_enable_keyword: Optional[bool] = Field(default=None, alias="telegramEnableKeyword")
    telegram_keyword_text: Optional[str] = Field(default=None, alias="telegramKeywordText")
    telegram_keyword_blacklist_text: Optional[str] = Field(default=None, alias="telegramKeywordBlacklistText")
    telegram_keyword_whitelist_text: Optional[str] = Field(default=None, alias="telegramKeywordWhitelistText")
    telegram_keywords: Optional[List[str]] = Field(default=None, alias="telegramKeywords")
    telegram_negative_keywords: Optional[List[str]] = Field(default=None, alias="telegramNegativeKeywords")
    telegram_use_global_keywords: Optional[bool] = Field(default=None, alias="telegramUseGlobalKeywords")
    telegram_trigger_cool_down_seconds: Optional[float] = Field(default=None, alias="telegramTriggerCoolDownSeconds")


class TelegramMonitorGlobalKeywordsRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    blacklist_text: str = Field(default="", alias="blacklistText")
    blacklist_keywords: List[str] = Field(default_factory=list, alias="blacklistKeywords")
    whitelist_text: str = Field(default="", alias="whitelistText")
    whitelist_keywords: List[str] = Field(default_factory=list, alias="whitelistKeywords")


class TelegramMonitorChatRecordSettingsRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    max_records: int = Field(default=10000, alias="maxRecords")


class TelegramMonitorChatRecordObjectDeleteRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    object_key: str = Field(default="", alias="objectKey")
    telegram_account_id: str = Field(default="", alias="telegramAccountId")


class TelegramMonitorTaskGroupCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    telegram_task_group_title: str = Field(default="", alias="telegramTaskGroupTitle")
    telegram_task_group_collapsed: bool = Field(default=False, alias="telegramTaskGroupCollapsed")


class TelegramMonitorTaskGroupUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    telegram_task_group_title: Optional[str] = Field(default=None, alias="telegramTaskGroupTitle")
    telegram_task_group_collapsed: Optional[bool] = Field(default=None, alias="telegramTaskGroupCollapsed")
    default: Optional[bool] = None


class TelegramMonitorTaskGroupLayoutRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    task_groups: List[Dict[str, Any]] = Field(default_factory=list, alias="taskGroups")
    default_task_group_id: str = Field(default="", alias="defaultTaskGroupId")
