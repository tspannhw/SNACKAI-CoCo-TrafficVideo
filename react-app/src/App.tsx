import { useState, useEffect, useCallback } from 'react'
import { VideoAnalysis, DashboardMetrics, NycImage } from './types'
import MetricsGrid from './components/MetricsGrid'
import VideoList from './components/VideoList'
import TrafficChart from './components/TrafficChart'
import CameraMap from './components/CameraMap'
import { Camera, Activity, AlertTriangle, BarChart3, RefreshCw, WifiOff } from 'lucide-react'

const REFRESH_INTERVAL_MS = 60_000 // Auto-refresh every 60 seconds

function App() {
  const [analyses, setAnalyses] = useState<VideoAnalysis[]>([])
  const [nycImages, setNycImages] = useState<NycImage[]>([])
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null)
  const [selectedCamera, setSelectedCamera] = useState<string | null>(null)
  const [filterDensity, setFilterDensity] = useState<string>('all')
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)

  const fetchData = useCallback(async () => {
    try {
      setError(null)
      const [analysesRes, metricsRes, nycRes] = await Promise.all([
        fetch('/api/analyses?limit=50'),
        fetch('/api/metrics'),
        fetch('/api/nyc-images?limit=200'),
      ])

      if (!analysesRes.ok) {
        throw new Error(`Analyses API returned ${analysesRes.status}`)
      }
      if (!metricsRes.ok) {
        throw new Error(`Metrics API returned ${metricsRes.status}`)
      }

      const analysesData = await analysesRes.json()
      const metricsData = await metricsRes.json()
      const nycData = nycRes.ok ? await nycRes.json() : []

      setAnalyses(analysesData)
      setMetrics(metricsData)
      setNycImages(nycData)
      setLastUpdated(new Date())
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to fetch data'
      setError(message)
      console.error('Data fetch error:', err)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchData()
    const interval = setInterval(fetchData, REFRESH_INTERVAL_MS)
    return () => clearInterval(interval)
  }, [fetchData])

  const filteredAnalyses = analyses.filter(a =>
    filterDensity === 'all' || a.traffic_density === filterDensity
  )

  if (loading && !metrics) {
    return (
      <div className="min-h-screen bg-gray-900 flex items-center justify-center">
        <div className="text-center space-y-4">
          <RefreshCw className="w-10 h-10 text-snowflake-400 animate-spin mx-auto" />
          <p className="text-gray-300 text-lg">Connecting to Snowflake...</p>
          <p className="text-gray-500 text-sm">Loading real-time traffic analysis data</p>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-gray-900">
      {/* Header */}
      <header className="gradient-header px-6 py-4 shadow-lg">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Camera className="w-8 h-8 text-snowflake-300" />
            <div>
              <h1 className="text-2xl font-bold text-white">Traffic Video AI</h1>
              <p className="text-sm text-snowflake-200">Powered by Snowflake Cortex &middot; gemini-3.1-pro</p>
            </div>
          </div>
          <div className="flex items-center gap-4">
            <select
              value={filterDensity}
              onChange={e => setFilterDensity(e.target.value)}
              className="bg-gray-800 text-white border border-gray-600 rounded-lg px-3 py-2 text-sm"
            >
              <option value="all">All Density</option>
              <option value="empty">Empty</option>
              <option value="light">Light</option>
              <option value="moderate">Moderate</option>
              <option value="heavy">Heavy</option>
              <option value="gridlock">Gridlock</option>
            </select>
            {error ? (
              <div className="flex items-center gap-2 text-sm text-red-400">
                <WifiOff className="w-4 h-4" />
                <span>Disconnected</span>
              </div>
            ) : (
              <div className="flex items-center gap-2 text-sm text-green-400">
                <Activity className="w-4 h-4" />
                <span>Live</span>
              </div>
            )}
            <button
              onClick={fetchData}
              className="p-2 rounded-lg bg-gray-800 hover:bg-gray-700 transition-colors"
              title="Refresh data"
            >
              <RefreshCw className="w-4 h-4 text-gray-300" />
            </button>
          </div>
        </div>
      </header>

      {/* Error Banner */}
      {error && (
        <div className="bg-red-900/50 border-b border-red-800 px-6 py-3">
          <div className="max-w-7xl mx-auto flex items-center gap-2 text-sm text-red-300">
            <AlertTriangle className="w-4 h-4" />
            <span>{error}</span>
            <button
              onClick={fetchData}
              className="ml-auto text-red-200 underline hover:text-white"
            >
              Retry
            </button>
          </div>
        </div>
      )}

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-6 py-6 space-y-6">
        {/* Metrics Row */}
        {metrics && <MetricsGrid metrics={metrics} />}

        {/* Map + Charts Row */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <CameraMap
            analyses={filteredAnalyses}
            nycImages={nycImages}
            selectedCamera={selectedCamera}
            onSelectCamera={setSelectedCamera}
          />
          <TrafficChart analyses={filteredAnalyses} />
        </div>

        {/* Video Analysis Results */}
        <div className="bg-gray-800 rounded-xl p-6 card-glow">
          <div className="flex items-center gap-2 mb-4">
            <BarChart3 className="w-5 h-5 text-snowflake-400" />
            <h2 className="text-lg font-semibold text-white">Recent Video Analysis</h2>
            {filteredAnalyses.some(a => a.incidents_detected) && (
              <span className="ml-auto flex items-center gap-1 text-sm text-red-400">
                <AlertTriangle className="w-4 h-4" />
                Active Incidents
              </span>
            )}
          </div>
          <VideoList analyses={filteredAnalyses} />
        </div>
      </main>

      {/* Footer */}
      <footer className="text-center py-4 text-gray-500 text-sm space-y-1">
        <p>511NY Traffic Camera Data &middot; Snowflake Cortex AI &middot; gemini-3.1-pro</p>
        {lastUpdated && (
          <p className="text-gray-600 text-xs">
            Last updated: {lastUpdated.toLocaleTimeString()}
          </p>
        )}
      </footer>
    </div>
  )
}

export default App
