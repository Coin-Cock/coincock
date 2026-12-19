"""Request models for Discord monitor APIs."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class DiscordAccountCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    bot_token: str = Field(alias="botToken")
    label: str = ""
    enabled: bool = True
    proxy_url: str = Field(default="", alias="proxyUrl")
    enable_members_intent: bool = Field(default=False, alias="enableMembersIntent")


class DiscordAccountUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    bot_token: Optional[str] = Field(default=None, alias="botToken")
    label: Optional[str] = None
    enabled: Optional[bool] = None
    proxy_url: Optional[str] = Field(default=None, alias="proxyUrl")
    enable_members_intent: Optional[bool] = Field(default=None, alias="enableMembersIntent")


class DiscordAccountLayoutRow(BaseModel):
    id: str = ""
    items: List[str] = Field(default_factory=list)
    align: str = "left"


class DiscordAccountLayoutRequest(BaseModel):
    rows: List[DiscordAccountLayoutRow] = Field(default_factory=list)


class DiscordLogSettingsRequest(BaseModel):
    record_enabled: Optional[bool] = None
    transport_enabled: Optional[bool] = None


class DiscordMonitorCardCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    card_type: str = Field(alias="cardType")
    discord_account_id: str = Field(default="", alias="discordAccountId")
    source: Dict[str, Any] = Field(default_factory=dict)
    nickname: str = ""


class DiscordMonitorCardUpdateRequest(BaseModel):
    nickname: str = ""


class DiscordMonitorTaskCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    description: str = ""
    enabled: bool = True
    discord_task_alias: str = Field(default="", alias="discordTaskAlias")
    discord_account_id: str = Field(default="", alias="discordAccountId")
    discord_task_group_id: str = Field(default="", alias="discordTaskGroupId")
    discord_target_kind: str = Field(default="channel", alias="discordTargetKind")
    discord_target_card_id: str = Field(default="", alias="discordTargetCardId")
    discord_sender_card_id: str = Field(default="", alias="discordSenderCardId")
    discord_guild_id: int = Field(default=0, alias="discordGuildId")
    discord_channel_id: int = Field(default=0, alias="discordChannelId")
    discord_thread_id: int = Field(default=0, alias="discordThreadId")
    discord_sender_id: Optional[int] = Field(default=None, alias="discordSenderId")
    discord_enable_media: bool = Field(default=True, alias="discordEnableMedia")
    discord_enable_message_record: bool = Field(default=False, alias="discordEnableMessageRecord")
    discord_message_record_ever_enabled: bool = Field(default=False, alias="discordMessageRecordEverEnabled")
    discord_keyword_mode: str = Field(default="off", alias="discordKeywordMode")
    discord_keyword_text: str = Field(default="", alias="discordKeywordText")
    discord_keyword_blacklist_text: str = Field(default="", alias="discordKeywordBlacklistText")
    discord_keyword_whitelist_text: str = Field(default="", alias="discordKeywordWhitelistText")
    discord_keywords: List[str] = Field(default_factory=list, alias="discordKeywords")
    discord_negative_keywords: List[str] = Field(default_factory=list, alias="discordNegativeKeywords")
    discord_use_global_keywords: bool = Field(default=True, alias="discordUseGlobalKeywords")
    discord_trigger_cool_down_seconds: float = Field(default=0.0, alias="discordTriggerCoolDownSeconds")


class DiscordMonitorTaskUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    description: Optional[str] = None
    enabled: Optional[bool] = None
    discord_task_alias: Optional[str] = Field(default=None, alias="discordTaskAlias")
    discord_account_id: Optional[str] = Field(default=None, alias="discordAccountId")
    discord_task_group_id: Optional[str] = Field(default=None, alias="discordTaskGroupId")
    discord_target_kind: Optional[str] = Field(default=None, alias="discordTargetKind")
    discord_target_card_id: Optional[str] = Field(default=None, alias="discordTargetCardId")
    discord_sender_card_id: Optional[str] = Field(default=None, alias="discordSenderCardId")
    discord_guild_id: Optional[int] = Field(default=None, alias="discordGuildId")
    discord_channel_id: Optional[int] = Field(default=None, alias="discordChannelId")
    discord_thread_id: Optional[int] = Field(default=None, alias="discordThreadId")
    discord_sender_id: Optional[int] = Field(default=None, alias="discordSenderId")
    discord_enable_media: Optional[bool] = Field(default=None, alias="discordEnableMedia")
    discord_enable_message_record: Optional[bool] = Field(default=None, alias="discordEnableMessageRecord")
    discord_message_record_ever_enabled: Optional[bool] = Field(default=None, alias="discordMessageRecordEverEnabled")
    discord_keyword_mode: Optional[str] = Field(default=None, alias="discordKeywordMode")
    discord_keyword_text: Optional[str] = Field(default=None, alias="discordKeywordText")
    discord_keyword_blacklist_text: Optional[str] = Field(default=None, alias="discordKeywordBlacklistText")
    discord_keyword_whitelist_text: Optional[str] = Field(default=None, alias="discordKeywordWhitelistText")
    discord_keywords: Optional[List[str]] = Field(default=None, alias="discordKeywords")
    discord_negative_keywords: Optional[List[str]] = Field(default=None, alias="discordNegativeKeywords")
    discord_use_global_keywords: Optional[bool] = Field(default=None, alias="discordUseGlobalKeywords")
    discord_trigger_cool_down_seconds: Optional[float] = Field(default=None, alias="discordTriggerCoolDownSeconds")


class DiscordMonitorGlobalKeywordsRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    blacklist_text: str = Field(default="", alias="blacklistText")
    blacklist_keywords: List[str] = Field(default_factory=list, alias="blacklistKeywords")
    whitelist_text: str = Field(default="", alias="whitelistText")
    whitelist_keywords: List[str] = Field(default_factory=list, alias="whitelistKeywords")


class DiscordMonitorChatRecordSettingsRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    max_records: int = Field(default=10000, alias="maxRecords")


class DiscordMonitorChatRecordObjectDeleteRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    object_key: str = Field(default="", alias="objectKey")
    discord_account_id: str = Field(default="", alias="discordAccountId")


class DiscordMonitorTaskGroupCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    discord_task_group_title: str = Field(default="", alias="discordTaskGroupTitle")
    discord_task_group_collapsed: bool = Field(default=False, alias="discordTaskGroupCollapsed")


class DiscordMonitorTaskGroupUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    discord_task_group_title: Optional[str] = Field(default=None, alias="discordTaskGroupTitle")
    discord_task_group_collapsed: Optional[bool] = Field(default=None, alias="discordTaskGroupCollapsed")
    default: Optional[bool] = None


class DiscordMonitorTaskGroupLayoutRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    task_groups: List[Dict[str, Any]] = Field(default_factory=list, alias="taskGroups")
    default_task_group_id: str = Field(default="", alias="defaultTaskGroupId")
