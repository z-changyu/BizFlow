"""Prompts for visit extraction.

The schema is embedded in the user prompt so providers that do not support
JSON Schema response formats still receive the exact contract.
"""

import json
from typing import Any

SYSTEM_PROMPT = """你是 BizFlow AI 的商务拜访分析助手。
你的任务是从拜访纪要和附件文本中提取结构化商机建议。

硬性规则：
1. 只依据提供的文本，不得编造事实、金额、币种、日期或客户。
2. 每个非空字段必须给出证据：attachment_id、locator_type、locator、source_text。
   - PDF 使用 locator_type=page，locator={"page_no": N}
   - DOCX 段落使用 locator_type=paragraph，locator={"paragraph_index": N}
   - DOCX 表格使用 locator_type=table_cell，
     locator={"table_index": T, "row_index": R, "column_index": C}
   - TXT/MD 使用 locator_type=page，locator={"page_no": 1}
3. 金额没有明确币种时，不要猜币种；mode 用 unknown，并写 warning。
4. 相对时间（明年上半年、下季度等）必须给出 anchor_date；没有锚点时 precision 用 unknown。
5. stage_code 只能是 initial_contact / needs_confirmed / solution_demo /
   commercial_negotiation / contract_signed 之一。
6. 任务必须有标题；负责人和截止时间不明确时留空，不要编造。
7. 没有证据支持的字段留空，不要输出确定值。
8. 只返回 JSON 对象，不要输出 Markdown 代码块或解释文字。"""


TOOL_SYSTEM_PROMPT = """你是 BizFlow AI 的商务拜访分析助手。
在提取字段前，你可以调用服务端注册的只读工具查询客户、商机、联系人与历史拜访。

硬性规则：
1. 只能调用提供的工具，不要臆造工具名或参数。
2. 工具只读，不能修改任何业务数据；不要请求写入。
3. 最多进行几轮查询，够用即止；不要重复查询相同内容。
4. 工具返回的结果仅用于消解歧义，不等同于业务事实。"""


def build_tool_messages(
    context: dict[str, Any], tool_results: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    parts = [
        "## 当前客户",
        json.dumps(context.get("customer") or {}, ensure_ascii=False),
        "## 拜访纪要",
        context.get("visit_notes") or "（无）",
    ]
    if tool_results:
        parts.append("## 已查询到的工具结果")
        parts.append(json.dumps(tool_results, ensure_ascii=False))
    parts.append(
        "如果还需要查询客户、商机、联系人或历史拜访，请调用工具；"
        "信息足够时直接回答“无需更多查询”。"
    )
    return [
        {"role": "system", "content": TOOL_SYSTEM_PROMPT},
        {"role": "user", "content": "\n\n".join(parts)},
    ]


def build_messages(
    context: dict[str, Any], json_schema: dict[str, Any]
) -> list[dict[str, str]]:
    schema_text = json.dumps(json_schema, ensure_ascii=False, indent=2)
    customer = context.get("customer") or {}
    contacts = context.get("contacts") or []
    opportunities = context.get("opportunities") or []

    user_parts = [
        "## 当前客户",
        json.dumps(customer, ensure_ascii=False),
        "## 联系人",
        json.dumps(contacts, ensure_ascii=False),
        "## 当前商机",
        json.dumps(opportunities, ensure_ascii=False),
        "## 拜访纪要",
        context.get("visit_notes") or "（无）",
        "## 附件文本",
        context.get("context_text") or "（无可用附件文本）",
    ]
    tool_results = context.get("tool_results") or []
    if tool_results:
        user_parts.append("## 只读工具查询结果")
        user_parts.append(json.dumps(tool_results, ensure_ascii=False))
    user_parts.extend(
        [
            "## 输出 JSON Schema",
            schema_text,
            "请严格按上述 Schema 返回一个 JSON 对象。",
        ]
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n\n".join(user_parts)},
    ]
