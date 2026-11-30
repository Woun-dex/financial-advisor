import { useEffect, useState } from 'react'
import { apiClient } from '@/api/client'

interface HealthStatus {
  status: string
  service: string
  version: string
}

export default function Dashboard() {
  const [status, setStatus] = useState<HealthStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const fetchHealth = async () => {
      try {
        const response = await apiClient.get('/health')
        setStatus(response.data)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to fetch health status')
      } finally {
        setLoading(false)
      }
    }

    fetchHealth()
  }, [])

  if (loading) {
    return <div className="text-center py-8">Loading...</div>
  }

  if (error) {
    return <div className="text-center py-8 text-red-600">Error: {error}</div>
  }

  return (
    <div>
      <h1 className="text-3xl font-bold mb-8">Dashboard</h1>

      {status && (
        <div className="bg-white rounded-lg shadow p-6">
          <h2 className="text-xl font-semibold mb-4">API Status</h2>
          <div className="space-y-2">
            <p>
              <strong>Status:</strong>{' '}
              <span className="text-green-600">{status.status}</span>
            </p>
            <p>
              <strong>Service:</strong> {status.service}
            </p>
            <p>
              <strong>Version:</strong> {status.version}
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
