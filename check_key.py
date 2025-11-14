from dotenv import load_dotenv
load_dotenv()
import os
from openai import OpenAI

key = os.environ.get("OPENAI_API_KEY")
print("Using OPENAI key:", bool(key))
client = OpenAI(api_key=key)
resp = client.responses.create(model=os.environ.get("OPENAI_MODEL","gpt-4o-mini"), input="Say hi in one sentence", max_output_tokens=20)
print("Preview:", getattr(resp, "output_text", None) or str(resp)[:400])
