import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

c = OpenAI(
    api_key=os.getenv("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1",
)
for m in c.models.list().data:
    print(m.id)