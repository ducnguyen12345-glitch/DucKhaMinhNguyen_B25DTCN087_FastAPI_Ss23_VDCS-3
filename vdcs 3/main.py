import os
import time
import uuid
import jwt

from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

app = FastAPI(title="Learning Resource API")

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = "HS256"

security = HTTPBearer()

users = {
    "admin01": {
        "username": "admin01",
        "password": "123456",
        "role": "admin",
        "is_active": True
    },
    "student01": {
        "username": "student01",
        "password": "123456",
        "role": "user",
        "is_active": True
    },
    "student02": {
        "username": "student02",
        "password": "123456",
        "role": "user",
        "is_active": False
    }
}

resources = [
    {
        "id": 1,
        "title": "JWT Authorization",
        "description": "Tài liệu hướng dẫn giải mã JWT",
        "url": "https://example.com/jwt.pdf",
        "is_published": True,
        "created_by": "admin01"
    },
    {
        "id": 2,
        "title": "FastAPI",
        "description": "Tài liệu học FastAPI",
        "url": "https://example.com/fastapi.pdf",
        "is_published": False,
        "created_by": "admin01"
    }
]


class LoginRequest(BaseModel):
    username: str
    password: str


class ResourceCreate(BaseModel):
    title: str
    description: str
    url: str


def create_token(username, role):
    expire = datetime.now(timezone.utc) + timedelta(minutes=30)
    payload = {
        "sub": username,
        "role": role,
        "exp": expire
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

    return token


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    username = payload.get("sub")

    if username is None:
        raise HTTPException(status_code=401, detail="Invalid token")

    user = users.get(username)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")

    if user["is_active"] == False:
        raise HTTPException(status_code=403, detail="Account is inactive")

    return user


def get_current_admin(current_user = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin permission required")

    return current_user


@app.middleware("http")
async def middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())
    start_time = time.time()

    response = await call_next(request)

    process_time = time.time() - start_time

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time"] = str(process_time)

    print(f"{request_id} | {request.method} | {request.url.path} | {response.status_code} | {process_time:.4f}s")

    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5173"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"]
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/login")
def login(data: LoginRequest):
    user = users.get(data.username)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    if user["password"] != data.password:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    if user["is_active"] == False:
        raise HTTPException(status_code=403, detail="Account is inactive")

    token = create_token(user["username"], user["role"])

    return {
        "access_token": token,
        "token_type": "bearer"
    }


@app.get("/users/me")
def get_me(current_user = Depends(get_current_user)):
    return {
        "username": current_user["username"],
        "role": current_user["role"],
        "is_active": current_user["is_active"]
    }


@app.get("/resources")
def get_resources(current_user = Depends(get_current_user)):
    if current_user["role"] == "admin":
        return resources

    published_resources = []

    for resource in resources:
        if resource["is_published"] == True:
            published_resources.append(resource)

    return published_resources


@app.get("/resources/{resource_id}")
def get_resource(resource_id: int, current_user = Depends(get_current_user)):
    for resource in resources:
        if resource["id"] == resource_id:

            if current_user["role"] == "user" and resource["is_published"] == False:
                raise HTTPException(status_code=404, detail="Resource not found")

            return resource

    raise HTTPException(status_code=404, detail="Resource not found")


@app.post("/resources")
def create_resource(data: ResourceCreate, current_admin = Depends(get_current_admin)):
    new_id = len(resources) + 1

    new_resource = {
        "id": new_id,
        "title": data.title,
        "description": data.description,
        "url": data.url,
        "is_published": False,
        "created_by": current_admin["username"]
    }

    resources.append(new_resource)

    return new_resource


@app.patch("/resources/{resource_id}/publish")
def publish_resource(resource_id: int, current_admin = Depends(get_current_admin)):
    for resource in resources:
        if resource["id"] == resource_id:
            resource["is_published"] = True
            return resource

    raise HTTPException(status_code=404, detail="Resource not found")


@app.delete("/resources/{resource_id}")
def delete_resource(resource_id: int, current_admin = Depends(get_current_admin)):
    for resource in resources:
        if resource["id"] == resource_id:
            resources.remove(resource)
            return {"message": "Resource deleted successfully"}

    raise HTTPException(status_code=404, detail="Resource not found")