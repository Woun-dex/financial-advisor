import { useState } from 'react'

interface ColumnProfile {
  name: string
  type: string
  non_null_count: number
  null_count: number
  null_percentage: number
  unique_count: number
  min?: number
  max?: number
  mean?: number
  median?: number
  std?: number
}

interface DataQualityIssue {
  type: string
  severity: 'low' | 'medium' | 'high' | 'critical'
  message: string
  column?: string
  percentage?: number
}

interface DataProfileProps {
  totalRows: number
  totalColumns: number
  columns: ColumnProfile[]
  dataQualityIssues: DataQualityIssue[]
  duplicates: {
    count: number
    percentage: number
  }
}

export default function DataProfile({
  totalRows,
  totalColumns,
  columns,
  dataQualityIssues,
  duplicates,
}: DataProfileProps) {
  const [expandedColumn, setExpandedColumn] = useState<string | null>(null)

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'critical':
        return 'bg-red-50 border-red-200'
      case 'high':
        return 'bg-orange-50 border-orange-200'
      case 'medium':
        return 'bg-yellow-50 border-yellow-200'
      default:
        return 'bg-blue-50 border-blue-200'
    }
  }

  const getSeverityBadgeColor = (severity: string) => {
    switch (severity) {
      case 'critical':
        return 'bg-red-100 text-red-800'
      case 'high':
        return 'bg-orange-100 text-orange-800'
      case 'medium':
        return 'bg-yellow-100 text-yellow-800'
      default:
        return 'bg-blue-100 text-blue-800'
    }
  }

  return (
    <div className="space-y-6">
      {/* Summary Statistics */}
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold mb-4">Dataset Overview</h3>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="bg-blue-50 rounded p-4">
            <p className="text-gray-600 text-sm">Total Rows</p>
            <p className="text-2xl font-bold text-blue-600">{totalRows.toLocaleString()}</p>
          </div>
          <div className="bg-green-50 rounded p-4">
            <p className="text-gray-600 text-sm">Total Columns</p>
            <p className="text-2xl font-bold text-green-600">{totalColumns}</p>
          </div>
          <div className="bg-purple-50 rounded p-4">
            <p className="text-gray-600 text-sm">Duplicates</p>
            <p className="text-2xl font-bold text-purple-600">{duplicates.count.toLocaleString()}</p>
            <p className="text-xs text-gray-500">{duplicates.percentage.toFixed(1)}%</p>
          </div>
          <div className="bg-orange-50 rounded p-4">
            <p className="text-gray-600 text-sm">Data Quality Issues</p>
            <p className="text-2xl font-bold text-orange-600">{dataQualityIssues.length}</p>
          </div>
        </div>
      </div>

      {/* Data Quality Issues */}
      {dataQualityIssues.length > 0 && (
        <div className="bg-white rounded-lg shadow p-6">
          <h3 className="text-lg font-semibold mb-4">Data Quality Issues</h3>
          <div className="space-y-2">
            {dataQualityIssues.map((issue, index) => (
              <div
                key={index}
                className={`border rounded p-4 ${getSeverityColor(issue.severity)}`}
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <p className="font-medium text-gray-900">{issue.message}</p>
                    {issue.column && (
                      <p className="text-sm text-gray-600 mt-1">Column: <code className="bg-gray-200 px-2 py-1 rounded">{issue.column}</code></p>
                    )}
                  </div>
                  <span className={`ml-2 px-3 py-1 rounded-full text-xs font-medium whitespace-nowrap ${getSeverityBadgeColor(issue.severity)}`}>
                    {issue.severity}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Column Details */}
      <div className="bg-white rounded-lg shadow p-6">
        <h3 className="text-lg font-semibold mb-4">Column Details</h3>
        <div className="space-y-2">
          {columns.map((column) => (
            <div key={column.name} className="border rounded">
              <button
                onClick={() => setExpandedColumn(expandedColumn === column.name ? null : column.name)}
                className="w-full px-4 py-3 text-left hover:bg-gray-50 transition flex justify-between items-center"
              >
                <div>
                  <p className="font-medium text-gray-900">{column.name}</p>
                  <p className="text-sm text-gray-600">{column.type}</p>
                </div>
                <svg
                  className={`w-5 h-5 text-gray-500 transition-transform ${
                    expandedColumn === column.name ? 'transform rotate-180' : ''
                  }`}
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 14l-7 7m0 0l-7-7m7 7V3" />
                </svg>
              </button>

              {expandedColumn === column.name && (
                <div className="px-4 py-3 bg-gray-50 border-t space-y-3">
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-4 text-sm">
                    <div>
                      <p className="text-gray-600">Non-Null</p>
                      <p className="font-medium">{column.non_null_count.toLocaleString()}</p>
                    </div>
                    <div>
                      <p className="text-gray-600">Missing</p>
                      <p className="font-medium text-orange-600">
                        {column.null_count} ({column.null_percentage.toFixed(1)}%)
                      </p>
                    </div>
                    <div>
                      <p className="text-gray-600">Unique</p>
                      <p className="font-medium">{column.unique_count.toLocaleString()}</p>
                    </div>

                    {column.min !== undefined && (
                      <>
                        <div>
                          <p className="text-gray-600">Min</p>
                          <p className="font-medium">{column.min?.toFixed(2)}</p>
                        </div>
                        <div>
                          <p className="text-gray-600">Max</p>
                          <p className="font-medium">{column.max?.toFixed(2)}</p>
                        </div>
                        <div>
                          <p className="text-gray-600">Mean</p>
                          <p className="font-medium">{column.mean?.toFixed(2)}</p>
                        </div>
                      </>
                    )}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
