
from agent.agent import SupportAgent
from agent.database import initialize_database


def main():
    db_path = initialize_database(
        "shop/demo.db",
        reset=True,
    )

    agent = SupportAgent(db_path=db_path)

    print("Агент поддержки онлайн-курсов")
    print("Для выхода введите exit")
    print("Для нового диалога введите reset")

    while True:
        text = input("\nВы: ").strip()

        if text.lower() == "exit":
            break

        if text.lower() == "reset":
            agent = SupportAgent(db_path=db_path)
            print("Начат новый диалог.")
            continue

        answer = agent.chat(text)

        print(f"\nАгент: {answer}")

        if agent.last_trace:
            trace = agent.last_trace

            print(
                f"[Tokens: {trace['total_tokens']} | "
                f"Time: {trace['duration_sec']:.2f} sec | "
                f"Status: {trace['status']}]"
            )


if __name__ == "__main__":
    main()
