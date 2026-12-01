import { useState, useEffect } from 'react'
import { apiClient } from '@/api/client'
import FileUpload from '@/components/FileUpload'
import DataProfile from '@/components/DataProfile'

interface Dataset {
  id: number
  file_name: string
  file_size: number
  upload_status: string
  total_rows?: number
  total_columns?: number
  created_at: string
}

interface DetailedDataset extends Dataset {
  profile_data?: {
    total_rows: number
    total_columns: number
    columns: Array<any>
    missing_values: Record<string, any>
    duplicates: { count: number; percentage: number }
  }
  data_quality_issues?: Array<{
    type: string
    severity: string
    message: string
    column?: string
    percentage?: number
  }>
  column_mapping?: Record<string, string>
}

export default function DataIngestion() {
  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [selectedDataset, setSelectedDataset] = useState<DetailedDataset | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetchDatasets()
  }, [])

  const fetchDatasets = async () => {
    setLoading(true)
    setError(null)
    try {
      const response = await apiClient.get<Dataset[]>('/datasets')
      setDatasets(response.data)
    } catch (err) {
      setError('Failed to fetch datasets')
    } finally {
      setLoading(false)
    }
  }

  const handleUploadSuccess = async () => {
    await fetchDatasets()
  }

  const handleSelectDataset = async (datasetId: number) => {
    setLoading(true)
    setError(null)
    try {
      const response = await apiClient.get<DetailedDataset>(`/datasets/${datasetId}`)
      setSelectedDataset(response.data)
    } catch (err) {
      setError('Failed to fetch dataset details')
    } finally {
      setLoading(false)
    }
  }

  const handleDeleteDataset = async (datasetId: number) => {
    if (window.confirm('Are you sure you want to delete this dataset?')) {
      try {
        await apiClient.delete(`/datasets/${datasetId}`)
        await fetchDatasets()
        if (selectedDataset?.id === datasetId) {
          setSelectedDataset(null)
        }
      } catch (err) {
        setError('Failed to delete dataset')
      }
    }
  }

  return (
    <div className="max-w-6xl mx-auto">
      <h1 className="text-3xl font-bold mb-8">Data Ingestion</h1>

      {error && (
        <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg">
          <p className="text-red-800">{error}</p>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Upload Section */}
        <div className="lg:col-span-1">
          <div className="bg-white rounded-lg shadow p-6">
            <h2 className="text-xl font-semibold mb-4">Upload New File</h2>
            <FileUpload onUploadSuccess={handleUploadSuccess} />
          </div>

          {/* Datasets List */}
          <div className="bg-white rounded-lg shadow p-6 mt-6">
            <h2 className="text-xl font-semibold mb-4">Your Datasets</h2>

            {loading && datasets.length === 0 ? (
              <div className="text-center py-8 text-gray-500">Loading...</div>
            ) : datasets.length === 0 ? (
              <div className="text-center py-8 text-gray-500">No datasets yet</div>
            ) : (
              <div className="space-y-2">
                {datasets.map((dataset) => (
                  <div
                    key={dataset.id}
                    onClick={() => handleSelectDataset(dataset.id)}
                    className={`p-3 rounded border cursor-pointer transition ${
                      selectedDataset?.id === dataset.id
                        ? 'bg-blue-50 border-blue-300'
                        : 'bg-gray-50 border-gray-200 hover:border-gray-300'
                    }`}
                  >
                    <p className="font-medium text-sm text-gray-900 truncate">{dataset.file_name}</p>
                    <p className="text-xs text-gray-600 mt-1">
                      {(dataset.file_size / 1024 / 1024).toFixed(2)} MB
                    </p>
                    <p className={`text-xs mt-1 ${
                      dataset.upload_status === 'completed'
                        ? 'text-green-600'
                        : dataset.upload_status === 'failed'
                        ? 'text-red-600'
                        : 'text-yellow-600'
                    }`}>
                      {dataset.upload_status}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Profile Section */}
        <div className="lg:col-span-2">
          {selectedDataset ? (
            <div className="space-y-4">
              <div className="bg-white rounded-lg shadow p-6">
                <div className="flex justify-between items-start mb-4">
                  <div>
                    <h2 className="text-2xl font-bold text-gray-900">{selectedDataset.file_name}</h2>
                    <p className="text-gray-600 text-sm mt-1">
                      Uploaded: {new Date(selectedDataset.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <button
                    onClick={() => handleDeleteDataset(selectedDataset.id)}
                    className="px-4 py-2 bg-red-50 text-red-600 rounded hover:bg-red-100 transition text-sm"
                  >
                    Delete
                  </button>
                </div>
              </div>

              {selectedDataset.profile_data ? (
                <DataProfile
                  totalRows={selectedDataset.profile_data.total_rows}
                  totalColumns={selectedDataset.profile_data.total_columns}
                  columns={selectedDataset.profile_data.columns}
                  dataQualityIssues={selectedDataset.data_quality_issues || []}
                  duplicates={selectedDataset.profile_data.duplicates}
                />
              ) : (
                <div className="bg-white rounded-lg shadow p-6 text-center py-12 text-gray-500">
                  Loading profile data...
                </div>
              )}
            </div>
          ) : (
            <div className="bg-white rounded-lg shadow p-6 text-center py-12 text-gray-500">
              <p>Select a dataset to view its profile</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
