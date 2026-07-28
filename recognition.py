import base64
import json
import re

from openai import OpenAI

from config import OPENROUTER_API_KEY

MODEL = "google/gemma-4-26b-a4b-it:free"
MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png"}
MAX_ATTEMPTS = 2
MAX_INGREDIENTS = 5

PROMPT = (
    f"이 이미지에 보이는 식재료 중 가장 대표적인(눈에 잘 띄고 양이 많은) {MAX_INGREDIENTS}개만 찾아서 JSON으로만 응답해. "
    f'형식은 정확히 {{"ingredients": ["재료1", "재료2", ...]}} 이어야 하고, 최대 {MAX_INGREDIENTS}개를 넘지 않게 하고, '
    "다른 설명이나 마크다운 코드블록 없이 JSON 객체만 출력해."
)

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)


class RecognitionError(Exception):
    pass


def recognize_ingredients(image_bytes, mime_type):
    if mime_type not in ALLOWED_MIME_TYPES:
        raise RecognitionError("JPEG 또는 PNG 이미지만 지원합니다.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise RecognitionError("이미지 크기는 5MB를 초과할 수 없습니다.")

    data_uri = _to_data_uri(image_bytes, mime_type)

    last_error = None
    for _ in range(MAX_ATTEMPTS):
        try:
            raw_text = _call_model(data_uri)
            return _parse_ingredients(raw_text)
        except Exception as e:  # noqa: BLE001 - retry any transient failure
            last_error = e
    raise RecognitionError(f"이미지 인식 요청이 실패했습니다: {last_error}")


def _to_data_uri(image_bytes, mime_type):
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    return f"data:{mime_type};base64,{b64}"


def _call_model(data_uri):
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": PROMPT},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            }
        ],
    )
    return response.choices[0].message.content or ""


def _parse_ingredients(raw_text):
    ingredients = _try_json(raw_text)
    if ingredients is None:
        ingredients = _fallback_parse(raw_text)
    return _clean(ingredients)


def _try_json(raw_text):
    text = re.sub(r"^```(json)?|```$", "", raw_text.strip(), flags=re.MULTILINE).strip()
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    if isinstance(data, dict) and isinstance(data.get("ingredients"), list):
        return [str(item) for item in data["ingredients"]]
    if isinstance(data, list):
        return [str(item) for item in data]
    return None


def _fallback_parse(raw_text):
    items = []
    for line in raw_text.splitlines():
        match = re.match(r"^\s*[-*•]\s*(.+)", line)
        if match:
            items.append(match.group(1))
    return items


def _clean(ingredients):
    cleaned = []
    seen = set()
    for item in ingredients:
        name = re.sub(r"\s*\([^)]*\)", "", item).strip(" -*•").strip()
        if name and name not in seen:
            seen.add(name)
            cleaned.append(name)
        if len(cleaned) >= MAX_INGREDIENTS:
            break
    return cleaned
