from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.controller.routes import router
from backend.db import database as db

db.init_db()
db.mark_interrupted()

app = FastAPI(title="Coding Agent Harness")

# Dev only: lets the React app (another port) call this API.
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(router)