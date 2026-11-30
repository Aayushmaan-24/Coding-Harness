from backend.harness.llm_client import LLMClient

llm = LLMClient()
msg = llm.chat([
    {"role" : "user", "content": "What is the Internet?"}
])
print(msg.content)