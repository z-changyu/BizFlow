"""Seed rich synthetic demo data for P6, without calling any model."""

import asyncio
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import (
    Attachment,
    AttachmentPage,
    Contact,
    Customer,
    FollowupTask,
    MetricBaseline,
    Opportunity,
    OpportunityStageEvent,
    Team,
    User,
    Visit,
)
from app.scripts.seed import seed
from app.services.storage import build_object_key, save_bytes

DEMO_NOTE = "P6 FIXTURE 演示：客户确认需求，预算 80 万，计划明年上半年签约。"

CUSTOMER_SPECS = (
    ("华东制造", "智能制造", "上海", "sales@bizflow.dev", "华东组"),
    ("华北能源", "能源", "北京", "sales2@bizflow.dev", "华北组"),
    ("总部客户", "集团总部", "北京", "manager@bizflow.dev", "销售部"),
    ("云岭医疗", "医疗健康", "杭州", "sales@bizflow.dev", "华东组"),
    ("海川物流", "物流运输", "天津", "sales2@bizflow.dev", "华北组"),
    ("启明教育", "教育", "北京", "manager@bizflow.dev", "销售部"),
)

CONTACT_SPECS = {
    "华东制造": (
        ("王总", "总经理", "decision_maker", "wang@huadong.example"),
        ("李工", "技术总监", "technical", "li@huadong.example"),
    ),
    "华北能源": (
        ("赵总", "采购总监", "decision_maker", "zhao@huabei.example"),
        ("周工", "项目经理", "user", "zhou@huabei.example"),
    ),
    "总部客户": (
        ("陈总", "集团 CIO", "decision_maker", "chen@hq.example"),
        ("孙经理", "数字化负责人", "champion", "sun@hq.example"),
    ),
    "云岭医疗": (
        ("林院长", "院长", "decision_maker", "lin@yunling.example"),
        ("何主任", "信息科主任", "technical", "he@yunling.example"),
    ),
    "海川物流": (
        ("刘总", "运营总监", "decision_maker", "liu@haichuan.example"),
        ("吴经理", "调度经理", "user", "wu@haichuan.example"),
    ),
    "启明教育": (
        ("张校长", "校长", "decision_maker", "zhang@qiming.example"),
        ("郑老师", "信息中心", "technical", "zheng@qiming.example"),
    ),
}

VISIT_SPECS = (
    (
        "华东制造",
        2,
        "completed",
        "客户确认一期需求，预算约 80 万，计划 2027 年上半年签约。"
        "下一步安排方案演示。",
    ),
    ("华东制造", 18, "completed", "技术团队关注产线数据接入，要求补充接口清单和交付周期。"),
    ("华东制造", 41, "planned", "准备现场调研，确认设备型号与现有 MES 版本。"),
    ("华北能源", 6, "completed", "储能一期预算 100—120 万，采购要求下季度完成招标。"),
    ("华北能源", 27, "completed", "客户希望先做能源管理看板试点，再扩展到集团。"),
    ("华北能源", 63, "cancelled", "客户临时调整预算，拜访取消，待重新约时间。"),
    ("总部客户", 9, "completed", "集团数据中台项目进入商务谈判，关注统一权限和审计。"),
    ("总部客户", 33, "completed", "CIO 要求补充跨系统集成方案与安全合规说明。"),
    ("云岭医疗", 13, "completed", "影像平台已签约，安排实施启动会。"),
    ("云岭医疗", 55, "completed", "随访系统处于早期接触，先收集科室需求。"),
    ("海川物流", 22, "completed", "运输调度优化需求明确，预算尚未确认。"),
    ("启明教育", 38, "completed", "智慧校园项目暂停，等待客户内部预算批复。"),
)

OPPORTUNITY_SPECS = (
    ("华东制造", "智能产线升级", "needs_confirmed", "open", "single", 800000, None, None),
    ("华北能源", "储能一期", "solution_demo", "open", "range", None, 1000000, 1200000),
    ("总部客户", "集团数据中台", "commercial_negotiation", "open", "single", 2500000, None, None),
    ("云岭医疗", "影像平台", "contract_signed", "won", "single", 680000, None, None),
    ("海川物流", "运输调度优化", "initial_contact", "open", "unknown", None, None, None),
    ("启明教育", "智慧校园", "needs_confirmed", "on_hold", "single", 450000, None, None),
    ("华东制造", "设备预测性维护", "solution_demo", "open", "range", None, 500000, 700000),
    ("华北能源", "能源管理看板", "commercial_negotiation", "open", "single", 1200000, None, None),
    ("总部客户", "统一门户", "initial_contact", "lost", "unknown", None, None, None),
    ("云岭医疗", "随访系统", "initial_contact", "open", "single", 320000, None, None),
)

TASK_SPECS = (
    ("安排智能产线方案演示", "sales@bizflow.dev", 3, "open", "high"),
    ("补充储能一期接口清单", "sales2@bizflow.dev", -2, "open", "normal"),
    ("集团数据中台安全合规说明", "manager@bizflow.dev", 7, "open", "high"),
    ("影像平台实施启动会", "sales@bizflow.dev", -5, "done", "normal"),
    ("海川物流预算确认", "sales2@bizflow.dev", 10, "open", "normal"),
    ("启明教育预算跟进", "manager@bizflow.dev", 21, "open", "low"),
    ("华东制造现场调研", "sales@bizflow.dev", 1, "open", "high"),
    ("华北能源试点范围确认", "sales2@bizflow.dev", 14, "done", "normal"),
)


def _amount_fields(
    mode: str,
    value: int | None,
    minimum: int | None,
    maximum: int | None,
) -> dict:
    if mode == "unknown":
        return {
            "amount_mode": "unknown",
            "amount_value": None,
            "amount_min_value": None,
            "amount_max_value": None,
            "amount_currency": None,
            "amount_is_estimate": None,
        }
    if mode == "range":
        if minimum is None or maximum is None:
            raise ValueError("range 金额缺少上下限")
        return {
            "amount_mode": "range",
            "amount_value": None,
            "amount_min_value": Decimal(minimum),
            "amount_max_value": Decimal(maximum),
            "amount_currency": "CNY",
            "amount_is_estimate": True,
        }
    if value is None:
        raise ValueError("single 金额缺少数值")
    return {
        "amount_mode": "single",
        "amount_value": Decimal(value),
        "amount_min_value": None,
        "amount_max_value": None,
        "amount_currency": "CNY",
        "amount_is_estimate": True,
    }


def _close_fields(stage: str) -> dict:
    if stage == "initial_contact":
        return {
            "expected_close_start": None,
            "expected_close_end": None,
            "expected_close_precision": "unknown",
        }
    return {
        "expected_close_start": datetime(2027, 1, 1, tzinfo=UTC).date(),
        "expected_close_end": datetime(2027, 6, 30, tzinfo=UTC).date(),
        "expected_close_precision": "half_year",
    }


async def _get_or_create_customer(
    db, name: str, industry: str, region: str, owner: User, team: Team
) -> Customer:
    customer = (
        await db.execute(
            select(Customer).where(
                Customer.name == name,
                Customer.owner_user_id == owner.id,
            )
        )
    ).scalar_one_or_none()
    if customer is not None:
        if not customer.industry:
            customer.industry = industry
        if not customer.region:
            customer.region = region
        await db.flush()
        return customer
    customer = Customer(
        name=name,
        industry=industry,
        region=region,
        owner_user_id=owner.id,
        team_id=team.id,
        status="active",
        version=1,
    )
    db.add(customer)
    await db.flush()
    return customer


async def _get_or_create_contact(
    db, customer: Customer, name: str, title: str, role: str, email: str
) -> Contact:
    contact = (
        await db.execute(
            select(Contact).where(
                Contact.customer_id == customer.id,
                Contact.name == name,
            )
        )
    ).scalar_one_or_none()
    if contact is not None:
        return contact
    contact = Contact(
        customer_id=customer.id,
        name=name,
        title=title,
        decision_role=role,
        email=email,
    )
    db.add(contact)
    await db.flush()
    return contact


async def _get_or_create_visit(
    db,
    customer: Customer,
    contact: Contact | None,
    owner: User,
    days_ago: int,
    status: str,
    notes: str,
) -> Visit:
    marker = f"[DEMO] {notes}"
    visit = (
        await db.execute(select(Visit).where(Visit.raw_notes == marker))
    ).scalar_one_or_none()
    if visit is not None:
        return visit
    visit = Visit(
        customer_id=customer.id,
        primary_contact_id=contact.id if contact else None,
        owner_user_id=owner.id,
        team_id=customer.team_id,
        visit_at=datetime.now(UTC) - timedelta(days=days_ago),
        raw_notes=marker,
        status=status,
    )
    db.add(visit)
    await db.flush()
    return visit


async def _get_or_create_opportunity(
    db,
    customer: Customer,
    owner: User,
    name: str,
    stage: str,
    status: str,
    mode: str,
    value: int | None,
    minimum: int | None,
    maximum: int | None,
) -> Opportunity:
    opportunity = (
        await db.execute(
            select(Opportunity).where(
                Opportunity.customer_id == customer.id,
                Opportunity.name == name,
            )
        )
    ).scalar_one_or_none()
    if opportunity is not None:
        return opportunity
    opportunity = Opportunity(
        customer_id=customer.id,
        name=name,
        owner_user_id=owner.id,
        team_id=customer.team_id,
        stage_code=stage,
        status=status,
        version=1,
        **_amount_fields(mode, value, minimum, maximum),
        **_close_fields(stage),
    )
    db.add(opportunity)
    await db.flush()
    if stage != "initial_contact":
        db.add(
            OpportunityStageEvent(
                opportunity_id=opportunity.id,
                from_stage=None,
                to_stage="initial_contact",
                changed_by=owner.id,
                changed_at=datetime.now(UTC) - timedelta(days=45),
                change_reason="演示数据：进入初始接触",
            )
        )
    db.add(
        OpportunityStageEvent(
            opportunity_id=opportunity.id,
            from_stage="initial_contact" if stage != "initial_contact" else None,
            to_stage=stage,
            changed_by=owner.id,
            changed_at=datetime.now(UTC) - timedelta(days=12),
            change_reason="演示数据：阶段推进",
        )
    )
    return opportunity


async def _get_or_create_attachment(
    db, visit: Visit, index: int
) -> Attachment:
    filename = f"demo-visit-{index:02d}.txt"
    attachment = (
        await db.execute(
            select(Attachment).where(
                Attachment.visit_id == visit.id,
                Attachment.filename == filename,
            )
        )
    ).scalar_one_or_none()
    if attachment is not None:
        return attachment
    content = (
        f"拜访纪要 {index:02d}\n"
        "客户确认需求，预算约 80 万，计划 2027 年上半年签约。\n"
        "下一步：安排方案演示，补充接口清单。\n"
    ).encode()
    attachment_id = uuid.uuid4()
    object_key = build_object_key(visit.id, attachment_id, ".txt")
    save_bytes(object_key, content)
    attachment = Attachment(
        id=attachment_id,
        visit_id=visit.id,
        object_key=object_key,
        filename=filename,
        mime_type="text/plain",
        file_size=len(content),
        content_hash=hashlib.sha256(content).hexdigest(),
        parse_status="succeeded",
        parser_type="text",
        parse_report_json={
            "parser_type": "text",
            "parser_version": "1",
            "total_pages": 1,
            "parsed_pages": 1,
            "coverage": 1.0,
            "warnings": [],
        },
    )
    db.add(attachment)
    await db.flush()
    db.add(
        AttachmentPage(
            attachment_id=attachment.id,
            page_no=1,
            text=content.decode("utf-8"),
            char_count=len(content),
            ocr_used=False,
            parse_status="succeeded",
        )
    )
    return attachment


async def seed_demo() -> int:
    result = await seed()
    if result != 0:
        return result
    async with SessionLocal() as db:
        users = {
            user.email: user
            for user in (await db.execute(select(User))).scalars().all()
        }
        teams = {
            team.name: team
            for team in (await db.execute(select(Team))).scalars().all()
        }
        customers: dict[str, Customer] = {}
        contacts: dict[str, list[Contact]] = {}
        for name, industry, region, email, team_name in CUSTOMER_SPECS:
            customer = await _get_or_create_customer(
                db,
                name,
                industry,
                region,
                users[email],
                teams[team_name],
            )
            customers[name] = customer
            contacts[name] = []
            for contact_name, title, role, contact_email in CONTACT_SPECS[name]:
                contacts[name].append(
                    await _get_or_create_contact(
                        db,
                        customer,
                        contact_name,
                        title,
                        role,
                        contact_email,
                    )
                )

        visits: dict[str, Visit] = {}
        owner_by_customer = {
            spec[0]: users[spec[3]] for spec in CUSTOMER_SPECS
        }
        for index, (customer_name, days_ago, status, notes) in enumerate(
            VISIT_SPECS, start=1
        ):
            customer = customers[customer_name]
            visit = await _get_or_create_visit(
                db,
                customer,
                contacts[customer_name][0] if contacts[customer_name] else None,
                owner_by_customer[customer_name],
                days_ago,
                status,
                notes,
            )
            visits[f"{customer_name}-{index}"] = visit

        for index, spec in enumerate(VISIT_SPECS[:4], start=1):
            customer_name = spec[0]
            visit = visits[f"{customer_name}-{index}"]
            await _get_or_create_attachment(db, visit, index)

        opportunities: dict[str, Opportunity] = {}
        for (
            customer_name,
            name,
            stage,
            status,
            mode,
            value,
            minimum,
            maximum,
        ) in OPPORTUNITY_SPECS:
            customer = customers[customer_name]
            opportunity = await _get_or_create_opportunity(
                db,
                customer,
                owner_by_customer[customer_name],
                name,
                stage,
                status,
                mode,
                value,
                minimum,
                maximum,
            )
            opportunities[name] = opportunity

        opportunity_list = list(opportunities.values())
        opportunity_by_customer: dict[uuid.UUID, Opportunity] = {}
        for opportunity in opportunity_list:
            opportunity_by_customer.setdefault(
                opportunity.customer_id, opportunity
            )
        purposes = (
            "first_contact",
            "needs_confirmed",
            "solution_demo",
            "commercial_negotiation",
            "delivery_acceptance",
        )
        methods = ("onsite", "remote", "phone", "email")
        for index, visit in enumerate(visits.values()):
            linked_opportunity = opportunity_by_customer.get(visit.customer_id)
            if linked_opportunity is not None:
                visit.opportunity_id = linked_opportunity.id
            visit.purpose = purposes[index % len(purposes)]
            visit.method = methods[index % len(methods)]

        for index, (title, email, due_days, status, priority) in enumerate(
            TASK_SPECS, start=1
        ):
            key = f"demo-task-{index:02d}"
            existing = (
                await db.execute(
                    select(FollowupTask).where(
                        FollowupTask.idempotency_key == key
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                continue
            opportunity = opportunity_list[index % len(opportunity_list)]
            db.add(
                FollowupTask(
                    opportunity_id=opportunity.id,
                    assignee_id=users[email].id,
                    created_by=users["manager@bizflow.dev"].id,
                    due_at=datetime.now(UTC) + timedelta(days=due_days),
                    title=title,
                    status=status,
                    priority=priority,
                    idempotency_key=key,
                )
            )

        for baseline_key, baseline_value, unit, notes in (
            ("handoff_count", Decimal("12.5"), "次/周", "P6 演示基线：人工交接"),
            (
                "visit_to_opportunity_hours",
                Decimal("36"),
                "小时",
                "P6 演示基线：拜访到商机更新",
            ),
            (
                "hr_weekly_report_hours",
                Decimal("6.5"),
                "小时/周",
                "P6 演示基线：HR 周报耗时",
            ),
        ):
            baseline_existing = (
                await db.execute(
                    select(MetricBaseline).where(
                        MetricBaseline.metric_key == baseline_key,
                        MetricBaseline.notes == notes,
                    )
                )
            ).scalar_one_or_none()
            if baseline_existing is None:
                db.add(
                    MetricBaseline(
                        metric_key=baseline_key,
                        value=baseline_value,
                        unit=unit,
                        sample_size=4,
                        notes=notes,
                        created_by=users["hr@bizflow.dev"].id,
                    )
                )

        demo_visit = (
            await db.execute(
                select(Visit).where(Visit.raw_notes == DEMO_NOTE)
            )
        ).scalar_one_or_none()
        if demo_visit is None:
            demo_visit = Visit(
                customer_id=customers["华东制造"].id,
                opportunity_id=opportunities["智能产线升级"].id,
                purpose="needs_confirmed",
                method="onsite",
                owner_user_id=users["sales@bizflow.dev"].id,
                team_id=teams["华东组"].id,
                visit_at=datetime.now(UTC),
                raw_notes=DEMO_NOTE,
                status="completed",
            )
            db.add(demo_visit)
            await db.flush()
        else:
            demo_visit.opportunity_id = opportunities["智能产线升级"].id
            demo_visit.purpose = "needs_confirmed"
            demo_visit.method = "onsite"

        await db.commit()
        print(
            "demo data:",
            len(customers),
            "customers,",
            len(visits),
            "visits,",
            len(opportunities),
            "opportunities,",
            len(TASK_SPECS),
            "tasks",
        )
        print("demo fixture visit", demo_visit.id)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(seed_demo()))
