# apps/ai_service/utils.py
import os
import requests
from typing import List, Dict
from django.contrib.auth import get_user_model
from apps.gso_requests.models import ServiceRequest, TaskReport
from apps.gso_reports.models import WorkAccomplishmentReport

User = get_user_model()

# -------------------------------
# Local AI Model Config
# -------------------------------
AI_API_URL = os.getenv("AI_API_URL", "http://127.0.0.1:8001/v1/generate")
AI_API_KEY = os.getenv("AI_API_KEY", "mysecretkey")

# -------------------------------
# Query Local Private Model
# -------------------------------
def query_local_ai(prompt: str) -> str:
    """
    Send a prompt to the local private AI server (Flan-T5 model)
    and return the generated text.
    """
    try:
        response = requests.post(
            AI_API_URL,
            headers={
                "Content-Type": "application/json",
                "x-api-key": AI_API_KEY,
            },
            json={"prompt": prompt},
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()
        return data.get("result", "").strip()
    except Exception as e:
        return f"[AI Error] {e}"
    


def get_user_by_identifier(identifier: str):

    if not identifier:
        return None

    try:
        # Try username first
        return User.objects.get(username__iexact=identifier)
    except User.DoesNotExist:
        pass

    try:
        # Try email
        return User.objects.get(email__iexact=identifier)
    except User.DoesNotExist:
        pass

    # Optional: search by full name (first + last)
    qs = User.objects.filter(
        first_name__iexact=identifier.split(" ")[0],
        last_name__iexact=" ".join(identifier.split(" ")[1:]),
    )
    return qs.first() if qs.exists() else None


# -------------------------------
# Enhanced WAR Description Generator
# -------------------------------
def generate_war_description(request_obj: ServiceRequest) -> str:

    try:
        unit_name = request_obj.unit.name if request_obj.unit else "GSO Team"

        requestor_description = (
            request_obj.description.strip() if request_obj.description else "No description provided."
        )

        task_reports = TaskReport.objects.filter(request=request_obj)
        report_texts = [r.report_text.strip() for r in task_reports if r.report_text.strip()]
        reports_str = "\n".join([f"- {txt}" for txt in report_texts]) or "No personnel reports available."

        department_name = request_obj.department if request_obj.department else "the designated office"

        prompt = (
            "Generate a Work Accomplishment Report (WAR).\n\n"
            "HARD RULES:\n"
            "- ONE sentence only.\n"
            "- Maximum 10–12 words.\n"
            "- Use ONLY words or phrases that appear EXACTLY in the request description or personnel reports.\n"
            "- You may NOT combine words to form new phrases that do not exist in the input.\n"
            "- The phrase 'Electrical Department' must not appear unless it exists exactly in the input.\n"
            "- NO added words, NO expansions, NO inferences.\n"
            "- NO pronouns and NO names.\n"
            "- Start with an action verb; if none exist, use 'Completed'.\n"
            "- Use the EXACT department/office text as provided and NOTHING else.\n"
            "- If information is missing, leave it out instead of inventing.\n\n"
            f"Department/Office: {department_name}\n"
            f"Request description:\n{requestor_description}\n"
            f"Personnel reports:\n{reports_str}\n\n"
            "Output ONE short sentence using only the given words, and do not create new phrases."
        )

        return query_local_ai(prompt).strip()

    except Exception as e:
        return f"[AI Error] Failed to generate WAR: {e}"

# -------------------------------
# IPMT Summary Generator (Improved)
# -------------------------------
def generate_ipmt_summary_sync(report_ids: List[int]) -> Dict[str, str]:

    wars = WorkAccomplishmentReport.objects.filter(id__in=report_ids)

    groups: Dict[str, List[str]] = {}
    for w in wars:
        indicator = w.success_indicator.code if w.success_indicator else "General"
        desc = (w.description or "").strip()
        if not desc:
            continue
        groups.setdefault(indicator, []).append(desc)

    results: Dict[str, str] = {}
    for indicator, descriptions in groups.items():
        if not descriptions:
            results[indicator] = f"No accomplishments recorded for indicator: {indicator}."
            continue

        activities_text = "\n".join([f"- {desc}" for desc in descriptions])
        prompt = (
            f"Summarize the following work accomplishments for the success indicator '{indicator}':\n\n"
            f"{activities_text}\n\n"
            "Write ONE concise sentence describing what the assigned personnel/unit did. "
            "Do NOT mention requestors. "
            "Do NOT include names. "
            "Use active voice and formal government style. "
            "Keep it clear, specific, and professional."
        )

        remark = query_local_ai(prompt).strip()
        results[indicator] = remark

    return results