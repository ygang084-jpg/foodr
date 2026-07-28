import base64

from openai import OpenAI

from config import OPENROUTER_API_KEY

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)

with open("scripts/test_fridge.png", "rb") as f:
    b64 = base64.b64encode(f.read()).decode("utf-8")

response = client.chat.completions.create(
    model="google/gemma-4-26b-a4b-it:free",
    messages=[
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "이 이미지에 나열된 재료 목록을 읽어서 알려줘."},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                },
            ],
        }
    ],
)

print("model:", response.model)
print("reply:", response.choices[0].message.content)
