"""Request and response models for X monitor APIs."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field
from strategies.alert_modules.social_monitor_notifications import SocialMonitorNotification


class TwitterAccountCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    bearer_token: str = Field(default="", alias="bearerToken")
    label: str = ""
    enabled: bool = True


class TwitterAccountUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    bearer_token: Optional[str] = Field(default=None, alias="bearerToken")
    label: Optional[str] = None
    enabled: Optional[bool] = None


class TwitterAccountLayoutRow(BaseModel):
    id: str = ""
    items: List[str] = Field(default_factory=list)
    align: str = "left"


class TwitterAccountLayoutRequest(BaseModel):
    rows: List[TwitterAccountLayoutRow] = Field(default_factory=list)


class TwitterLogSettingsRequest(BaseModel):
    record_enabled: Optional[bool] = None
    transport_enabled: Optional[bool] = None


class TwitterMonitorCardGenerateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    twitter_account_id: str = Field(default="", alias="twitterAccountId")
    username: str = ""


class TwitterMonitorCardUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: Optional[str] = None


class TwitterMonitorTaskCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    description: str = ""
    enabled: bool = True
    twitter_push_engine: str = Field(default="filtered_stream", alias="twitterPushEngine")
    twitter_task_alias: str = Field(default="", alias="twitterTaskAlias")
    twitter_account_id: str = Field(default="", alias="twitterAccountId")
    twitter_task_group_id: str = Field(default="", alias="twitterTaskGroupId")
    twitter_content_modes: List[str] = Field(default_factory=list, alias="twitterContentModes")
    twitter_visual_rules: Any = Field(default_factory=dict, alias="twitterVisualRules")
    twitter_rule_preview: str = Field(default="", alias="twitterRulePreview")
    twitter_activity_event_types: List[str] = Field(default_factory=list, alias="twitterActivityEventTypes")
    twitter_activity_card_ids: List[str] = Field(default_factory=list, alias="twitterActivityCardIds")
    twitter_activity_user_ids: List[str] = Field(default_factory=list, alias="twitterActivityUserIds")
    twitter_activity_local_filters: Dict[str, Any] = Field(default_factory=dict, alias="twitterActivityLocalFilters")
    twitter_activity_post_filter: Dict[str, Any] = Field(default_factory=dict, alias="twitterActivityPostFilter")
    twitter_activity_rule_preview: str = Field(default="", alias="twitterActivityRulePreview")
    notification: SocialMonitorNotification = Field(default_factory=SocialMonitorNotification)
    twitter_enable_media: bool = Field(default=False, alias="twitterEnableMedia")
    twitter_task_limit_mode: str = Field(default="amount", alias="twitterTaskLimitMode")
    twitter_task_budget_amount: Optional[float] = Field(default=None, alias="twitterTaskBudgetAmount")
    twitter_task_push_limit_count: Optional[int] = Field(default=None, alias="twitterTaskPushLimitCount")
    twitter_rule_field_ids: List[str] = Field(default_factory=list, alias="twitterRuleFieldIds")


class TwitterMonitorTaskUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    description: Optional[str] = None
    enabled: Optional[bool] = None
    twitter_push_engine: Optional[str] = Field(default=None, alias="twitterPushEngine")
    twitter_task_alias: Optional[str] = Field(default=None, alias="twitterTaskAlias")
    twitter_account_id: Optional[str] = Field(default=None, alias="twitterAccountId")
    twitter_task_group_id: Optional[str] = Field(default=None, alias="twitterTaskGroupId")
    twitter_content_modes: Optional[List[str]] = Field(default=None, alias="twitterContentModes")
    twitter_visual_rules: Optional[Any] = Field(default=None, alias="twitterVisualRules")
    twitter_rule_preview: Optional[str] = Field(default=None, alias="twitterRulePreview")
    twitter_activity_event_types: Optional[List[str]] = Field(default=None, alias="twitterActivityEventTypes")
    twitter_activity_card_ids: Optional[List[str]] = Field(default=None, alias="twitterActivityCardIds")
    twitter_activity_user_ids: Optional[List[str]] = Field(default=None, alias="twitterActivityUserIds")
    twitter_activity_local_filters: Optional[Dict[str, Any]] = Field(default=None, alias="twitterActivityLocalFilters")
    twitter_activity_post_filter: Optional[Dict[str, Any]] = Field(default=None, alias="twitterActivityPostFilter")
    twitter_activity_rule_preview: Optional[str] = Field(default=None, alias="twitterActivityRulePreview")
    notification: Optional[SocialMonitorNotification] = None
    twitter_enable_media: Optional[bool] = Field(default=None, alias="twitterEnableMedia")
    twitter_task_limit_mode: Optional[str] = Field(default=None, alias="twitterTaskLimitMode")
    twitter_task_budget_amount: Optional[float] = Field(default=None, alias="twitterTaskBudgetAmount")
    twitter_task_push_limit_count: Optional[int] = Field(default=None, alias="twitterTaskPushLimitCount")
    twitter_rule_field_ids: Optional[List[str]] = Field(default=None, alias="twitterRuleFieldIds")


class TwitterMonitorChatRecordSettingsRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    max_records: int = Field(default=10000, alias="maxRecords")


class TwitterMonitorGlobalKeywordsRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    blacklist_text: str = Field(default="", alias="blacklistText")
    blacklist_keywords: List[str] = Field(default_factory=list, alias="blacklistKeywords")
    whitelist_text: str = Field(default="", alias="whitelistText")
    whitelist_keywords: List[str] = Field(default_factory=list, alias="whitelistKeywords")


class TwitterMonitorTaskGroupCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    twitter_task_group_title: str = Field(default="", alias="twitterTaskGroupTitle")
    twitter_task_group_collapsed: bool = Field(default=False, alias="twitterTaskGroupCollapsed")


class TwitterMonitorTaskGroupUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    twitter_task_group_title: Optional[str] = Field(default=None, alias="twitterTaskGroupTitle")
    twitter_task_group_collapsed: Optional[bool] = Field(default=None, alias="twitterTaskGroupCollapsed")
    default: Optional[bool] = None


class TwitterMonitorTaskGroupLayoutRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    task_groups: List[Dict[str, Any]] = Field(default_factory=list, alias="taskGroups")
    default_task_group_id: str = Field(default="", alias="defaultTaskGroupId")


class TwitterMonitorTaskFormLayoutRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    pinned_rule_field_ids: List[str] = Field(default_factory=list, alias="pinnedRuleFieldIds")
