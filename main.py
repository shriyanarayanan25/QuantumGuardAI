from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import httpx
from nlp_filter import should_block
import datetime

app = FastAPI(title="Quantum Guard AI Gateway")

# ── Groq API setup ───────────────────────────────────────────────────────
from dotenv import load_dotenv
import os

load_dotenv()
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL     = "https://api.groq.com/openai/v1/chat/completions"


@app.post("/v1/chat/completions")
async def intercept_prompt(request: Request):

    # Step 1: Read incoming request
    body     = await request.json()
    messages = body.get("messages", [])

    # Step 2: Extract latest user prompt
    user_prompt = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            user_prompt = msg.get("content", "")
            break

    print(f"\n[{datetime.datetime.now()}] Prompt: {user_prompt[:80]}...")

    # Step 3: Run NLP inspection
    blocked, analysis = should_block(user_prompt)

    # Step 4: Block, warn or allow based on score
    score = analysis["score"]

    if score >= 70:
        print(f"  ⛔ BLOCKED — Score: {score}/100")
        return JSONResponse(
            status_code=403,
            content={
                "status":  "blocked",
                "score":   f"{score}/100",
                "reasons": analysis["reasons"],
                "message": "This prompt was blocked by Quantum Guard AI for containing sensitive information."
            }
        )

    elif score >= 31:
        print(f"  ⚠️ WARNING — Score: {score}/100 — Forwarding with flag...")
        async with httpx.AsyncClient() as client:
            response = await client.post(
                GROQ_URL,
                json={
                    "model":    "llama-3.3-70b-versatile",
                    "messages": messages
                },
                headers={
                    "Authorization": f"Bearer {GROQ_API_KEY}",
                    "Content-Type":  "application/json"
                },
                timeout=30
            )
        groq_data  = response.json()
        reply_text = (
            groq_data
            .get("choices", [{}])[0]
            .get("message", {})
            .get("content", "No response from Groq")
        )
        return JSONResponse(
            status_code=200,
            content={
                "status":   "warning",
                "score":    f"{score}/100",
                "reasons":  analysis["reasons"],
                "message":  "This prompt was flagged as mildly sensitive and has been logged for review.",
                "response": reply_text
            }
        )

    # Step 5: Forward safe prompt to Groq
    print(f"  ✅ PASSED — Score: {analysis['score']}/100 — Forwarding to Groq...")
    async with httpx.AsyncClient() as client:
        response = await client.post(
            GROQ_URL,
            json={
                "model": "llama-3.3-70b-versatile",
                "messages": messages
            },
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type":  "application/json"
            },
            timeout=30
        )

    # Step 6: Extract and return Groq's reply
    groq_data  = response.json()
    print(f"  Groq raw response: {groq_data}")
    reply_text = (
        groq_data
        .get("choices", [{}])[0]
        .get("message", {})
        .get("content", "No response from Groq")
    )

    return JSONResponse(content={
        "choices": [{
            "message": {
                "role":    "assistant",
                "content": reply_text
            }
        }],
        "guard_score": analysis["score"]
    })


@app.get("/health")
def health_check():
    return {"status": "Quantum Guard AI is running ✓"}