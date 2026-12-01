import { useState, useRef } from 'react'
import { apiClient } from '@/api/client'

interface UploadResponse {
  file_name: string
  file_size: number
  upload_status: string
  created_at: string
}

interface FileUploadProps {
  onUploadSuccess?: (response: UploadResponse) => void
  organizationId?: string
}

export default function FileUpload({ onUploadSuccess, organizationId = 'default' }: FileUploadProps) {
  const [isDragging, setIsDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(true)
  }

  const handleDragLeave = () => {
    setIsDragging(false)
  }

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)

    const files = e.dataTransfer.files
    if (files.length > 0) {
      await uploadFile(files[0])
    }
  }

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.currentTarget.files
    if (files && files.length > 0) {
      await uploadFile(files[0])
    }
  }

  const uploadFile = async (file: File) => {
    setError(null)
    setSuccess(null)
    setUploading(true)

    const allowedTypes = ['text/csv', 'application/vnd.ms-excel', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet']
    const maxSize = 100 * 1024 * 1024 // 100MB

    if (!allowedTypes.includes(file.type) && !file.name.match(/\.(csv|xlsx|xls)$/i)) {
      setError('File type not supported. Please upload CSV or Excel files.')
      setUploading(false)
      return
    }

    if (file.size > maxSize) {
      setError('File size exceeds 100MB limit.')
      setUploading(false)
      return
    }

    try {
      const formData = new FormData()
      formData.append('file', file)
      formData.append('organization_id', organizationId)

      const response = await apiClient.post<UploadResponse>(
        '/datasets/upload',
        formData,
        {
          headers: {
            'Content-Type': 'multipart/form-data',
          },
        }
      )

      setSuccess(`File "${file.name}" uploaded successfully!`)
      if (onUploadSuccess) {
        onUploadSuccess(response.data)
      }

      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
    } catch (err) {
      const errorMsg = err instanceof Error ? err.message : 'Upload failed'
      setError(`Upload failed: ${errorMsg}`)
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="max-w-md mx-auto">
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`border-2 border-dashed rounded-lg p-8 text-center transition ${
          isDragging ? 'border-blue-500 bg-blue-50' : 'border-gray-300 bg-gray-50'
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".csv,.xlsx,.xls"
          onChange={handleFileSelect}
          disabled={uploading}
          className="hidden"
          id="file-input"
        />

        <label htmlFor="file-input" className="cursor-pointer block">
          <div className="mb-2">
            <svg
              className="w-12 h-12 mx-auto text-gray-400"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M12 4v16m8-8H4"
              />
            </svg>
          </div>
          <p className="text-gray-700 font-medium">
            {uploading ? 'Uploading...' : 'Drag and drop your file here'}
          </p>
          <p className="text-gray-500 text-sm">or click to browse</p>
        </label>

        <p className="text-xs text-gray-500 mt-4">
          Supported formats: CSV, Excel (.xlsx, .xls) up to 100MB
        </p>
      </div>

      {error && (
        <div className="mt-4 p-4 bg-red-50 border border-red-200 rounded-lg">
          <p className="text-red-800 text-sm">{error}</p>
        </div>
      )}

      {success && (
        <div className="mt-4 p-4 bg-green-50 border border-green-200 rounded-lg">
          <p className="text-green-800 text-sm">{success}</p>
        </div>
      )}
    </div>
  )
}
