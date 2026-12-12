import os
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from pydantic import BaseModel, Field, field_validator
from routes.routes import Routes
from routes.route_functions import get_all_routes
from errors import RouteError

app = FastAPI(title='CommuteWise')
# Comma-separated list of allowed frontend origins; override with CORS_ORIGINS.
DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000,http://127.0.0.1:3000,"
    "http://localhost:5500,http://127.0.0.1:5500,"
    "http://localhost:8080,http://127.0.0.1:8080"
)
cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

class RouteRequest(BaseModel):
    source: str = Field(min_length=1, max_length=200)
    destination: str = Field(min_length=1, max_length=200)
    date: str
    time: str

    @field_validator("source", "destination")
    @classmethod
    def not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("date")
    @classmethod
    def valid_date(cls, value):
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            raise ValueError("date must be a real date in YYYY-MM-DD format")
        return value

    @field_validator("time")
    @classmethod
    def valid_time(cls, value):
        try:
            datetime.strptime(value, "%H:%M")
        except ValueError:
            raise ValueError("time must be in HH:MM (24-hour) format")
        return value

@app.get('/api/home')
def home():
    return {"message": "Backend API works!!"}

@app.post('/api/routes')
def routes(data:RouteRequest):
    try:
        final_routes = get_all_routes(data.source,data.destination,data.date,data.time)
    except RouteError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message)
    return {"routes": final_routes}

if __name__ == "__main__":
    uvicorn.run("main:app",host="127.0.0.1", port=8000, reload=True)