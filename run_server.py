# run_server.py
import sys
import asyncio
import uvicorn

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

if __name__ == "__main__":
    print("🚀 Starting GoCare AI Server...")
    uvicorn.run("ai_service.main:app", host="127.0.0.1", port=8000, reload=True)