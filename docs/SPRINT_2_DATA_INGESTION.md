# Sprint 2: Data Ingestion and Validation

## Overview

Sprint 2 focuses on enabling users to upload business files (CSV, Excel), validate them, and understand their data quality. The implementation includes MinIO for S3-compatible storage, pandas for data processing, and comprehensive data profiling capabilities.

## Architecture

### Storage Layer (MinIO)

MinIO provides S3-compatible object storage for file management:
- **Endpoint**: `localhost:9000`
- **Console**: `localhost:9001`
- **Bucket**: `financial-advisor`
- **Files organized by**: `{organization_id}/{filename}`

### File Processing Pipeline

1. **Upload**: File received via FastAPI endpoint
2. **Validation**: File type, size, and format validation
3. **Parsing**: Convert CSV/XLSX to pandas DataFrame
4. **Profiling**: Generate column statistics and data quality metrics
5. **Storage**: Store file in MinIO and metadata in PostgreSQL
6. **Display**: Show profile data and quality issues in UI

## Backend Implementation

### New Files Created

#### `backend/storage.py`
- MinIO client initialization
- File upload/download operations
- Bucket management
- File listing

#### `backend/file_parser.py`
- `FileParser`: Parse CSV, XLSX files
- `DataProfiler`: Generate data profiles and quality issues
- Column type detection
- Statistical analysis (min, max, mean, std)
- Data quality checks (missing values, duplicates)

#### `backend/models/dataset.py`
Database models:
- `Dataset`: Tracks uploaded files and their metadata
- `ColumnMapping`: Maps source columns to canonical fields
- `UploadStatus` enum: pending, validating, parsed, completed, failed

#### `backend/schemas/dataset.py`
Pydantic schemas for API validation:
- `DatasetResponse`: Dataset metadata
- `DatasetDetailResponse`: Full dataset profile
- `ColumnProfile`: Individual column statistics
- `DataQualityIssue`: Quality issue reports

#### `backend/api/datasets.py`
API endpoints:
- `POST /api/v1/datasets/upload` - Upload file
- `GET /api/v1/datasets` - List datasets
- `GET /api/v1/datasets/{id}` - Get dataset details
- `GET /api/v1/datasets/{id}/preview` - Preview data
- `DELETE /api/v1/datasets/{id}` - Delete dataset

### Database Schema

#### Datasets Table
```sql
CREATE TABLE datasets (
    id INTEGER PRIMARY KEY,
    organization_id STRING,
    file_name STRING,
    file_path STRING,           -- MinIO object path
    file_size INTEGER,
    mime_type STRING,
    upload_status STRING,       -- Status enum
    total_rows INTEGER,
    total_columns INTEGER,
    profile_data JSON,          -- Data profile
    data_quality_issues JSON,   -- Quality issues
    column_mapping JSON,        -- Semantic mapping
    error_message STRING,
    created_at DATETIME,
    updated_at DATETIME,
    metadata JSON
);

CREATE INDEX idx_datasets_organization_id ON datasets(organization_id);
```

#### Column Mappings Table
```sql
CREATE TABLE column_mappings (
    id INTEGER PRIMARY KEY,
    dataset_id INTEGER,
    source_column STRING,
    canonical_column STRING,
    confidence_score FLOAT,
    user_confirmed BOOLEAN,
    created_at DATETIME,
    updated_at DATETIME
);

CREATE INDEX idx_column_mappings_dataset_id ON column_mappings(dataset_id);
```

### Data Profiling Output

For each dataset, the system generates:

```json
{
  "total_rows": 1000,
  "total_columns": 15,
  "columns": [
    {
      "name": "transaction_date",
      "type": "datetime64[ns]",
      "non_null_count": 1000,
      "null_count": 0,
      "null_percentage": 0.0,
      "unique_count": 500,
      "min_date": "2024-01-01",
      "max_date": "2024-12-31"
    },
    {
      "name": "amount",
      "type": "float64",
      "non_null_count": 950,
      "null_count": 50,
      "null_percentage": 5.0,
      "unique_count": 900,
      "min": 0.01,
      "max": 999999.99,
      "mean": 5000.50,
      "median": 2500.00,
      "std": 10000.00
    }
  ],
  "missing_values": {
    "amount": {
      "count": 50,
      "percentage": 5.0
    }
  },
  "duplicates": {
    "count": 10,
    "percentage": 1.0
  },
  "data_quality_issues": [
    {
      "type": "medium_missing_values",
      "column": "amount",
      "severity": "medium",
      "message": "Column 'amount' has 5.0% missing values",
      "percentage": 5.0
    }
  ]
}
```

## Frontend Implementation

### New Components

#### `FileUpload.tsx`
Drag-and-drop file upload component:
- Drag and drop support
- File type validation (CSV, XLSX, XLS)
- File size validation (100MB limit)
- Progress feedback
- Error handling

#### `DataProfile.tsx`
Data profile visualization:
- Dataset overview statistics
- Column-by-column breakdown
- Data quality issue highlighting
- Expandable column details
- Severity-based styling

### New Pages

#### `DataIngestion.tsx`
Complete data ingestion workflow:
- File upload interface
- Dataset list with status
- Dataset selection and details
- Data profile visualization
- Delete dataset functionality

## API Endpoints

### Upload File
```
POST /api/v1/datasets/upload
Content-Type: multipart/form-data

Request:
- file: File
- organization_id: string (default: "default")

Response:
{
  "file_name": "data.csv",
  "file_size": 1024000,
  "upload_status": "validated",
  "created_at": "2024-01-01T00:00:00"
}
```

### List Datasets
```
GET /api/v1/datasets?organization_id=default

Response:
[
  {
    "id": 1,
    "file_name": "data.csv",
    "organization_id": "default",
    "file_size": 1024000,
    "mime_type": "text/csv",
    "upload_status": "completed",
    "total_rows": 1000,
    "total_columns": 15,
    "created_at": "2024-01-01T00:00:00",
    "updated_at": "2024-01-01T00:01:00"
  }
]
```

### Get Dataset Details
```
GET /api/v1/datasets/{dataset_id}

Response:
{
  "id": 1,
  "file_name": "data.csv",
  "organization_id": "default",
  "file_size": 1024000,
  "mime_type": "text/csv",
  "upload_status": "completed",
  "total_rows": 1000,
  "total_columns": 15,
  "profile_data": { ... },
  "data_quality_issues": [ ... ],
  "column_mapping": { ... },
  "created_at": "2024-01-01T00:00:00",
  "updated_at": "2024-01-01T00:01:00"
}
```

### Preview Dataset
```
GET /api/v1/datasets/{dataset_id}/preview?limit=10

Response:
{
  "total_rows": 1000,
  "preview_rows": 10,
  "data": [
    {"date": "2024-01-01", "amount": 100.00, ...},
    ...
  ]
}
```

### Delete Dataset
```
DELETE /api/v1/datasets/{dataset_id}

Response:
{
  "message": "Dataset deleted successfully"
}
```

## Configuration

### Environment Variables

```bash
# MinIO
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET=financial-advisor
MINIO_SECURE=false

# File Upload
MAX_UPLOAD_SIZE_MB=100
ALLOWED_EXTENSIONS=csv,xlsx,xls
```

## Testing

### File Upload Testing
```bash
# Test CSV upload
curl -X POST http://localhost:8000/api/v1/datasets/upload \
  -F "file=@test.csv" \
  -F "organization_id=default"

# Test XLSX upload
curl -X POST http://localhost:8000/api/v1/datasets/upload \
  -F "file=@test.xlsx" \
  -F "organization_id=default"
```

### Docker Compose
```bash
# Start all services
docker-compose up

# Access MinIO console
# http://localhost:9001
# Username: minioadmin
# Password: minioadmin
```

## Data Quality Checks

The system automatically detects:

1. **High Missing Values** (>50% null)
   - Severity: HIGH
   - Action: Review data completeness

2. **Medium Missing Values** (20-50% null)
   - Severity: MEDIUM
   - Action: Consider imputation strategy

3. **High Duplicates** (>10% of rows)
   - Severity: HIGH
   - Action: Review data deduplication

4. **Empty Columns** (100% null)
   - Severity: MEDIUM
   - Action: Consider removing column

5. **Empty File** (0 rows)
   - Severity: CRITICAL
   - Action: File validation failed

## Column Mapping Strategy

The system attempts semantic mapping of source columns to canonical fields:

- **Revenue fields**: revenue, sales, total_sales, net_sales, income
- **Expense fields**: expenses, costs, cogs, cost_of_goods
- **Profit fields**: profit, net_profit, earnings, net_income
- **Date fields**: date, transaction_date, posting_date, value_date
- **Amount fields**: amount, total, value, quantity
- **Account fields**: account, account_number, account_id

Ambiguous mappings require user confirmation.

## Security Considerations

1. **File Validation**: Check extensions and MIME types
2. **Size Limits**: Enforce 100MB upload limit
3. **Organization Isolation**: Files organized by organization_id
4. **Storage Encryption**: MinIO supports server-side encryption
5. **Access Control**: API requires authentication (future phase)

## Future Enhancements

1. **Async Processing**: Background jobs for large files
2. **Data Validation Rules**: Custom validation rules per organization
3. **Automatic Type Inference**: Enhanced column type detection
4. **Data Transformation**: Built-in data cleaning utilities
5. **Partial Uploads**: Resume interrupted uploads
6. **Change Tracking**: Version history for datasets
7. **Data Notifications**: Alert on quality issues
8. **Machine Learning**: Anomaly detection, pattern discovery
