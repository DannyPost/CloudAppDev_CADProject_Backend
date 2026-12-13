# CourseReady Backend
#Reference: CAD_backend_app-with-rds
# CAD_backend_app-main/app/main.py

from fastapi import FastAPI

#create FastAPI application
app = FastAPI(title="CourseReady API")


#root endpoint
@app.get("/")
def read_root():
    return {"message": "API is running"}