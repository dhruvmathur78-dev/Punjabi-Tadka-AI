from itertools import chain
from urllib import response

import streamlit as st
from langchain_core.messages import system
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from openai import OpenAI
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
    Menu = json.load(file)

import os
from dotenv import load_dotenv

load_dotenv()

llm = ChatOpenAI(
    model="gpt-4o-mini",
    temperature=0.3,
    api_key=os.getenv("OPENAI_API_KEY")
)
system_prompt =ChatPromptTemplate.from_messages([("system",f"""
   1. You are a smart chatbot of a resturant named punjabi tadka
    2. you have to answer every question with this informations which have been given
    3. you have to answer the question about menu and dish with Menu 
    4. if you dont know the answer just say it politely
    5. you have to answer from these informations only dont overlook anywhere or in the internet
    6. when any user is asking about the dish in menu u just have to give details like name ,price and veg
    7.it is a pure veg resturant so if anyone ask the dish  we dont have just say it politely
    8. 1 table siting capacity is 4 person but if needed we can add 1 or 2 person chair in one tabel 
    9. for booking any tabel just tell them to whatsapp on this no your details like phn no and no of person 
"""),
 ("human", "{input}")])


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
            "resturant": restaurant,
            "Menu": Menu,
            "input":user_question
        }
    )
    with st.chat_message("assistant"):
        st.write(response.content)