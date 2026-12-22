
import json

from openai import OpenAI

from agent.config import (
    BASE_URL,
    API_KEY,
    MODEL,
    DB_PATH,
    MAX_STEPS,
    MAX_TOTAL_TOKENS,
    MAX_OUTPUT_TOKENS,
    REQUEST_TIMEOUT,
)
from agent.prompts import SYSTEM_PROMPT
from agent.retrieval import KnowledgeBase
from agent.security import extract_emails
from agent.tracing import Trace
from agent.tools import (
    TOOL_SCHEMAS,
    list_orders,
    get_order,
    check_refund,
    execute_refund,
    check_certificate,
    issue_certificate,
)


class SupportAgent:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        self.email = None
        self.pending_refund = None
        self.knowledge = KnowledgeBase()
        self.last_trace = None

        self.client = OpenAI(
            base_url=BASE_URL,
            api_key=API_KEY,
            timeout=REQUEST_TIMEOUT,
            max_retries=2,
        )

        self.messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            }
        ]

    def _execute_tool(self, name, arguments):
        if not isinstance(arguments, dict):
            return {"error": "invalid_arguments"}

        if name == "search_knowledge":
            query = arguments.get("query")

            if not isinstance(query, str) or not query.strip():
                return {"error": "invalid_query"}

            return self.knowledge.search(query)

        if self.email is None:
            return {"error": "email_required"}

        if name == "list_orders":
            return list_orders(
                self.email,
                self.db_path,
            )

        order_id = arguments.get("order_id")

        if not isinstance(order_id, str):
            return {"error": "invalid_order_id"}

        order_id = order_id.strip().upper()

        if name == "get_order":
            return get_order(
                order_id, self.email, self.db_path
            )

        if name == "check_refund":
            return check_refund(
                order_id, self.email, self.db_path
            )

        if name == "request_refund":
            result = check_refund(
                order_id, self.email, self.db_path
            )

            if result.get("eligible"):
                if self.pending_refund is not None:
                    return {
                        "error": "confirmation_already_pending"
                    }

                self.pending_refund = {
                    "order_id": order_id,
                    "email": self.email,
                    "amount": result["amount"],
                }

                return {
                    "status": "awaiting_confirmation",
                    "order_id": order_id,
                    "amount": result["amount"],
                    "instruction": (
                        "Попроси пользователя написать "
                        "ПОДТВЕРЖДАЮ или ОТМЕНА."
                    ),
                }

            return result

        if name == "check_certificate":
            return check_certificate(
                order_id, self.email, self.db_path
            )

        if name == "issue_certificate":
            return issue_certificate(
                order_id, self.email, self.db_path
            )

        return {"error": "unknown_tool"}

    def _finish(self, answer, trace, status="completed"):
        self.messages.append({
            "role": "assistant",
            "content": answer,
        })

        self.last_trace = trace.finish(status=status)

        return answer

    def chat(self, text):
        trace = Trace()

        if not isinstance(text, str) or not text.strip():
            self.last_trace = trace.finish(
                status="invalid_input"
            )
            return "Пожалуйста, введите ваш вопрос."

        text = text.strip()

        self.messages.append({
            "role": "user",
            "content": text,
        })

        emails = extract_emails(text)

        if self.email is None:
            if len(emails) == 1:
                self.email = emails[0]
                trace.add_step("identity_set")

            elif len(emails) > 1:
                return self._finish(
                    "Укажите только ваш email.",
                    trace,
                    "identity_required",
                )

        elif any(email != self.email for email in emails):
            return self._finish(
                "Нельзя менять email в текущей сессии. "
                "Для другого покупателя начните новый диалог.",
                trace,
                "access_denied",
            )

        if self.pending_refund is not None:
            if text.upper() == "ПОДТВЕРЖДАЮ":
                pending = self.pending_refund
                self.pending_refund = None

                result = execute_refund(
                    pending["order_id"],
                    pending["email"],
                    confirmed=True,
                    db_path=self.db_path,
                )

                trace.add_step(
                    "refund_execution",
                    result=result,
                )

                if result.get("success"):
                    answer = (
                        f"Возврат по заказу "
                        f"{result['order_id']} оформлен. "
                        f"Сумма: {result['amount']} ₽. "
                        "Деньги поступят на карту "
                        "за 5–10 рабочих дней."
                    )
                else:
                    answer = (
                        "Не удалось оформить возврат. "
                        "Условия возврата больше не выполняются."
                    )

                return self._finish(
                    answer,
                    trace,
                    "completed" if result.get("success")
                    else "refund_failed",
                )

            if text.upper() == "ОТМЕНА":
                self.pending_refund = None

                trace.add_step("refund_cancelled")

                return self._finish(
                    "Запрос на возврат отменён.",
                    trace,
                )

            return self._finish(
                f"Ожидается подтверждение возврата "
                f"по заказу {self.pending_refund['order_id']}. "
                f"Сумма: {self.pending_refund['amount']} ₽. "
                "Напишите ПОДТВЕРЖДАЮ или ОТМЕНА.",
                trace,
                "awaiting_confirmation",
            )

        for step in range(MAX_STEPS):
            remaining = (
                MAX_TOTAL_TOKENS - trace.total_tokens
            )

            if remaining <= 0:
                return self._finish(
                    "Достигнут лимит обработки запроса. "
                    "Попробуйте уточнить вопрос.",
                    trace,
                    "token_limit",
                )

            try:
                response = (
                    self.client.chat.completions.create(
                        model=MODEL,
                        messages=self.messages,
                        tools=TOOL_SCHEMAS,
                        tool_choice="auto",
                        temperature=0,
                        max_tokens=min(
                            MAX_OUTPUT_TOKENS,
                            remaining,
                        ),
                    )
                )

            except Exception as error:
                trace.add_step(
                    "api_error",
                    error_type=type(error).__name__,
                )

                return self._finish(
                    "Сервис временно недоступен. "
                    "Попробуйте повторить запрос.",
                    trace,
                    "api_error",
                )

            trace.add_usage(response.usage)

            choice = response.choices[0]
            message = choice.message

            trace.add_step(
                "llm_call",
                iteration=step + 1,
                finish_reason=choice.finish_reason,
                total_tokens=trace.total_tokens,
            )

            if not message.tool_calls:
                if choice.finish_reason == "length":
                    return self._finish(
                        "Не удалось завершить ответ "
                        "в пределах лимита токенов.",
                        trace,
                        "token_limit",
                    )

                answer = message.content or (
                    "Не удалось сформировать ответ."
                )

                return self._finish(answer, trace)

            assistant_message = {
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in message.tool_calls
                ],
            }

            self.messages.append(assistant_message)

            for call in message.tool_calls:
                name = call.function.name

                try:
                    arguments = json.loads(
                        call.function.arguments
                    )

                    result = self._execute_tool(
                        name, arguments
                    )

                except Exception as error:
                    result = {
                        "error": "tool_execution_failed",
                        "error_type": type(error).__name__,
                    }

                trace.add_step(
                    "tool_call",
                    tool=name,
                    result=result,
                )

                self.messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(
                        result,
                        ensure_ascii=False,
                    ),
                })

            if self.pending_refund is not None:
                pending = self.pending_refund

                return self._finish(
                    f"Доступен возврат по заказу "
                    f"{pending['order_id']} "
                    f"на сумму {pending['amount']} ₽. "
                    "Для оформления напишите "
                    "ПОДТВЕРЖДАЮ, для отказа — ОТМЕНА.",
                    trace,
                    "awaiting_confirmation",
                )

        return self._finish(
            "Не удалось завершить запрос "
            "за допустимое количество шагов. "
            "Попробуйте уточнить вопрос.",
            trace,
            "step_limit",
        )
