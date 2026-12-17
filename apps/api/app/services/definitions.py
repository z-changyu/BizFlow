"""Metric definitions, formulas and data sources shown on the dashboard.

The dashboard must be auditable: every number needs a formula, a source table
and its exclusions, so readers never have to guess what a rate contains.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.config import settings
from app.schemas.dashboard import DashboardDefinitions, MetricDefinitionOut
from app.services.goals import METRIC_DEFINITIONS
from app.services.visit_effectiveness import DEFINITION_VERSION as VISIT_VERSION

DEFINITION_VERSION = "dashboard-definitions-v1"
BUSINESS_VERSION = "business-metrics-v1"
GOALS_VERSION = "goals-v1"


@dataclass(frozen=True)
class Definition:
    key: str
    module: str
    label: str
    formula: str
    source: str
    exclusions: str | None = None


STATIC_DEFINITIONS: tuple[Definition, ...] = (
    Definition(
        key="visit_trend",
        module="经营指标",
        label="拜访趋势",
        formula="按拜访日期逐日统计拜访条数；无拜访的日期补 0（真实为零，不是缺失）",
        source="visits.visit_at",
        exclusions="已软删除的拜访不计入",
    ),
    Definition(
        key="stage_distribution",
        module="经营指标",
        label="阶段分布与商机金额",
        formula="按阶段统计商机条数与金额合计；区间金额取 (最小值+最大值)/2",
        source="opportunities.stage_code / amount_*",
        exclusions="金额未填写的商机不计入合计，单独统计为「待确认」",
    ),
    Definition(
        key="stage_dwell",
        module="经营指标",
        label="阶段平均停留",
        formula="从进入阶段到离开阶段的平均天数，按样本数加权；无事件时按创建时间至今计算",
        source="opportunity_stage_events + opportunities.created_at",
        exclusions="已软删除的商机不计入",
    ),
    Definition(
        key="task_overdue_rate",
        module="经营指标",
        label="任务逾期率",
        formula="逾期待办数 ÷ 待办总数；分母为 0 时无定义，显示「—」而不是 0%",
        source="followup_tasks.status / due_at",
    ),
    Definition(
        key="team_aggregate",
        module="经营指标",
        label="团队聚合",
        formula="按团队统计成员、拜访、商机、金额与逾期任务",
        source="teams / users / visits / opportunities / followup_tasks",
        exclusions="仅经理及以上数据范围可见；个人视角返回空列表",
    ),
    Definition(
        key="effective_visit_rate",
        module="拜访效能",
        label="有效拜访率",
        formula="产生已确认进展的拜访数 ÷ 已完成拜访数",
        source="visits + opportunity_stage_events + opportunity_history",
        exclusions="只统计 status=completed 的拜访；无关联商机的拜访不进入进展层",
    ),
    Definition(
        key="push_rate",
        module="拜访效能",
        label="重复拜访推动率",
        formula=(
            "有进展的重复拜访组 ÷ 重复拜访组总数；"
            "重复拜访组＝同一客户+商机+负责人 ≥2 次已完成拜访"
        ),
        source="visits + 进展事件",
        exclusions="分母为 0 时无定义，显示「—」",
    ),
    Definition(
        key="coverage_rate",
        module="拜访效能",
        label="客户覆盖率",
        formula="被拜访过的客户数 ÷ 负责的活跃客户数",
        source="visits + customers（status=active）",
        exclusions="已软删除客户不计入分母",
    ),
    Definition(
        key="opportunity_coverage_rate",
        module="拜访效能",
        label="拜访商机覆盖率",
        formula="已关联商机的拜访数 ÷ 已完成拜访数",
        source="visits.opportunity_id",
    ),
    Definition(
        key="data_quality",
        module="拜访效能",
        label="数据质量",
        formula="统计缺商机关联、缺目的、缺方式、缺金额、缺签约时间与长期未跟进的条数",
        source="visits / opportunities",
        exclusions="这些缺口会直接影响覆盖率与推动率，解读指标前先看这一块",
    ),
    Definition(
        key="hr_whitelist",
        module="HR 视图",
        label="HR 白名单聚合",
        formula="仅返回团队、人数、拜访/商机数量、阶段分布与任务率",
        source="teams / users / visits / opportunities / followup_tasks",
        exclusions="不含金额与客户敏感信息；拜访+商机 < 3 的团队被抑制并计数",
    ),
)

NOTES: tuple[str, ...] = (
    "缺失值不补零：未知或无分母的指标显示「—」，真实的 0 才显示 0。",
    "部分数据缺失时合计只含已填写部分，并标注「（不完整）」。",
    "金额单位与币种取自系统配置；万位以下按原值显示。",
    "时间进度包含数据更新当日；达成率不低于时间进度记为「进展良好」。",
    "同比＝本期值 ÷ 上一周期值 − 1；上一周期无数据或为 0 时显示「无同比」。",
)


def _goal_definitions() -> tuple[Definition, ...]:
    return tuple(
        Definition(
            key=f"goal_{item.key}",
            module="目标与时间进度",
            label=item.label,
            formula=item.formula,
            source=item.source,
            exclusions="目标值来自 metric_targets，按周期与范围精确匹配，不做跨范围回退",
        )
        for item in METRIC_DEFINITIONS
    )


def dashboard_definitions() -> DashboardDefinitions:
    items = [
        MetricDefinitionOut(
            key=item.key,
            module=item.module,
            label=item.label,
            formula=item.formula,
            source=item.source,
            exclusions=item.exclusions,
        )
        for item in (*STATIC_DEFINITIONS, *_goal_definitions())
    ]
    return DashboardDefinitions(
        definition_version=DEFINITION_VERSION,
        generated_at=datetime.now(UTC),
        currency=settings.llm_cost_currency,
        amount_unit="元（≥1 万显示为「万」）",
        versions={
            "business": BUSINESS_VERSION,
            "visit_effectiveness": VISIT_VERSION,
            "goals": GOALS_VERSION,
        },
        notes=list(NOTES),
        items=items,
    )
