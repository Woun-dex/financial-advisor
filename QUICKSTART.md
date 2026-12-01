# Quick Start Guide

Get the Financial Advisor application running in minutes.

## 🚀 Start Everything with Docker Compose

### Prerequisites
- Docker & Docker Compose installed
- 8+ GB RAM available

### 1. Setup Environment
```bash
cd /home/walid/projects/financial-advisor
cp .env.example .env
```

### 2. Start All Services
```bash
docker-compose up
```

The first start may take 2-3 minutes as Docker builds the images.

### 3. Access Applications

| Application | URL | Credentials |
|------------|-----|-------------|
| **Frontend** | http://localhost:3000 | (No login yet) |
| **Backend API** | http://localhost:8000 | - |
| **API Docs** | http://localhost:8000/docs | - |
| **MinIO Console** | http://localhost:9001 | minioadmin / minioadmin |
| **Database** | localhost:5432 | user / password |
| **Redis** | localhost:6379 | - |

### 4. Run Database Migrations

```bash
# In a new terminal while services are running
docker exec fa-backend bash -c "cd /app && alembic upgrade head"
```

### 5. Test the API

```bash
# Check health
curl http://localhost:8000/health

# Upload a test file
curl -F "file=@test.csv" http://localhost:8000/api/v1/datasets/upload

# List datasets
curl http://localhost:8000/api/v1/datasets
```

## 📁 Test File Example

Create `test.csv`:
```csv
date,customer_id,product,amount
2024-01-01,C001,Product A,100.00
2024-01-02,C002,Product B,200.00
2024-01-03,C001,Product A,150.00
2024-01-04,C003,Product C,300.00
2024-01-05,C002,Product B,250.00
```

## 🔧 Local Development Setup

### Backend Only
```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Setup environment
cp .env.example .env

# Run server
uvicorn main:app --reload
```

Backend will be available at http://localhost:8000

### Frontend Only
```bash
cd frontend

# Install dependencies
npm install

# Setup environment
cp .env.example .env

# Run dev server
npm run dev
```

Frontend will be available at http://localhost:3000

## 📊 Using the Application

### Upload Data

1. Go to http://localhost:3000
2. Click "Data Ingestion" in the sidebar
3. Drag and drop a CSV or Excel file
4. The system will:
   - Validate the file
   - Parse the data
   - Profile columns
   - Detect quality issues

### View Data Profile

After upload, you'll see:
- **Overview**: Row count, column count, duplicates
- **Quality Issues**: Missing values, duplicates, empty columns
- **Column Details**: Type, stats (min, max, mean, etc.)

### Delete Dataset

Click the "Delete" button on any dataset to remove it and its file from storage.

## 🛑 Stop Services

```bash
# Stop all services (keeps data)
docker-compose down

# Stop and remove all data
docker-compose down -v
```

## 🐛 Troubleshooting

### Services won't start
```bash
# Check logs
docker-compose logs

# Check specific service
docker-compose logs backend
docker-compose logs postgres
docker-compose logs minio
```

### Database errors
```bash
# Recreate database
docker-compose down -v
docker-compose up postgres
# Wait for postgres to be ready
docker-compose up  # Start all services
```

### API not responding
```bash
# Check if backend is healthy
curl http://localhost:8000/health

# View backend logs
docker-compose logs backend

# Restart backend
docker-compose restart backend
```

### MinIO issues
```bash
# Access MinIO console
# http://localhost:9001
# Username: minioadmin
# Password: minioadmin

# Check if bucket exists and create if needed
# (Backend does this automatically)
```

## 📝 Key Files

| File | Purpose |
|------|---------|
| `docker-compose.yml` | Service definitions |
| `.env.example` | Environment template |
| `backend/main.py` | FastAPI app entry point |
| `backend/api/datasets.py` | File upload endpoints |
| `backend/file_parser.py` | Data parsing & profiling |
| `frontend/src/pages/DataIngestion.tsx` | Upload UI |

## 🔑 Important Endpoints

### File Operations
```
POST   /api/v1/datasets/upload     - Upload file
GET    /api/v1/datasets            - List files
GET    /api/v1/datasets/{id}       - Get file details
GET    /api/v1/datasets/{id}/preview - Preview data
DELETE /api/v1/datasets/{id}       - Delete file
```

### Health Checks
```
GET /health      - Overall health
GET /health/live - Liveness probe
GET /health/ready - Readiness probe
```

## 💡 Tips

- All file uploads are limited to 100MB
- Supported formats: CSV, XLSX, XLS
- Files are stored in MinIO with organization-based isolation
- Data profiles are automatically generated on upload
- Check data quality issues before proceeding with analysis

## 📚 Documentation

- Full documentation: [SETUP_SUMMARY.md](SETUP_SUMMARY.md)
- Sprint 2 details: [docs/SPRINT_2_DATA_INGESTION.md](docs/SPRINT_2_DATA_INGESTION.md)
- README: [README.md](README.md)

## 🆘 Need Help?

1. Check the logs: `docker-compose logs`
2. Review the documentation files
3. Verify `.env` variables match your setup
4. Ensure ports 3000, 8000, 5432, 6379, 9000 are available

---

**Ready to go!** 🎉

Your development environment is now set up with:
- ✅ FastAPI backend with file upload
- ✅ React frontend with data profiling
- ✅ PostgreSQL database
- ✅ MinIO file storage
- ✅ Redis cache
- ✅ GitHub Actions CI/CD
