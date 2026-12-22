
import tempfile
from pathlib import Path

import streamlit as st

from agent.agent import SupportAgent
from agent.database import initialize_database


st.set_page_config(
    page_title="Поддержка онлайн-курсов",
    page_icon="🎓",
    layout="centered",
)


def initialize_session():
    if "temp_dir" not in st.session_state:
        st.session_state.temp_dir = (
            tempfile.TemporaryDirectory()
        )

        db_path = (
            Path(st.session_state.temp_dir.name)
            / "shop.db"
        )

        st.session_state.db_path = (
            initialize_database(db_path, reset=True)
        )

    st.session_state.agent = SupportAgent(
        db_path=st.session_state.db_path
    )

    st.session_state.messages = []


if "agent" not in st.session_state:
    initialize_session()


agent = st.session_state.agent


def process_message(text):
    st.session_state.messages.append({
        "role": "user",
        "content": text,
    })

    with st.spinner("Обрабатываю запрос..."):
        answer = agent.chat(text)

    st.session_state.messages.append({
        "role": "assistant",
        "content": answer,
    })


st.title("Поддержка онлайн-курсов")

st.caption(
    "Виртуальный помощник по курсам, "
    "заказам, возвратам и сертификатам"
)


with st.sidebar:
    st.header("Информация")

    st.write("Дата магазина: 15.12.2026")

    st.write(
        "Модель: Qwen3.6-27B"
    )

    st.divider()

    st.subheader("Текущая сессия")

    st.write(
        f"Email: {agent.email or 'Не указан'}"
    )

    if st.button(
        "Новый диалог",
        use_container_width=True,
    ):
        initialize_session()
        st.rerun()

    st.divider()

    st.subheader("Метрики последнего запроса")

    if agent.last_trace:
        trace = agent.last_trace

        st.metric(
            "Токены",
            trace["total_tokens"],
        )

        st.metric(
            "Время ответа",
            f"{trace['duration_sec']:.2f} с",
        )

        st.caption(
            f"Статус: {trace['status']}"
        )

        with st.expander("Трассировка"):
            st.json(trace["steps"])

    else:
        st.caption("Запросов пока нет")


if not st.session_state.messages:
    with st.chat_message("assistant"):
        st.markdown(
            "Здравствуйте! Я виртуальный помощник "
            "магазина онлайн-курсов. "
            "Чем могу помочь?"
        )


for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])


if agent.pending_refund is not None:
    pending = agent.pending_refund

    st.warning(
        f"Подтвердите возврат по заказу "
        f"{pending['order_id']} "
        f"на сумму {pending['amount']} ₽."
    )

    col1, col2 = st.columns(2)

    with col1:
        if st.button(
            "Подтвердить возврат",
            type="primary",
            use_container_width=True,
        ):
            process_message("ПОДТВЕРЖДАЮ")
            st.rerun()

    with col2:
        if st.button(
            "Отменить возврат",
            use_container_width=True,
        ):
            process_message("ОТМЕНА")
            st.rerun()


prompt = st.chat_input(
    "Введите ваш вопрос",
    disabled=agent.pending_refund is not None,
)

if prompt:
    process_message(prompt)
    st.rerun()
