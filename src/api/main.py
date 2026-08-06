import logging
from fastapi import FastAPI,status, HTTPException
import uuid
import pydantic
import uvicorn
from pydantic import BaseModel, Field
from http import HTTPStatus 
class CrawlerRequest(pydantic.BaseModel):
    product_url: str = Field(..., description="URL of the product to be crawled")
    
app = FastAPI(title="FastAPI Example", 
              description="This is a simple FastAPI application.",
                version="1.0.0")

@app.get("/health", tags=["Health"],status_code=status.HTTP_200_OK) 
async def health_check():
    return {"status": "Accepted", "message": "Service is running!"}

task_id = uuid.uuid4()
@app.post("/api/v1/crawler", tags=["Crawler"],status_code=status.HTTP_202_ACCEPTED)
async def crawler(request: CrawlerRequest):
    return {"message": "Crawler endpoint is working!",
             "product": request.product_url,
             "task_id": str(task_id),
             "status_code": 202,
             }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
