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

tools = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Получить информацию о заказе клиента",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "Номер заказа"
                    },
                    "email": {
                        "type": "string",
                        "description": "Email клиента"
                    }
                },
                "required": ["order_id", "email"],
                "additionalProperties": False
            }
        }
    }
]

start = time.perf_counter()

response = client.chat.completions.create(
    model=os.getenv("OPENAI_MODEL"),
    messages=[
        {
            "role": "system",
            "content": (
                "Ты агент поддержки магазина онлайн-курсов. "
                "Для получения информации о заказе используй "
                "инструмент get_order."
            )
        },
        {
            "role": "user",
            "content": (
                "Проверь статус моего заказа A-102. "
                "Мой email test@example.com."
            )
        }
    ],
    tools=tools,
    tool_choice="auto",
    temperature=0,
    max_tokens=1024,
)

message = response.choices[0].message

print("Content:", message.content)
print("Tool calls:", message.tool_calls)
print("Finish reason:", response.choices[0].finish_reason)
print("Usage:", response.usage)
print(f"Latency: {time.perf_counter() - start:.2f} sec")