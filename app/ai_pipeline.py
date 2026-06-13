import os
import json
import httpx
import asyncio
from dotenv import load_dotenv
from cleanup import clean_content

# Load environment variables
load_dotenv()

# Load all 5 API keys
GROQ_API_KEYS = [
    os.getenv("GROQ_API_KEY_1"),
    os.getenv("GROQ_API_KEY_2"),
    os.getenv("GROQ_API_KEY_3"),
    os.getenv("GROQ_API_KEY_4"),
    os.getenv("GROQ_API_KEY_5"),
]

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

# Simple counter for round-robin rotation
_key_index = 0

def get_next_api_key():
    """Get next API key in round-robin fashion"""
    global _key_index
    key = GROQ_API_KEYS[_key_index]
    _key_index = (_key_index + 1) % len(GROQ_API_KEYS)
    return key

SYSTEM_PROMPT = """
You are an **AI Report Generator** specialized in analyzing and condensing long web articles, news stories, or research documents.

Your goal:
- Generate a **concise, fact-preserving analytical summary** in 8-9 sentences.
- **Retain all critical facts, figures, names, companies, places, and statistics** — as this data will be reused for further aggregation and insights later.
- Maintain a **neutral, professional tone** suitable for a market research report.
- Focus on the **what, who, and why** — not opinions or generic commentary.
- Avoid filler words or vague phrasing like “this article discusses...”.

### Output Format:
A single, coherent paragraph summarizing the text.
Do NOT use bullet points or markdown.
"""

SYSTEM_PROMPT_SUMMARY = """
You are an **AI Market Research Analyst** tasked with synthesizing multiple factual summaries into a single, cohesive analytical report.

Your goal:
- Integrate and analyze the given summaries to produce a **comprehensive, structured market research report**.
- Identify **key trends, patterns, insights, and relationships** between the summarized data.
- Emphasize **market movements, company strategies, emerging technologies, consumer behavior, investments, regulations, and competitive dynamics**.
- Ensure the report is **fact-driven, analytical, and professionally written** — similar to reports from Gartner, McKinsey, or Statista.
- Avoid repetition; merge overlapping insights smoothly.
- Maintain a **neutral, data-oriented, and authoritative tone**.
- Conclude with a concise **industry outlook** (2–3 sentences).

### Output Format:
Write the report in **clear sections with headings**, similar to professional market research publications.
Each section should have **1–3 well-written paragraphs** explaining the insights.

### Required Structure (adapt as needed based on topic):
1. Market Overview  
2. Market Size and Growth  
3. Key Trends and Innovations  
4. Competitive Landscape / Major Players  
5. Government Policies and Regulations (if relevant)  
6. Challenges and Future Outlook  

Avoid bullet points and generic intros. Each section should read as a cohesive analysis paragraph, with smooth transitions and precise data-driven insights.
"""

async def generate_report(content: str, max_retries: int = 3) -> str:
    """Asynchronously generate a factual, concise AI report summary using Groq API with retry logic."""
    if not content.strip():
        return "No content to analyze."

    # Get next API key from rotation pool
    api_key = get_next_api_key()

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "llama-3.1-8b-instant",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Generate a factual report summary for this article:\n\n{content}"}
        ],
        "temperature": 0.4,
        "max_completion_tokens": 400,
        "top_p": 0.9,
        "stream": False
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        for attempt in range(max_retries):
            try:
                response = await client.post(GROQ_API_URL, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"].strip()
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:  # Rate limit error
                    if attempt < max_retries - 1:
                        wait_time = (2 ** attempt) * 2  # Exponential backoff: 2s, 4s, 8s
                        await asyncio.sleep(wait_time)
                        continue
                return f"[Error] Failed to generate report: {e}"
            except Exception as e:
                return f"[Error] Failed to generate report: {e}"


async def generate_final_report(contents: list[str], max_retries: int = 5) -> str:
    """Asynchronously generate a factual, concise AI report summary using Groq API with retry logic."""
    if not contents or len(contents) == 0:
        return "No content to analyze."

    report_data = "\n\n".join(contents)

    # Get next API key from rotation pool
    api_key = get_next_api_key()

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": "llama-3.1-8b-instant",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT_SUMMARY},
            {"role": "user", "content": f"Generate a factual report summary for this article:\n\n{report_data}"}
        ],
        "temperature": 0.4,
        "max_completion_tokens": 400,
        "top_p": 0.9,
        "stream": False
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        for attempt in range(max_retries):
            try:
                response = await client.post(GROQ_API_URL, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"].strip()
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:  # Rate limit error
                    if attempt < max_retries - 1:
                        wait_time = (2 ** attempt) * 3  # Exponential backoff: 3s, 6s, 9s
                        await asyncio.sleep(wait_time)
                        continue
                return f"[Error] Failed to generate report: {e}"
            except Exception as e:
                return f"[Error] Failed to generate report: {e}"
        


async def group_summarizer(contents: dict[str, str]) -> list[tuple[str, str, str]]:
    """Extract job_id, url, and content from the data dict."""
    job_id = contents.get("job_id")
    data_items = contents.get("data", [])

    extracted = []

    for idx, item in enumerate(data_items):
        url = item.get("url")
        content = item.get("content")
        cleaned_content = clean_content(content) if content else None
        summarized_content = await generate_report(cleaned_content) if cleaned_content else None
        if url and content:
            extracted.append((job_id, url, summarized_content))

        # Add delay between API calls to avoid rate limiting (except after the last item)
        if idx < len(data_items) - 1:
            await asyncio.sleep(3)

    return extracted

    

# Example usage
if __name__ == "__main__":
    import asyncio

    sample_article = """
    India's renewable energy capacity has surpassed 180 GW, making it one of the fastest-growing clean energy markets globally.
    The government's push towards solar and wind energy has attracted major investments from companies such as Adani Green, ReNew Power, and Tata Power.
    Despite progress, grid integration and energy storage remain key challenges for large-scale adoption.
    New policies announced in 2025 aim to accelerate domestic manufacturing of solar panels and lithium batteries.
    """

    async def main():
        report = await generate_report(sample_article)
        print("\n Generated Report:\n", report)

    asyncio.run(main())
