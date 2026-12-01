"""
MVP 的全部后端逻辑都在这个文件里（故意没分层，Day 7 再拆成 Controller-Service-Repository）。

一个请求的完整旅程：
  浏览器提交表单
    → config/urls.py 找到 create_order
    → create_order 读出病人信息
    → call_llm 同步调用 Claude（用户在这里干等 10-30 秒）
    → 结果存进内存字典 ORDERS
    → 返回 JSON 给浏览器显示
"""
import json

import anthropic
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

# ---------------------------------------------------------------------------
# "数据库"：就是一个 Python 字典。
# key = 订单 id，value = 订单内容。服务器一重启，这里就清空了（Day 3 解决）。
# ---------------------------------------------------------------------------
ORDERS = {}
NEXT_ID = 1

# Claude 客户端。不传 api_key 时，SDK 会自动读环境变量 ANTHROPIC_API_KEY，
# 而这个环境变量是 docker-compose.yml 的 env_file 从 .env 注入的。
# 所以代码里从头到尾看不到 key —— 这就是 "key 不写在代码里"。
client = anthropic.Anthropic()

MODEL = "claude-opus-5-5"


def index(request):
    """首页：返回 HTML 表单。"""
    return render(request, "orders/index.html")


def build_prompt(data):
    """把表单数据拼成给 LLM 的 prompt。care plan 的 4 个必需部分写死在这里。"""
    return f"""You are a clinical pharmacist at a specialty pharmacy.
Write a pharmacist care plan for ONE medication order, based on the data below.

Patient: {data.get("patient_first_name")} {data.get("patient_last_name")}
MRN: {data.get("patient_mrn")}
Referring provider: {data.get("provider_name")} (NPI {data.get("provider_npi")})
Primary diagnosis (ICD-10): {data.get("primary_diagnosis")}
Additional diagnoses: {data.get("additional_diagnoses")}
Medication: {data.get("medication_name")}
Medication history: {data.get("medication_history")}

Patient records:
{data.get("patient_records")}

The care plan MUST contain exactly these four sections, in this order:
1. Problem list / Drug therapy problems (DTPs)
2. Goals (SMART)
3. Pharmacist interventions / plan
4. Monitoring plan & lab schedule

Write in plain text (no markdown tables). Be concise and clinically specific."""


def call_llm(prompt):
    """
    同步调用 Claude：这一行会一直卡住，直到 LLM 写完（10-30 秒）。
    这期间这个请求什么都干不了 —— 记住这个感觉，Day 4 就是来解决它的。
    """
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        # effort 控制模型"想多深"：medium 在速度和质量之间折中
        output_config={"effort": "medium"},
        # 医疗内容偶尔会被安全分类器误拒；开启 fallback 后，
        # 被拒时 API 会自动换一个模型重试，不用我们自己处理
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": prompt}],
    )

    if response.stop_reason == "refusal":
        raise RuntimeError("LLM declined to generate this care plan")

    # response.content 是一个 block 列表（可能有 thinking、text 等），只取文字部分
    return "".join(block.text for block in response.content if block.type == "text")


@csrf_exempt  # MVP 先关掉 CSRF 检查，让前端 fetch 能直接 POST（上线前要处理）
def create_order(request):
    """POST /api/orders/ —— 提交病人信息，同步生成 care plan，一次性返回。"""
    global NEXT_ID

    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)

    # 1. 读取前端发来的 JSON（先不做任何验证 —— Day 8 再加）
    data = json.loads(request.body)

    # 2. 调用 LLM。只做最基本的保护：LLM 出错时不让服务器崩，
    #    也不把报错细节（可能含 PHI）返回给前端。完整的 error handling 在 Day 8。
    try:
        care_plan = call_llm(build_prompt(data))
    except (anthropic.APIError, RuntimeError):
        return JsonResponse({"error": "Care plan generation failed. Please try again."}, status=502)

    # 3. 存进内存字典
    order_id = NEXT_ID
    NEXT_ID += 1
    ORDERS[order_id] = {
        "id": order_id,
        "patient_name": f'{data.get("patient_first_name")} {data.get("patient_last_name")}',
        "medication_name": data.get("medication_name"),
        "care_plan": care_plan,
    }

    # 4. 返回给前端：订单 id + care plan 内容
    return JsonResponse(ORDERS[order_id], status=201)


# TODO (Step 7, 你自己写): get_order(request, order_id)
#   提示：你需要 ① 从 ORDERS 里按 id 找订单 ② 找不到时返回什么？③ 别忘了在 urls.py 注册
