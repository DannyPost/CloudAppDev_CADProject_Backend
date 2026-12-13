# CourseReady - Backend

## Project Overview

CourseReady is a cloud-based course booking and management application
that allows students to browse and book courses, while providing tutors
with the ability to create and manage their courses.

This repository contains the backend of the CourseReady application.
The backend is responsible for handling API requests, processing data,
managing database operations and validating user inputs.

This project is being developed as part of the Cloud Application
Development module at the National College of Ireland.

## Technologies

- Python
- FastAPI
- Uvicorn
- SQLAlchemy
- PostgreSQL
- Pytest

## Planned Functionality

- User registration and authentication
- Course creation and management
- Course search and browsing
- Course bookings and cancellations
- Student and tutor roles
- Input validation
- Automated testing

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/DannyPost/CloudAppDev_CADProject_Backend.git
```

### 2. Navigate to the project directory

```bash
cd CloudAppDev_CADProject_Backend
```

### 3. Create a virtual environment

```bash
python3 -m venv .venv
```

### 4. Activate the virtual environment

```bash
source .venv/bin/activate
```

### 5. Install dependencies

```bash
pip install -r requirements.txt
```

## Running the Application

```bash
python3 -m uvicorn app.main:app --reload
```

## API Documentation

Once the application is running, the following URLs are available:

- Backend: http://127.0.0.1:8000/
- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## Related Repositories

- [Frontend](https://github.com/DannyPost/CloudAppDev_CADProject_Frontend)
- [Deployment](https://github.com/DannyPost/CloudAppDev_CADProject_Deployment)

## Author

Bogdan Postolachi  
BSc (Hons) in Computing  
National College of Ireland