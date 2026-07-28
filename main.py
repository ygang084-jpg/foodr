from openai import OpenAI

from config import OPENROUTER_API_KEY

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)


def main():
    response = client.chat.completions.create(
        model="openai/gpt-4o-mini",
        messages=[{"role": "user", "content": "안녕! 잘 연결됐는지 한 문장으로 확인해줘."}],
    )
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()
