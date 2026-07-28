import json
import re

from openai import OpenAI

from config import OPENROUTER_API_KEY

MODEL = "openai/gpt-oss-20b:free"
MAX_ATTEMPTS = 2
SUGGESTION_COUNT = 3

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)


class RecipeError(Exception):
    pass


def suggest_recipes(ingredients):
    prompt = (
        f"보유 재료: {', '.join(ingredients)}\n"
        f"이 재료를 최대한 활용해서 만들 수 있는 요리 {SUGGESTION_COUNT}가지를 추천해줘. "
        "가진 재료 위주로 추천하고, 새로 사야 하는 재료가 많은 요리는 피해줘.\n"
        "다른 설명이나 마크다운 코드블록 없이 아래 JSON 형식으로만 응답해:\n"
        '{"suggestions": [{"title": "요리명", "summary": "한 줄 설명"}, ...]}'
    )
    raw_text = _call_model(prompt)
    data = _try_json(raw_text)

    if isinstance(data, dict) and isinstance(data.get("suggestions"), list):
        suggestions = [
            {"title": str(item.get("title", "")).strip(), "summary": str(item.get("summary", "")).strip()}
            for item in data["suggestions"]
            if isinstance(item, dict) and item.get("title")
        ]
        if suggestions:
            return {"suggestions": suggestions}

    fallback = _fallback_suggestions(raw_text)
    if fallback:
        return {"suggestions": fallback}

    return {"suggestions": [], "raw_text": raw_text}


def get_recipe_detail(title, ingredients):
    prompt = (
        f"보유 재료: {', '.join(ingredients)}\n"
        f"선택한 요리: {title}\n"
        "이 요리의 상세 레시피를 알려줘. have에는 보유 재료 중 이 요리에 쓰이는 것만, "
        "need에는 보유 재료에 없어서 추가로 사야 하는 재료만 넣어줘.\n"
        "다른 설명이나 마크다운 코드블록 없이 아래 JSON 형식으로만 응답해:\n"
        "{"
        '"title": "요리명", "have": ["..."], "need": ["..."], '
        '"cook_time_min": 15, "difficulty": "쉬움|보통|어려움", "steps": ["단계1", "단계2"]'
        "}"
    )
    raw_text = _call_model(prompt)
    data = _try_json(raw_text)

    if isinstance(data, dict) and isinstance(data.get("steps"), list) and data["steps"]:
        return {
            "title": str(data.get("title", title)).strip() or title,
            "have": [str(x) for x in data.get("have", []) if str(x).strip()],
            "need": [str(x) for x in data.get("need", []) if str(x).strip()],
            "cook_time_min": data.get("cook_time_min"),
            "difficulty": data.get("difficulty"),
            "steps": [str(x) for x in data["steps"] if str(x).strip()],
        }

    steps = _fallback_steps(raw_text)
    if steps:
        return {
            "title": title,
            "have": [],
            "need": [],
            "cook_time_min": None,
            "difficulty": None,
            "steps": steps,
        }

    return {
        "title": title,
        "have": [],
        "need": [],
        "cook_time_min": None,
        "difficulty": None,
        "steps": [],
        "raw_text": raw_text,
    }


def _call_model(prompt):
    last_error = None
    for _ in range(MAX_ATTEMPTS):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.choices[0].message.content or ""
        except Exception as e:  # noqa: BLE001 - retry any transient failure
            last_error = e
    raise RecipeError(f"레시피 생성 요청이 실패했습니다: {last_error}")


def _try_json(raw_text):
    text = re.sub(r"^```(json)?|```$", "", raw_text.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


def _fallback_suggestions(raw_text):
    suggestions = []
    for line in raw_text.splitlines():
        match = re.match(r"^\s*(?:\d+[.)]|[-*•])\s*(.+)", line)
        if not match:
            continue
        item = match.group(1).strip()
        if not item:
            continue
        title, _, summary = item.partition(" - ")
        suggestions.append({"title": title.strip(), "summary": summary.strip()})
    return suggestions[:SUGGESTION_COUNT]


def _fallback_steps(raw_text):
    steps = []
    for line in raw_text.splitlines():
        match = re.match(r"^\s*(?:\d+[.)]|[-*•])\s*(.+)", line)
        if match:
            steps.append(match.group(1).strip())
    return steps
