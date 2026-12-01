# Financial Advisor - Setup Summary

## Project Overview

A full-stack financial advisory application with capabilities for data ingestion, validation, and analysis.

## ✅ Sprint 1 - Development Environment (Complete)

### Backend Stack
- **Framework**: FastAPI 0.109.0
- **Database**: PostgreSQL 16
- **ORM**: SQLAlchemy 2.0.25
- **Migrations**: Alembic
- **Logging**: Structured JSON logging
- **Configuration**: Pydantic Settings

### Frontend Stack
- **Framework**: React 18.2.0 + TypeScript
- **Bundler**: Vite
- **Styling**: Tailwind CSS
- **HTTP Client**: Axios
- **Routing**: React Router v6

### Infrastructure
- **Containerization**: Docker & Docker Compose
- **Cache**: Redis 7
- **CI/CD**: GitHub Actions
- **Storage**: MinIO (S3-compatible)

## ✅ Sprint 2 - Data Ingestion (Complete)

### New Backend Modules

#### `storage.py` - MinIO Integration
- File upload to S3-compatible storage
- File download and retrieval
- Bucket management
- File listing and organization

#### `file_parser.py` - Data Processing
- **FileParser**: Parse CSV, XLSX, XLS files
- **DataProfiler**: Generate comprehensive data profiles
- Column type detection (numeric, datetime, categorical)
- Statistical calculations (min, max, mean, median, std)
- Data quality assessment

#### `models/dataset.py` - Database Models
- `Dataset`: Main file metadata and processing status
- `ColumnMapping`: Semantic column-to-canonical field mapping
- `UploadStatus`: Enum tracking file processing states

#### `schemas/dataset.py` - API Schemas
- Request/response validation
- Type hints and documentation
- Profile data structures

#### `api/datasets.py` - API Endpoints
- File upload with validation
- Dataset CRUD operations
- Data preview and profiling
- Quality issue reporting

### Database Schema
- **datasets** table: 14 columns for file metadata and profiling
- **column_mappings** table: Semantic mapping storage
- Automatic indexes on organization and dataset IDs

### Frontend Components

#### `FileUpload.tsx`
- Drag-and-drop file upload
- File type validation (CSV, XLSX, XLS)
- 100MB size limit enforcement
- Real-time error handling

#### `DataProfile.tsx`
- Dataset overview statistics
- Column-by-column profiling
- Data quality issues visualization
- Expandable column details with statistics

#### `DataIngestion.tsx` (Page)
- Complete workflow management
- File upload interface
- Dataset list with status tracking
- Dataset selection and details view
- Delete functionality

### API Endpoints
```
POST   /api/v1/datasets/upload        - Upload file
GET    /api/v1/datasets               - List datasets
GET    /api/v1/datasets/{id}          - Get dataset details
GET    /api/v1/datasets/{id}/preview  - Preview data rows
DELETE /api/v1/datasets/{id}          - Delete dataset
```

## Directory Structure

```
financial-advisor/
├── backend/
│   ├── api/
│   │   ├── __init__.py
│   │   └── datasets.py
│   ├── models/
│   │   ├── __init__.py
│   │   └── dataset.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── dataset.py
│   ├── migrations/
│   │   ├── env.py
│   │   ├── alembic.ini
│   │   ├── script.py.mako
│   │   └── versions/
│   │       └── 001_initial_dataset_schema.py
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── exceptions.py
│   ├── file_parser.py
│   ├── logging_config.py
│   ├── main.py
│   ├── storage.py
│   ├── requirements.txt
│   ├── .env.example
│   └── .gitignore
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   │   └── client.ts
│   │   ├── components/
│   │   │   ├── DataProfile.tsx
│   │   │   ├── FileUpload.tsx
│   │   │   └── Layout.tsx
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx
│   │   │   └── DataIngestion.tsx
│   │   ├── styles/
│   │   │   └── index.css
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── tsconfig.node.json
│   ├── vite.config.ts
│   ├── tailwind.config.js
│   ├── postcss.config.js
│   ├── .env.example
│   └── .gitignore
├── docker/
│   ├── Dockerfile.backend
│   └── Dockerfile.frontend
├── .github/
│   └── workflows/
│       └── ci.yml
├── docs/
│   └── SPRINT_2_DATA_INGESTION.md
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

## Services in Docker Compose

| Service   | Image           | Port  | Purpose                      |
|-----------|-----------------|-------|------------------------------|
| postgres  | postgres:16     | 5432  | Primary database             |
| redis     | redis:7         | 6379  | Caching & task queue         |
| minio     | minio:latest    | 9000  | S3-compatible file storage   |
| backend   | custom          | 8000  | FastAPI application          |
| frontend  | custom          | 3000  | React application            |

## Configuration Files

### Environment Variables
`.env` - Set at project root (copied from `.env.example`)

```bash
POSTGRES_USER=user
POSTGRES_PASSWORD=password
DATABASE_URL=postgresql://user:password@postgres:5432/financial_advisor

REDIS_URL=redis://redis:6379/0

MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin

BACKEND_PORT=8000
FRONTEND_PORT=3000
```

## Getting Started

### Prerequisites
- Docker & Docker Compose
- Python 3.11+ (for local development)
- Node 20+ (for local development)

### Quick Start

1. **Clone repository**
   ```bash
   cd /home/walid/projects/financial-advisor
   ```

2. **Create environment file**
   ```bash
   cp .env.example .env
   ```

3. **Start all services**
   ```bash
   docker-compose up
   ```

4. **Access applications**
   - Frontend: http://localhost:3000
   - Backend API: http://localhost:8000
   - API Docs: http://localhost:8000/docs
   - MinIO Console: http://localhost:9001
     - Username: minioadmin
     - Password: minioadmin

5. **Run database migrations** (inside backend container)
   ```bash
   cd backend
   alembic upgrade head
   ```

## Key Features Implemented

### File Upload
✅ Support for CSV, XLSX, XLS files
✅ File size validation (100MB limit)
✅ MIME type checking
✅ Drag-and-drop interface
✅ Organization-based file isolation

### Data Profiling
✅ Column type detection
✅ Statistical analysis (min, max, mean, std)
✅ Missing value detection
✅ Duplicate detection
✅ Data quality scoring
✅ Issue categorization (critical, high, medium, low)

### Storage
✅ MinIO S3-compatible storage
✅ Versioned file management
✅ Organized by organization_id
✅ Metadata persistence in PostgreSQL

### API
✅ RESTful endpoints for file operations
✅ Async file processing
✅ Comprehensive error handling
✅ Request validation with Pydantic
✅ Structured logging

### UI/UX
✅ Dashboard with API health check
✅ File upload interface with feedback
✅ Dataset list with status tracking
✅ Data profile visualization
✅ Quality issue highlighting
✅ Column statistics view

## Development Workflow

### Backend Development
```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload
```

### Frontend Development
```bash
cd frontend
npm install
npm run dev
```

### Database Migrations
```bash
cd backend
# Create migration
alembic revision --autogenerate -m "Description"

# Apply migrations
alembic upgrade head

# Rollback last migration
alembic downgrade -1
```

## CI/CD Pipeline

GitHub Actions workflow (`.github/workflows/ci.yml`):
- Backend: Dependencies check, database connectivity
- Frontend: Type checking, linting, build test
- Docker: Image build validation

## Security Notes

⚠️ **Important for Production**:
- Change all default credentials (MinIO, PostgreSQL, etc.)
- Set `SECRET_KEY` to a strong random value
- Enable HTTPS
- Use environment-specific configurations
- Implement proper authentication/authorization
- Rotate credentials regularly
- Use secrets management (AWS Secrets, HashiCorp Vault, etc.)

## Next Steps (Sprint 3+)

### Planned Features
- [ ] Authentication & Authorization
- [ ] User management and organizations
- [ ] Data validation rules configuration
- [ ] Column mapping refinement UI
- [ ] Asynchronous processing with Celery
- [ ] Advanced data quality checks
- [ ] Data transformation utilities
- [ ] Export capabilities
- [ ] Real-time collaboration
- [ ] Audit logging

### Performance Optimization
- [ ] Database query optimization
- [ ] File upload streaming
- [ ] Pagination for large datasets
- [ ] Caching strategies
- [ ] Background task processing

## Troubleshooting

### Common Issues

**MinIO bucket not found**
```bash
# Restart MinIO and ensure bucket creation
docker-compose restart minio
```

**Database connection refused**
```bash
# Check PostgreSQL is running and healthy
docker-compose logs postgres
docker-compose restart postgres
```

**Frontend API calls failing**
```bash
# Check CORS configuration in backend/main.py
# Verify backend is running: http://localhost:8000/health
```

## Resources

- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [React Documentation](https://react.dev/)
- [MinIO Documentation](https://min.io/docs/)
- [SQLAlchemy Documentation](https://docs.sqlalchemy.org/)
- [Pandas Documentation](https://pandas.pydata.org/)

## License

MIT
