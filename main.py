
import asyncio
from fastapi.concurrency import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware
import datetime
import uuid
import secrets
import parsePDF
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
import logging



logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
sessions_lock = asyncio.Lock()


sessions = {}
SESSION_TIMEOUT = 3600  # 1 hour in seconds

async def cleanup_sessions():
    while True:
        await asyncio.sleep(300)  # Run every 5 minutes
        async with sessions_lock:
            current_time = datetime.datetime.now().timestamp()
            expired_sessions = []
            for session_id, session_data in sessions.items():
                created_at = datetime.datetime.fromisoformat(session_data["session_created_at"]).timestamp()
                if current_time - created_at > SESSION_TIMEOUT:
                    expired_sessions.append(session_id)

            for session_id in expired_sessions:
                if "pdfs" in sessions[session_id]:
                    for pdf_id, pdf_data in sessions[session_id]["pdfs"].items():
                        pdf_data["pdf_content"]["images"].clear()  # Free image memory
                del sessions[session_id]

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Application startup")
    asyncio.create_task(cleanup_sessions())
    
    yield
    
    # Shutdown - just clear sessions
    logger.info("Application shutdown")
    logger.info(f"Clearing {len(sessions)} sessions")
    sessions.clear()

app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Your React app
    allow_credentials=True,  # IMPORTANT for cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def read_root():
    return {"Base route running"}



@app.post("/api/create-session")
async def create_session(response: Response):
     session_id = secrets.token_hex(16)
     async with sessions_lock:
        sessions[session_id] = { 
            "Uploads": 0,
            "pdfs": {},
            "current_pdf_id":None,
            "session_created_at": datetime.datetime.now().isoformat(),
        } 
     
     response.set_cookie(key="session_id", value=session_id, max_age=3600, httponly=True, samesite="lax")
     return {"session_id": session_id}


@app.post("/upload-pdf")
async def upload_pdf(request: Request, response: Response, file: UploadFile = File(...)):

    session_id  = request.cookies.get("session_id") #get session id
    
    async with sessions_lock:
        if not session_id or session_id not in sessions:
            raise HTTPException(status_code=401, detail="Invalid session")
        
        if sessions[session_id]["Uploads"] >= 4:
            raise HTTPException(
                status_code=400,
                detail="Upload limit reached for this session."
            )


    if file.content_type != "application/pdf":        
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload a PDF.")
    
    pdf_id = str(uuid.uuid4())
    content = await file.read()
    parsed_content = parsePDF.parsepdf(content, pdf_id)

        # Update session info
    async with sessions_lock:
        sessions[session_id]["Uploads"] += 1
        sessions[session_id]["pdfs"][pdf_id] = {
            "filename": file.filename,
            "size": len(content),
            "uploaded_at": datetime.datetime.now().isoformat(),
            "pdf_content": parsed_content,
        }
        sessions[session_id]["current_pdf_id"] = pdf_id
        session_info = sessions[session_id].copy() # REMOVE THIS AND KEEP ONLY WHAT WE NEED TO SEND BACK

    return {
        "message": f"File '{file.filename}' uploaded successfully",
        "pdf_id": pdf_id,
        "session_info": session_info
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)