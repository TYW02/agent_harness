import sys
import json
import os
from dotenv import load_dotenv
from openai import OpenAI

from calc_tool import TOOL_SCHEMA

load_dotenv()
client = OpenAI(
    api_key=os.getenv("GEMINI_API_KEY"),
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
)

def main():
    user_prompt = sys.argv[1] if len(sys.argv) > 1 else "What is 2+2"

    response = client.chat.completions.create(
        model="gemini-3.8-flash",
        temperature=0,
        messages=[
            {"role": "system", "context": "You are a helpful assistant. Use tools when doing math."},
            {"role": "user", "content": user_prompt},
        ],
        tools=[TOOL_SCHEMA],
        tool_choice="auto"
    )

    msg = response.choices[0].message
    print("=== RAW ASSISTANT MESSAGE ===")
    print(f"Content: {msg.content}")
    print(f"tool_calls: {json.dumps([tc.model_dump() for tc in (msg.tool_calls or [])], indent=2)}")


if __name__ == "__main__":
    main()