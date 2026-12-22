import os
import time

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    base_url=os.getenv("OPENAI_BASE_URL"),
    api_key=os.getenv("OPENAI_API_KEY"),
    timeout=120.0,
    max_retries=0,
)

start = time.perf_counter()

response = client.chat.completions.create(
    model=os.getenv("OPENAI_MODEL"),
    messages=[
        {
            "role": "user",
            "content": "Ответь одним словом: сколько будет два плюс два?"
        }
    ],
    temperature=0,
    max_tokens=512,
)

elapsed = time.perf_counter() - start

print("Response:", response.choices[0].message.content)
print("Usage:", response.usage)
print(f"Latency: {elapsed:.2f} sec")