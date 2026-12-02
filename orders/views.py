"""
All of the MVP's backend logic lives in this one file (intentionally not layered;
on Day 7 we split it into Controller-Service-Repository).

The full journey of one request:
  Browser submits the form
    -> config/urls.py routes it to create_order
    -> create_order reads the patient info
    -> call_llm calls Claude synchronously (the user just waits 10-30 seconds)
    -> the result is stored in the in-memory dict ORDERS
    -> JSON is returned to the browser for display
"""
import json
import logging
import time

import anthropic
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

# One logger per module. __name__ == "orders.views", so every log line shows
# which file it came from. How the lines are formatted and where they go
# (terminal, file) is configured once in config/settings.py -> LOGGING.
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# The "database": just a Python dict.
# key = order id, value = order contents. It is wiped whenever the server
# restarts (fixed on Day 3).
# ---------------------------------------------------------------------------
ORDERS = {}
NEXT_ID = 1

# Claude client. With no api_key argument, the SDK reads the ANTHROPIC_API_KEY
# environment variable, which docker-compose.yml injects from .env via env_file.
# So the key never appears anywhere in the code - that's "keys don't go in code".
client = anthropic.Anthropic()

MODEL = "claude-opus-5-5"


def index(request):
    """Home page: return the HTML form."""
    return render(request, "orders/index.html")


def build_prompt(data):
    """Turn the form data into the LLM prompt. The 4 required care plan sections are hardcoded here."""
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
    Synchronous call to Claude: this line blocks until the LLM finishes writing
    (10-30 seconds). The request can't do anything else in the meantime -
    remember how that feels, because Day 4 is about fixing it.
    """
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        # effort controls how deeply the model thinks: medium balances speed and quality
        output_config={"effort": "medium"},
        # Medical content is occasionally declined by safety classifiers by mistake.
        # With fallback on, the API automatically retries on another model when
        # that happens, so we don't have to handle it ourselves.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": prompt}],
    )

    if response.stop_reason == "refusal":
        raise RuntimeError("LLM declined to generate this care plan")

    # response.content is a list of blocks (thinking, text, ...); keep only the text
    return "".join(block.text for block in response.content if block.type == "text")


@csrf_exempt  # MVP: CSRF check disabled so the frontend fetch can POST directly (must be handled before going live)
def create_order(request):
    """POST /api/orders/ - submit patient info, generate a care plan synchronously, return it in one response."""
    global NEXT_ID

    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)

    # 1. Read the JSON sent by the frontend (no validation yet - added on Day 8)
    data = json.loads(request.body)
    # Log only non-identifying info. Patient name/MRN are PHI and must never end up in logs.
    logger.info("Request received: medication=%s", data.get("medication_name"))

    # 2. Call the LLM. Only the most basic protection: if the LLM fails, the
    #    server doesn't crash, and error details (which may contain PHI) are
    #    not sent to the frontend. Full error handling comes on Day 8.
    logger.info("Calling LLM (%s)...", MODEL)
    start = time.time()
    try:
        care_plan = call_llm(build_prompt(data))
    except (anthropic.APIError, RuntimeError) as e:
        # Log the error type (not the message or patient data), so a failure is never silent
        logger.error("X. LLM call FAILED after %.1fs: %s", time.time() - start, type(e).__name__)
        return JsonResponse({"error": "Care plan generation failed. Please try again."}, status=502)
    logger.info("LLM returned after %.1fs (%d chars)", time.time() - start, len(care_plan))

    # 3. Store it in the in-memory dict
    order_id = NEXT_ID
    NEXT_ID += 1
    ORDERS[order_id] = {
        "id": order_id,
        "patient_name": f'{data.get("patient_first_name")} {data.get("patient_last_name")}',
        "medication_name": data.get("medication_name"),
        "care_plan": care_plan,
    }
    logger.info("Order %s created", order_id)
    # 4. Return the order id + care plan to the frontend
    return JsonResponse(ORDERS[order_id], status=201)


# TODO (Step 7, write this yourself): get_order(request, order_id)
#   Hints: (1) look up the order in ORDERS by id  (2) what should you return if it's not found?
#          (3) don't forget to register it in urls.py
def get_order(request, order_id):
    """GET /api/orders/<id> - get the order detail by order id."""
    if request.method != "GET":
        return JsonResponse({"error": "Use GET"}, status=405)
    
    logger.info("Get Order Request received. order id %s", order_id)
    order = ORDERS.get(order_id)
    if not order:
        logger.info("Order %s not found", order_id)
        return JsonResponse({"error": "the order id does not exist"}, status=404)
    return JsonResponse(order, status=200)
    
