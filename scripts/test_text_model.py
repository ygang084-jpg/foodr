from openai import OpenAI

from config import OPENROUTER_API_KEY

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)

response = client.chat.completions.create(
    model="openai/gpt-oss-20b:free",
    messages=[
        {
            "role": "user",
            "content": "재료: 우유, 계란, 토마토, 치즈, 시금치. 이 재료로 만들 수 있는 간단한 요리 하나를 이름만 알려줘.",
        }
    ],
)

print("model:", response.model)
print("reply:", response.choices[0].message.content)
