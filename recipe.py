import json
import re

from openai import OpenAI

from config import OPENROUTER_API_KEY

MODEL = "openai/gpt-oss-20b:free"
MAX_ATTEMPTS = 3
CUISINES = ["한식", "중식", "양식"]
LANGUAGE_RULE = "모든 응답(요리명, 설명, 조리 순서 등)은 한국어(한글)로만 작성해. 일본어, 중국어, 영어, 러시아어 등 다른 언어나 문자를 절대 섞지 마."
# raw JSON 텍스트 전체를 볼 때 쓰는 패턴: 일본어(가나)/한자/그리스어/러시아어 등
# "명백히 외국어 문장"만 감지한다. ("title" 같은 JSON 키 자체가 영어라서, 값이 아니라
# 전체 텍스트에 영어까지 금지하면 매번 재시도가 걸려버린다.)
FORBIDDEN_SCRIPT_RAW = re.compile(
    "[" "぀-ヿ" "一-鿿" "Ͱ-Ͽ" "Ѐ-ӿ" "]+"
)
# 파싱된 값(제목/설명/조리 순서 등) 하나하나를 다듬을 때 쓰는 패턴: 한글/숫자/기본 문장부호가
# 아닌 문자는 전부 제거한다(화이트리스트 방식) — 모델이 어떤 낯선 문자를 섞어도 걸러내기 위함.
FORBIDDEN_SCRIPT_VALUE = re.compile(
    "[^" "가-힣" "ㄱ-ㆎ" "0-9\\s.,()~%\\-'\"·/:!?" "]+"
)

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)


class RecipeError(Exception):
    pass


def suggest_recipes(ingredients):
    cuisine_list = ", ".join(CUISINES)
    prompt = (
        f"보유 재료: {', '.join(ingredients)}\n"
        f"이 재료를 최대한 활용해서 만들 수 있는 요리를 {cuisine_list} 카테고리별로 각각 하나씩, "
        f"총 {len(CUISINES)}가지 추천해줘. 가진 재료 위주로 추천하고, 새로 사야 하는 재료가 많은 요리는 피해줘.\n"
        f"{LANGUAGE_RULE}\n"
        "다른 설명이나 마크다운 코드블록 없이 아래 JSON 형식으로만 응답해:\n"
        '{"suggestions": [{"cuisine": "한식|중식|양식", "title": "요리명", "summary": "한 줄 설명"}, ...]}'
    )
    raw_text = _call_model(prompt)
    data = _try_json(raw_text)

    if isinstance(data, dict) and isinstance(data.get("suggestions"), list):
        suggestions = [
            {
                "cuisine": str(item.get("cuisine", "")).strip() or _cuisine_by_index(i),
                "title": _sanitize(str(item.get("title", "")).strip()),
                "summary": _sanitize(str(item.get("summary", "")).strip()),
            }
            for i, item in enumerate(data["suggestions"])
            if isinstance(item, dict) and item.get("title")
        ]
        if suggestions:
            return {"suggestions": suggestions}

    fallback = _fallback_suggestions(raw_text)
    if fallback:
        return {"suggestions": fallback}

    return {"suggestions": [], "raw_text": raw_text}


def _cuisine_by_index(i):
    return CUISINES[i] if i < len(CUISINES) else "기타"


def get_recipe_detail(title, ingredients):
    prompt = (
        f"보유 재료: {', '.join(ingredients)}\n"
        f"선택한 요리: {title}\n"
        "이 요리의 상세 레시피를 알려줘. have에는 보유 재료 중 이 요리에 쓰이는 것만, "
        "need에는 보유 재료에 없어서 추가로 사야 하는 재료만 넣어줘.\n"
        f"{LANGUAGE_RULE}\n"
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
            "title": _sanitize(str(data.get("title", title)).strip()) or title,
            "have": [_sanitize(str(x)) for x in data.get("have", []) if str(x).strip()],
            "need": [_sanitize(str(x)) for x in data.get("need", []) if str(x).strip()],
            "cook_time_min": data.get("cook_time_min"),
            "difficulty": _sanitize(str(data.get("difficulty", ""))) or data.get("difficulty"),
            "steps": [_sanitize(str(x)) for x in data["steps"] if str(x).strip()],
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
    best_effort = None
    for _ in range(MAX_ATTEMPTS):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.choices[0].message.content or ""
        except Exception as e:  # noqa: BLE001 - retry any transient failure
            last_error = e
            continue

        if not FORBIDDEN_SCRIPT_RAW.search(text):
            return text
        # 일본어/한자/러시아어 등이 섞여 나오면 다시 요청한다.
        best_effort = text

    if best_effort is not None:
        return best_effort
    raise RecipeError(f"레시피 생성 요청이 실패했습니다: {last_error}")


def _sanitize(text):
    cleaned = FORBIDDEN_SCRIPT_VALUE.sub("", text)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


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

        cuisine = None
        for c in CUISINES:
            prefix_match = re.match(rf"^\[?{c}\]?[:\-]?\s*(.+)", item)
            if prefix_match:
                cuisine = c
                item = prefix_match.group(1).strip()
                break

        title, _, summary = item.partition(" - ")
        suggestions.append({
            "cuisine": cuisine or _cuisine_by_index(len(suggestions)),
            "title": _sanitize(title.strip()),
            "summary": _sanitize(summary.strip()),
        })
    return suggestions[: len(CUISINES)]


def _fallback_steps(raw_text):
    steps = []
    for line in raw_text.splitlines():
        match = re.match(r"^\s*(?:\d+[.)]|[-*•])\s*(.+)", line)
        if match:
            steps.append(_sanitize(match.group(1).strip()))
    return steps
