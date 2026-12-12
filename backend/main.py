from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from pydantic import BaseModel
from routes.routes import Routes
from routes.route_functions import get_all_routes
from errors import RouteError

app = FastAPI(title='CommuteWise')
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],         #add frontend url 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class RouteRequest (BaseModel):
    source:str
    destination:str
    date:str
    time:str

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