"""
All of the MVP's backend logic lives in this one file (intentionally not layered;
on Day 7 we split it into Controller-Service-Repository).

The full journey of one request:
  Browser submits the form
    -> config/urls.py routes it to create_order
    -> create_order reads the patient info
    -> Patient / Provider / Order / CarePlan rows are saved to PostgreSQL
    -> call_llm calls Claude synchronously (the user just waits 10-30 seconds)
    -> the CarePlan row is updated to "completed" (or "failed")
    -> JSON is returned to the browser for display
"""
import json
import logging
import time

import anthropic
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from .models import CarePlan, Order, Patient, Provider

# One logger per module. __name__ == "orders.views", so every log line shows
# which file it came from. How the lines are formatted and where they go
# (terminal, file) is configured once in config/settings.py -> LOGGING.
logger = logging.getLogger(__name__)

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
Date of birth: {data.get("patient_dob")}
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


def split_list(value):
    """'I10, K21.9' -> ['I10', 'K21.9']. The form sends lists as comma-separated text."""
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def order_to_dict(order):
    """The JSON shape returned to the frontend for one order."""
    return {
        "id": order.id,
        "patient_name": f"{order.patient.first_name} {order.patient.last_name}",
        "medication_name": order.medication_name,
        "status": order.care_plan.status,
        "care_plan": order.care_plan.content,
    }


@csrf_exempt  # MVP: CSRF check disabled so the frontend fetch can POST directly (must be handled before going live)
def create_order(request):
    """POST /api/orders/ - save the order, generate a care plan synchronously, return it in one response."""
    if request.method != "POST":
        return JsonResponse({"error": "Use POST"}, status=405)

    # 1. Read the JSON sent by the frontend (no validation yet - added on Day 8)
    data = json.loads(request.body)
    # Log only non-identifying info. Patient name/MRN are PHI and must never end up in logs.
    logger.info("Request received: medication=%s", data.get("medication_name"))

    # 2. Save everything to the database in ONE transaction: either all four rows
    #    are written, or none are. Without it, a crash halfway could leave a
    #    Patient row with no Order, or an Order with no CarePlan.
    with transaction.atomic():
        # get_or_create: look the row up by its unique business key; create it only
        # if it doesn't exist yet. A returning patient reuses the same row, so one
        # patient -> many orders. `defaults` are only used when creating.
        # TODO (Day 8): same MRN/NPI but a different name should be an error, not silently ignored.
        patient, _ = Patient.objects.get_or_create(
            mrn=data.get("patient_mrn"),
            defaults={
                "first_name": data.get("patient_first_name"),
                "last_name": data.get("patient_last_name"),
                "date_of_birth": data.get("patient_dob"),  # "YYYY-MM-DD" string; Django parses it
            },
        )
        provider, _ = Provider.objects.get_or_create(
            npi=data.get("provider_npi"),
            defaults={"name": data.get("provider_name")},
        )
        order = Order.objects.create(
            patient=patient,
            provider=provider,
            medication_name=data.get("medication_name"),
            primary_diagnosis=data.get("primary_diagnosis"),
            additional_diagnoses=split_list(data.get("additional_diagnoses")),
            medication_history=split_list(data.get("medication_history")),
            patient_records=data.get("patient_records", ""),
        )
        care_plan = CarePlan.objects.create(order=order)  # status defaults to "pending"
    logger.info("Order %s saved, care plan %s pending", order.id, care_plan.id)

    # 3. Call the LLM - deliberately OUTSIDE the transaction. A transaction holds
    #    database locks/connections; holding them for a 30-second network call
    #    would block other requests.
    care_plan.status = CarePlan.Status.PROCESSING
    care_plan.save(update_fields=["status", "updated_at"])
    logger.info("Calling LLM (%s) for order %s...", MODEL, order.id)
    start = time.time()
    try:
        content = call_llm(build_prompt(data))
    except (anthropic.APIError, RuntimeError) as e:
        # Record the failure in the DB so the order isn't stuck in "processing" forever.
        care_plan.status = CarePlan.Status.FAILED
        care_plan.save(update_fields=["status", "updated_at"])
        # Log the error type (not the message or patient data), so a failure is never silent
        logger.error("LLM call FAILED for order %s after %.1fs: %s",
                     order.id, time.time() - start, type(e).__name__)
        return JsonResponse(
            {"id": order.id, "status": care_plan.status,
             "error": "Care plan generation failed. Please try again."},
            status=502,
        )
    logger.info("LLM returned after %.1fs (%d chars)", time.time() - start, len(content))

    # 4. Save the result and mark the care plan as done
    care_plan.content = content
    care_plan.status = CarePlan.Status.COMPLETED
    care_plan.save(update_fields=["content", "status", "updated_at"])
    logger.info("Order %s completed", order.id)

    return JsonResponse(order_to_dict(order), status=201)


def get_order(request, order_id):
    """GET /api/orders/<id> - get the order detail by order id."""
    if request.method != "GET":
        return JsonResponse({"error": "Use GET"}, status=405)

    logger.info("Get Order Request received. order id %s", order_id)
    try:
        order = Order.objects.get(id=order_id)
    except Order.DoesNotExist:
        # Only catch "no row with this id". Any other exception is a real bug
        # and should surface as a 500, not be disguised as a 404.
        logger.info("Order %s not found", order_id)
        return JsonResponse({"error": "the order id does not exist"}, status=404)

    order_json = order_to_dict(order)
    return JsonResponse(order_json, status=200)