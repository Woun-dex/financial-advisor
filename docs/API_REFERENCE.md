# API Reference

Complete API documentation for the Financial Advisor backend.

## Base URL

```
http://localhost:8000/api/v1
```

## Authentication

Currently, all endpoints are public. Authentication will be added in Sprint 3.

## Common Response Format

### Success Response (2xx)
```json
{
  "data": { ... },
  "status": "success"
}
```

### Error Response (4xx, 5xx)
```json
{
  "detail": "Error message description",
  "status": "error",
  "error_code": "ERROR_TYPE"
}
```

## Datasets API

### Upload File

Upload a CSV, XLSX, or XLS file for processing.

**Endpoint**
```
POST /datasets/upload
```

**Request**
- Content-Type: `multipart/form-data`
- Parameters:
  - `file` (required): Binary file data
  - `organization_id` (optional): Organization identifier (default: "default")

**Example**
```bash
curl -X POST http://localhost:8000/api/v1/datasets/upload \
  -F "file=@data.csv" \
  -F "organization_id=my-org"
```

**Response** (200 OK)
```json
{
  "file_name": "data.csv",
  "file_size": 1024000,
  "upload_status": "validated",
  "created_at": "2024-01-01T12:00:00"
}
```

**Error Responses**
- 400: Unsupported file type
- 413: File exceeds size limit
- 500: Upload failed

---

### List Datasets

Get all datasets for an organization.

**Endpoint**
```
GET /datasets
```

**Query Parameters**
- `organization_id` (optional): Filter by organization (default: "default")

**Example**
```bash
curl http://localhost:8000/api/v1/datasets?organization_id=my-org
```

**Response** (200 OK)
```json
[
  {
    "id": 1,
    "file_name": "data.csv",
    "organization_id": "my-org",
    "file_size": 1024000,
    "mime_type": "text/csv",
    "upload_status": "completed",
    "total_rows": 1000,
    "total_columns": 15,
    "error_message": null,
    "created_at": "2024-01-01T12:00:00",
    "updated_at": "2024-01-01T12:05:00"
  }
]
```

---

### Get Dataset Details

Retrieve full details including data profile.

**Endpoint**
```
GET /datasets/{dataset_id}
```

**Path Parameters**
- `dataset_id` (required): Dataset ID

**Example**
```bash
curl http://localhost:8000/api/v1/datasets/1
```

**Response** (200 OK)
```json
{
  "id": 1,
  "file_name": "data.csv",
  "organization_id": "my-org",
  "file_size": 1024000,
  "mime_type": "text/csv",
  "upload_status": "completed",
  "total_rows": 1000,
  "total_columns": 15,
  "profile_data": {
    "total_rows": 1000,
    "total_columns": 15,
    "columns": [
      {
        "name": "transaction_date",
        "type": "datetime64[ns]",
        "non_null_count": 1000,
        "null_count": 0,
        "null_percentage": 0.0,
        "unique_count": 500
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
    }
  },
  "data_quality_issues": [
    {
      "type": "medium_missing_values",
      "column": "amount",
      "severity": "medium",
      "message": "Column 'amount' has 5.0% missing values",
      "percentage": 5.0
    }
  ],
  "column_mapping": {
    "transaction_date": "date",
    "amount": "amount",
    "customer_id": "account"
  },
  "created_at": "2024-01-01T12:00:00",
  "updated_at": "2024-01-01T12:05:00"
}
```

**Error Responses**
- 404: Dataset not found

---

### Preview Dataset

Get a preview of the first N rows.

**Endpoint**
```
GET /datasets/{dataset_id}/preview
```

**Path Parameters**
- `dataset_id` (required): Dataset ID

**Query Parameters**
- `limit` (optional): Number of rows to return (default: 10)

**Example**
```bash
curl http://localhost:8000/api/v1/datasets/1/preview?limit=5
```

**Response** (200 OK)
```json
{
  "total_rows": 1000,
  "preview_rows": 5,
  "data": [
    {
      "transaction_date": "2024-01-01",
      "amount": 100.00,
      "customer_id": "C001",
      "product": "Product A"
    },
    {
      "transaction_date": "2024-01-02",
      "amount": 200.00,
      "customer_id": "C002",
      "product": "Product B"
    }
  ]
}
```

**Error Responses**
- 404: Dataset not found
- 500: Error previewing dataset

---

### Delete Dataset

Delete a dataset and its associated file.

**Endpoint**
```
DELETE /datasets/{dataset_id}
```

**Path Parameters**
- `dataset_id` (required): Dataset ID

**Example**
```bash
curl -X DELETE http://localhost:8000/api/v1/datasets/1
```

**Response** (200 OK)
```json
{
  "message": "Dataset deleted successfully"
}
```

**Error Responses**
- 404: Dataset not found
- 500: Error deleting dataset

---

## Health Check API

### Overall Health

**Endpoint**
```
GET /health
```

**Response** (200 OK)
```json
{
  "status": "healthy",
  "service": "Financial Advisor API",
  "version": "0.1.0"
}
```

---

### Liveness Probe

**Endpoint**
```
GET /health/live
```

**Response** (200 OK)
```json
{
  "status": "alive"
}
```

---

### Readiness Probe

**Endpoint**
```
GET /health/ready
```

**Response** (200 OK)
```json
{
  "status": "ready"
}
```

---

## Data Types

### Upload Status
- `pending`: File received, awaiting processing
- `validating`: File format validation in progress
- `validated`: File format is valid
- `parsing`: Parsing file contents
- `parsed`: File parsed successfully
- `profiling`: Generating data profile
- `completed`: All processing complete
- `failed`: Processing failed

### Data Quality Issue Severity
- `critical`: File is unusable (empty, etc.)
- `high`: Serious data quality issues
- `medium`: Moderate issues to review
- `low`: Minor issues

### Column Types
- Numeric: `int64`, `float64`, `int32`, `float32`
- Datetime: `datetime64[ns]`, `datetime64[ms]`
- String: `object`, `string`
- Boolean: `bool`

---

## Error Codes

| Code | Status | Description |
|------|--------|-------------|
| 400 | Bad Request | Invalid request parameters |
| 404 | Not Found | Resource does not exist |
| 413 | Payload Too Large | File exceeds size limit |
| 422 | Unprocessable Entity | Validation failed |
| 500 | Internal Server Error | Server error |

---

## Rate Limiting

Currently not implemented. Will be added in future versions.

---

## Pagination

Currently not implemented. Future endpoints will support:
- `page`: Page number (1-indexed)
- `size`: Items per page
- `sort`: Sort field and direction

---

## Filtering

Planned for future versions:
- Filter by upload_status
- Filter by date range
- Filter by organization
- Full-text search on file names

---

## Examples

### Complete Upload Workflow

1. **Upload file**
```bash
curl -X POST http://localhost:8000/api/v1/datasets/upload \
  -F "file=@sales.csv" \
  -F "organization_id=sales-team"
```

2. **List datasets**
```bash
curl http://localhost:8000/api/v1/datasets?organization_id=sales-team
```

3. **Get full details**
```bash
curl http://localhost:8000/api/v1/datasets/1
```

4. **Preview data**
```bash
curl http://localhost:8000/api/v1/datasets/1/preview?limit=20
```

5. **Delete when done**
```bash
curl -X DELETE http://localhost:8000/api/v1/datasets/1
```

---

## SDK Usage

### Python
```python
import requests

# Upload
files = {'file': open('data.csv', 'rb')}
data = {'organization_id': 'my-org'}
response = requests.post('http://localhost:8000/api/v1/datasets/upload', 
                        files=files, data=data)
dataset = response.json()

# Get details
response = requests.get(f'http://localhost:8000/api/v1/datasets/{dataset["id"]}')
profile = response.json()
```

### JavaScript/TypeScript
```typescript
import axios from 'axios';

// Upload
const formData = new FormData();
formData.append('file', file);
formData.append('organization_id', 'my-org');

const response = await axios.post(
  'http://localhost:8000/api/v1/datasets/upload',
  formData,
  { headers: { 'Content-Type': 'multipart/form-data' } }
);

// Get details
const details = await axios.get(
  `http://localhost:8000/api/v1/datasets/${response.data.id}`
);
```

### cURL
```bash
# Upload
curl -X POST http://localhost:8000/api/v1/datasets/upload \
  -F "file=@data.csv" \
  -F "organization_id=my-org"

# Get details
curl http://localhost:8000/api/v1/datasets/1

# Delete
curl -X DELETE http://localhost:8000/api/v1/datasets/1
```

---

## Best Practices

1. **Handle errors gracefully**: Check HTTP status codes and error details
2. **Validate file sizes**: Client-side validation reduces server load
3. **Use organization IDs**: Isolate data between organizations/teams
4. **Cache profiles**: Profile data doesn't change, cache on client
5. **Implement retry logic**: For transient failures
6. **Monitor health**: Check health endpoints before operations
7. **Paginate large lists**: Use pagination once implemented

---

## Changelog

### Version 0.1.0 (Current)
- File upload endpoint
- Data profiling
- Quality checks
- Dataset CRUD operations

### Future Versions
- Authentication & authorization
- Pagination & filtering
- Webhook support
- Batch operations
- Advanced profiling
- Data transformation
