"""Domain models for the administration surface.

These are the shapes the operator maintains: which model each cohort talks to,
what a subscription entitles them to, and what the AI spend actually was. They
are plain Pydantic v2 records — persistence lives in the services that own each
table, per the project's "domain models are not DB models" rule.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class Provider(StrEnum):
    """LLM providers the boundary in ``llm/client.py`` can drive."""

    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    AZURE = "azure"
    OFFLINE = "offline"


class Modality(StrEnum):
    """Metered modality. Multipliers come from the credit economy in CLAUDE.md."""

    TEXT = "text"
    VOICE = "voice"
    VISION = "vision"
    ESSAY = "essay"
    SCHOLARSHIP = "scholarship"


# Credit multipliers — the billing substrate's modality metering.
CREDIT_MULTIPLIERS: dict[Modality, float] = {
    Modality.TEXT: 1.0,
    Modality.VOICE: 10.0,
    Modality.VISION: 5.0,
    Modality.ESSAY: 15.0,
    Modality.SCHOLARSHIP: 3.0,
}


def credit_multiplier(surface: str) -> float:
    """Multiplier for a surface name, defaulting to text for anything unknown."""

    try:
        return CREDIT_MULTIPLIERS[Modality(surface)]
    except ValueError:
        return CREDIT_MULTIPLIERS[Modality.TEXT]


class ModelProfile(BaseModel):
    """A named, admin-maintained model configuration.

    One profile bundles the three routing slots the pipeline uses (chat,
    rubric-extract, grade) plus decoding parameters and price metadata, so an
    operator can switch a cohort onto a different model as one atomic choice.
    """

    id: str
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    provider: Provider = Provider.ANTHROPIC
    model_chat: str = Field(min_length=1, max_length=120)
    model_extract: str = Field(min_length=1, max_length=120)
    model_grade: str = Field(min_length=1, max_length=120)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=64, le=32000)
    input_cost_per_mtok: float = Field(default=0.0, ge=0.0)
    output_cost_per_mtok: float = Field(default=0.0, ge=0.0)
    is_active: bool = True
    is_default: bool = False
    created_at: datetime
    updated_at: datetime

    def cost_usd(self, input_tokens: int, output_tokens: int) -> float:
        """Cost of one call at this profile's published rates."""

        return (
            input_tokens * self.input_cost_per_mtok
            + output_tokens * self.output_cost_per_mtok
        ) / 1_000_000


class ModelProfileWrite(BaseModel):
    """Create/update body for a model profile."""

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    provider: Provider = Provider.ANTHROPIC
    model_chat: str = Field(min_length=1, max_length=120)
    model_extract: str = Field(min_length=1, max_length=120)
    model_grade: str = Field(min_length=1, max_length=120)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=64, le=32000)
    input_cost_per_mtok: float = Field(default=0.0, ge=0.0)
    output_cost_per_mtok: float = Field(default=0.0, ge=0.0)
    is_active: bool = True
    is_default: bool = False


class AssignmentScope(StrEnum):
    """Who a model profile applies to. Narrower scopes win."""

    GLOBAL = "global"
    PLAN = "plan"
    USER = "user"


class ModelAssignment(BaseModel):
    """Binding of a model profile to a global default, a plan, or one user."""

    scope: AssignmentScope
    scope_id: str
    profile_id: str
    updated_at: datetime
    updated_by: str | None = None


class BillingPeriod(StrEnum):
    MONTHLY = "monthly"
    ANNUAL = "annual"
    NONE = "none"


class SubscriptionStatus(StrEnum):
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    PAUSED = "paused"
    CANCELLED = "cancelled"

    @property
    def entitles_access(self) -> bool:
        """Whether this status still grants tutoring access."""

        return self in {SubscriptionStatus.TRIALING, SubscriptionStatus.ACTIVE}


class SubscriptionPlan(BaseModel):
    """A sellable plan. ``monthly_token_allowance`` of 0 means unmetered."""

    id: str
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    price_cents: int = Field(default=0, ge=0)
    currency: str = Field(default="NZD", min_length=3, max_length=3)
    billing_period: BillingPeriod = BillingPeriod.MONTHLY
    monthly_token_allowance: int = Field(default=0, ge=0)
    max_children: int = Field(default=1, ge=0, le=50)
    model_profile_id: str | None = None
    features: list[str] = Field(default_factory=list)
    is_active: bool = True
    is_default: bool = False
    created_at: datetime
    updated_at: datetime


class SubscriptionPlanWrite(BaseModel):
    """Create/update body for a plan."""

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    price_cents: int = Field(default=0, ge=0)
    currency: str = Field(default="NZD", min_length=3, max_length=3)
    billing_period: BillingPeriod = BillingPeriod.MONTHLY
    monthly_token_allowance: int = Field(default=0, ge=0)
    max_children: int = Field(default=1, ge=0, le=50)
    model_profile_id: str | None = None
    features: list[str] = Field(default_factory=list, max_length=30)
    is_active: bool = True
    is_default: bool = False


class Subscription(BaseModel):
    """One user's subscription to a plan."""

    id: str
    user_id: str
    plan_id: str
    status: SubscriptionStatus = SubscriptionStatus.ACTIVE
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool = False
    notes: str = Field(default="", max_length=500)
    created_at: datetime
    updated_at: datetime


class SubscriptionWrite(BaseModel):
    """Assign or change a user's subscription."""

    plan_id: str = Field(min_length=1)
    status: SubscriptionStatus = SubscriptionStatus.ACTIVE
    cancel_at_period_end: bool = False
    notes: str = Field(default="", max_length=500)
    period_days: int | None = Field(default=None, ge=1, le=400)


class QuotaState(BaseModel):
    """Where a user sits against their plan's token allowance this period."""

    user_id: str
    plan_id: str | None = None
    plan_name: str | None = None
    allowance: int = 0
    used: int = 0
    remaining: int | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None
    exhausted: bool = False
    unmetered: bool = True
    access_blocked: bool = False
    block_reason: str | None = None


class UsageTotals(BaseModel):
    """Aggregated token spend for one grouping key."""

    key: str
    label: str = ""
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    credits: float = 0.0
    cost_usd: float = 0.0
    estimated_calls: int = 0


class UsageReport(BaseModel):
    """Overall AI spend plus the per-user, per-model and per-day breakdowns."""

    since: datetime
    until: datetime
    overall: UsageTotals
    by_user: list[UsageTotals] = Field(default_factory=list)
    by_model: list[UsageTotals] = Field(default_factory=list)
    by_surface: list[UsageTotals] = Field(default_factory=list)
    by_day: list[UsageTotals] = Field(default_factory=list)
