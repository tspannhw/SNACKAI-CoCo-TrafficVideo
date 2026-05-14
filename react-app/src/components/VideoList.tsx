import { VideoAnalysis } from '../types'
import { AlertTriangle, Clock, MapPin } from 'lucide-react'

interface VideoListProps {
  analyses: VideoAnalysis[]
}

const densityColors: Record<string, string> = {
  empty: 'bg-gray-600',
  light: 'bg-green-500',
  moderate: 'bg-yellow-500',
  heavy: 'bg-orange-500',
  gridlock: 'bg-red-500',
}

export default function VideoList({ analyses }: VideoListProps) {
  if (analyses.length === 0) {
    return (
      <p className="text-gray-500 text-center py-8">
        No video analyses to display. Run ./manage.sh fetch --analyze to get started.
      </p>
    )
  }

  return (
    <div className="space-y-3">
      {analyses.map(a => (
        <div
          key={a.video_id}
          className={`rounded-lg p-4 border ${
            a.incidents_detected
              ? 'bg-red-950/30 border-red-800/50'
              : 'bg-gray-900/50 border-gray-700/50'
          } hover:border-snowflake-600/50 transition-colors`}
        >
          <div className="flex items-start justify-between gap-4">
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 mb-1">
                <span
                  className={`inline-block w-2.5 h-2.5 rounded-full ${densityColors[a.traffic_density]}`}
                />
                <h3 className="font-medium text-white truncate">{a.camera_name}</h3>
                {a.incidents_detected && (
                  <AlertTriangle className="w-4 h-4 text-red-400 flex-shrink-0" />
                )}
              </div>
              <p className="text-sm text-gray-300 mb-2">{a.ai_summary}</p>
              <div className="flex flex-wrap gap-3 text-xs text-gray-400">
                <span className="flex items-center gap-1">
                  <MapPin className="w-3 h-3" />
                  {a.roadway} {a.direction}
                </span>
                <span className="flex items-center gap-1">
                  <Clock className="w-3 h-3" />
                  {new Date(a.capture_timestamp).toLocaleString()}
                </span>
                <span>Vehicles: {a.vehicle_count}</span>
                <span>Speed: {a.speed_estimate}</span>
                {a.incidents_detected && (
                  <span className="text-red-400">
                    Incident: {a.incident_types_text} ({a.incident_severity})
                  </span>
                )}
              </div>
            </div>
            <div className="flex flex-col items-end gap-1 flex-shrink-0">
              <span className="text-xs font-medium px-2 py-1 rounded bg-gray-700 text-gray-300 capitalize">
                {a.traffic_density}
              </span>
              <span className="text-xs text-gray-500">{a.weather_visibility}</span>
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}
