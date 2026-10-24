from fastapi import FastAPI, Request, HTTPException
import uvicorn

app = FastAPI()

VERIFY_TOKEN = "wasaya_secret_token_2026"

@app.get("/webhook")
async def verify_webhook(request: Request):
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode and token:
        if mode == "subscribe" and token == VERIFY_TOKEN:
            print("WEBHOOK_VERIFIED Successfully!")
            return int(challenge)
        else:
            raise HTTPException(status_code=403, detail="Verification token mismatch")

    raise HTTPException(status_code=400, detail="Invalid request")

@app.post("/webhook")
async def receive_webhook(request: Request):
    body = await request.json()
    print("Received Webhook Event:")
    print(body)
    return {"status": "event received"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)