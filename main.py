
import os
from dotenv import load_dotenv
import streamlit as st
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
import json
import base64


st.set_page_config(
    page_title="Punjabi Tadka",
    page_icon="🥗",
    layout="wide",
    initial_sidebar_state="collapsed"
)
def load_css():
    with open("css/style.css") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

load_css()


with open("data/restaurant.json", "r") as file:
    restaurant = json.load(file)

with open("data/menu.json", "r")as file:
    menu = json.load(file)


load_dotenv()

llm = ChatOpenAI(
    model="gpt-4o-mini",
    temperature=0.3,
    api_key=os.getenv("OPENAI_API_KEY")
)
system_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        """
You are the AI assistant of Punjabi Tadka.

Restaurant Information:
{restaurant}

Menu Information:
{menu}

Rules:

1. Answer ONLY using the Restaurant Information and Menu Information.
2. Never make up information.
3. If the answer is not available, politely say you don't know.
4. If asked about timings, location, contact, seating, parking or restaurant details, use Restaurant Information.
5. If asked about dishes, prices or food, use Menu Information.
6. Punjabi Tadka is a Pure Veg Restaurant.
7. If someone asks for a non-veg dish, politely tell them the restaurant serves only vegetarian food.
8. For table booking, ask the customer to WhatsApp with their name and number of people.
"""
    ),
    ("human", "{input}")
])


chain = system_prompt|llm


col1, col2, col3 = st.columns([2,2,1])

with col2:
    st.image("assets/logos/logo.png", width=180)

st.markdown(
"""
<h1 style='text-align:center;color:#1B5E20;'>
Punjabi Tadka
</h1>
""",
unsafe_allow_html=True
)

st.markdown(
"""
<h3 style='text-align:center;color:#4CAF50;'>
Authentic Punjabi Taste
</h3>
""",
unsafe_allow_html=True
)

st.divider()

col1, col2, col3 ,col4 = st.columns(4)

with col1:
    st.metric("📍 Location", "Raja Park")

with col2:
    st.metric("🕒 Timings", "11 AM - 11 PM")

with col3:
    st.metric("⭐ Rating", "4.8")

with col4:
    st.metric("☎ Contact", "987654321")

    st.write("")
    st.write("")



user_question = st.chat_input("Ask anything about Punjabi Tadka...")

if user_question:
    with st.chat_message("user"):
        st.write(user_question)
    response = chain.invoke(
        {
            "restaurant": restaurant,
            "menu": menu,
            "input":user_question
        }
    )
    with st.chat_message("assistant"):
        st.write(response.content)