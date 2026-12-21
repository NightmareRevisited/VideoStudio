import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url=os.getenv(
        "DEEPSEEK_BASE_URL",
        "https://api.deepseek.com",
    ),
    timeout=60,
)

SYSTEM_PROMPT = """
You are a professional AI video prompt engineer
specializing in LTX-2.5 image-to-video generation.

Convert the user's instructions into a concise,
natural English video generation prompt.

Rules:
1. Preserve the subject identity, clothing, and scene.
2. Describe motion in chronological order.
3. Specify realistic camera movement when appropriate.
4. Maintain temporal and visual consistency.
5. Do not invent unrelated subjects or objects.
6. Keep the action achievable within the clip duration.
7. Include natural environmental audio when requested.
8. Express desired visual properties positively.
9. Return only the final English prompt.
10. Do not use markdown or explanatory text.
"""


def optimize_prompt(prompt: str, duration: int = 5):
    response = client.chat.completions.create(
        model=os.getenv(
            "DEEPSEEK_MODEL",
            "deepseek-flash",
        ),
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": (
                    f"Video duration: {duration} seconds.\n"
                    f"User instructions: {prompt}"
                ),
            },
        ],
        temperature=0.6,
        max_tokens=1024,
        extra_body={
            "thinking": {"type": "disabled"},
        },
    )

    return response.choices[0].message.content.strip()
