import json
import os
import re
from datetime import date

from sarvamai import SarvamAI


SYSTEM_PROMPT = """
You are TASKMATE AI, an assistant that turns a user's goal into a practical
task plan. Return only valid JSON with this exact shape:
{
  "summary": "short plan summary",
  "tasks": [
    {
      "title": "specific action",
      "priority": "low|medium|high",
      "estimated_minutes": 30,
      "deadline": null
    }
  ]
}

Create 3-8 concrete, actionable tasks. Keep titles under 120 characters.
Use estimated_minutes from 5 to 480. Use a deadline only when the user's goal
contains an explicit date or duration; otherwise use null.
"""


class SarvamConfigurationError(RuntimeError):
    pass


class SarvamResponseError(RuntimeError):
    pass


def _extract_json(content):
    content = content.strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError as error:
                raise SarvamResponseError(
                    "Sarvam returned an invalid JSON response."
                ) from error
        raise SarvamResponseError("Sarvam returned an invalid JSON response.")


def _validate_plan(plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("tasks"), list):
        raise SarvamResponseError("Sarvam returned an invalid task plan.")

    tasks = []
    for item in plan["tasks"][:8]:
        if not isinstance(item, dict):
            raise SarvamResponseError("Sarvam returned an invalid task.")

        title = str(item.get("title", "")).strip()
        priority = item.get("priority", "medium")
        try:
            estimated_minutes = int(item.get("estimated_minutes", 30))
        except (TypeError, ValueError):
            estimated_minutes = 30

        if not title or len(title) > 120:
            raise SarvamResponseError("Sarvam returned an invalid task title.")
        if priority not in {"low", "medium", "high"}:
            priority = "medium"
        if estimated_minutes < 5 or estimated_minutes > 480:
            estimated_minutes = 30

        deadline = item.get("deadline")
        if deadline is not None:
            try:
                date.fromisoformat(deadline)
            except (TypeError, ValueError):
                deadline = None

        tasks.append(
            {
                "title": title,
                "priority": priority,
                "estimated_minutes": estimated_minutes,
                "deadline": deadline,
            }
        )

    if not tasks:
        raise SarvamResponseError("Sarvam did not generate any tasks.")

    return {
        "summary": str(plan.get("summary", "Here is your task plan."))[:500],
        "tasks": tasks,
    }


def generate_task_plan(goal, client=None):
    api_key = os.environ.get("SARVAM_API_KEY")
    if not api_key:
        raise SarvamConfigurationError(
            "SARVAM_API_KEY is not configured on the server."
        )

    if client is None:
        client = SarvamAI(api_subscription_key=api_key)

    response = client.chat.completions(
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": goal},
        ],
        model=os.environ.get("SARVAM_MODEL", "sarvam-105b"),
        temperature=0.2,
        reasoning_effort=None,
        max_tokens=1200,
        response_format={"type": "json_object"},
    )

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError) as error:
        raise SarvamResponseError(
            "Sarvam returned a malformed response."
        ) from error
    if not content:
        raise SarvamResponseError("Sarvam returned an empty response.")

    return _validate_plan(_extract_json(content))
