import { VideoAnalysis, NycImage } from '../types'
import { MapPin, X, AlertTriangle } from 'lucide-react'

interface CameraMapProps {
  analyses: VideoAnalysis[]
  nycImages?: NycImage[]
  selectedCamera: string | null
  onSelectCamera: (id: string | null) => void
}

const densityColors: Record<string, string> = {
  empty: '#6b7280',
  light: '#22c55e',
  moderate: '#eab308',
  heavy: '#f97316',
  gridlock: '#ef4444',
}

const densityLabels: Record<string, string> = {
  empty: 'Empty',
  light: 'Light',
  moderate: 'Moderate',
  heavy: 'Heavy',
  gridlock: 'Gridlock',
}

export default function CameraMap({ analyses, nycImages = [], selectedCamera, onSelectCamera }: CameraMapProps) {
  const selectedAnalysis = selectedCamera
    ? analyses.find(a => a.camera_id === selectedCamera)
    : null

  // Filter to only analyses with valid coordinates
  const mappableAnalyses = analyses.filter(a =>
    a.latitude != null && a.longitude != null &&
    a.latitude !== 0 && a.longitude !== 0 &&
    !isNaN(a.latitude) && !isNaN(a.longitude)
  )

  // Filter NYC images with valid coordinates
  const mappableNyc = nycImages.filter(n =>
    n.latitude != null && n.longitude != null &&
    n.latitude !== 0 && n.longitude !== 0 &&
    !isNaN(n.latitude) && !isNaN(n.longitude)
  )

  // Auto-fit bounds to all data with padding
  const allLats = [...mappableAnalyses.map(a => a.latitude), ...mappableNyc.map(n => n.latitude)]
  const allLngs = [...mappableAnalyses.map(a => a.longitude), ...mappableNyc.map(n => n.longitude)]

  const minLat = allLats.length > 0 ? Math.min(...allLats) : 42.0
  const maxLat = allLats.length > 0 ? Math.max(...allLats) : 44.0
  const minLng = allLngs.length > 0 ? Math.min(...allLngs) : -79.0
  const maxLng = allLngs.length > 0 ? Math.max(...allLngs) : -73.0

  // Add 20% padding so dots aren't at edges
  const latSpan = (maxLat - minLat) || 1.0
  const lngSpan = (maxLng - minLng) || 1.0
  const padLat = latSpan * 0.20
  const padLng = lngSpan * 0.20

  const bMinLat = minLat - padLat
  const bMaxLat = maxLat + padLat
  const bMinLng = minLng - padLng
  const bMaxLng = maxLng + padLng

  const totalLat = bMaxLat - bMinLat
  const totalLng = bMaxLng - bMinLng

  // Project geo coords to percentage positions
  const project = (lat: number, lng: number) => ({
    x: ((lng - bMinLng) / totalLng) * 100,
    y: ((bMaxLat - lat) / totalLat) * 100,
  })

  return (
    <div className="bg-gray-800 rounded-xl p-6 card-glow">
      <h3 className="text-sm font-medium text-gray-400 mb-3">
        Camera Locations
        {mappableAnalyses.length > 0 && (
          <span className="ml-2 text-gray-500">({mappableAnalyses.length} points)</span>
        )}
      </h3>

      <div
        className="relative bg-gray-900 rounded-lg"
        style={{ height: 340, position: 'relative' }}
      >
        {mappableAnalyses.length === 0 ? (
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <div className="text-center text-gray-500">
              <MapPin className="w-8 h-8 mx-auto mb-2 opacity-50" />
              <p className="text-sm">No cameras with coordinates</p>
              <p className="text-xs mt-1">Run ./manage.sh fetch --analyze to load data</p>
            </div>
          </div>
        ) : (
          <>
            {/* Map background with visible grid and NY state region */}
            <svg
              style={{ position: 'absolute', top: 0, left: 0, width: '100%', height: '100%' }}
              viewBox="0 0 100 100"
              preserveAspectRatio="none"
            >
              {/* Dark water/land distinction */}
              <rect width="100" height="100" fill="#0f1724" />
              {/* Land mass area (lighter region representing NY) */}
              <path
                d="M5,15 L95,15 L95,95 L5,95 Z"
                fill="#1a2332"
                stroke="#29B5E8"
                strokeWidth="0.3"
                opacity="0.6"
              />
              {/* Grid lines */}
              {Array.from({ length: 11 }).map((_, i) => (
                <line key={`h${i}`} x1="0" y1={i * 10} x2="100" y2={i * 10} stroke="#29B5E8" strokeWidth="0.15" opacity="0.4" />
              ))}
              {Array.from({ length: 11 }).map((_, i) => (
                <line key={`v${i}`} x1={i * 10} y1="0" x2={i * 10} y2="100" stroke="#29B5E8" strokeWidth="0.15" opacity="0.4" />
              ))}
              {/* Highway-like lines for visual reference */}
              <line x1="10" y1="50" x2="90" y2="50" stroke="#374151" strokeWidth="0.4" strokeDasharray="2,1" />
              <line x1="50" y1="10" x2="50" y2="90" stroke="#374151" strokeWidth="0.4" strokeDasharray="2,1" />
              <line x1="10" y1="30" x2="90" y2="70" stroke="#374151" strokeWidth="0.3" strokeDasharray="2,1" />
            </svg>

            {/* Camera dots - using inline styles to guarantee rendering */}
            {mappableAnalyses.map(a => {
              const pos = project(a.latitude, a.longitude)
              const isSelected = selectedCamera === a.camera_id
              const color = densityColors[a.traffic_density] || '#6b7280'
              const clampX = Math.max(8, Math.min(92, pos.x))
              const clampY = Math.max(8, Math.min(92, pos.y))

              return (
                <div
                  key={a.video_id}
                  style={{
                    position: 'absolute',
                    left: `${clampX}%`,
                    top: `${clampY}%`,
                    transform: 'translate(-50%, -50%)',
                    zIndex: isSelected ? 20 : 10,
                    cursor: 'pointer',
                  }}
                  onClick={() => onSelectCamera(isSelected ? null : a.camera_id)}
                  title={a.camera_name || a.camera_id}
                >
                  <div
                    style={{
                      width: isSelected ? 24 : 16,
                      height: isSelected ? 24 : 16,
                      borderRadius: '50%',
                      backgroundColor: color,
                      border: isSelected ? '3px solid white' : '2px solid rgba(255,255,255,0.6)',
                      boxShadow: isSelected ? '0 0 12px rgba(41,181,232,0.6)' : '0 2px 4px rgba(0,0,0,0.5)',
                      transition: 'all 0.2s ease',
                    }}
                  />
                  {a.incidents_detected && (
                    <span
                      style={{
                        position: 'absolute',
                        top: -2,
                        right: -2,
                        width: 8,
                        height: 8,
                        borderRadius: '50%',
                        backgroundColor: '#ef4444',
                        animation: 'ping 1s infinite',
                      }}
                    />
                  )}
                  {/* Camera name label for selected */}
                  {isSelected && (
                    <div
                      style={{
                        position: 'absolute',
                        top: '100%',
                        left: '50%',
                        transform: 'translateX(-50%)',
                        marginTop: 4,
                        background: '#1f2937',
                        border: '1px solid #374151',
                        borderRadius: 6,
                        padding: '3px 8px',
                        whiteSpace: 'nowrap',
                        fontSize: 11,
                        color: 'white',
                        zIndex: 25,
                      }}
                    >
                      {a.camera_name || a.camera_id}
                    </div>
                  )}
                </div>
              )
            })}

            {/* NYC Traffic Image dots (cyan) */}
            {mappableNyc.map(n => {
              const pos = project(n.latitude, n.longitude)
              const clampX = Math.max(8, Math.min(92, pos.x))
              const clampY = Math.max(8, Math.min(92, pos.y))

              return (
                <div
                  key={`nyc-${n.camera_id}`}
                  style={{
                    position: 'absolute',
                    left: `${clampX}%`,
                    top: `${clampY}%`,
                    transform: 'translate(-50%, -50%)',
                    zIndex: 5,
                    cursor: 'pointer',
                  }}
                  onClick={() => onSelectCamera(n.camera_id)}
                  title={`NYC: ${n.camera_name}`}
                >
                  <div
                    style={{
                      width: 10,
                      height: 10,
                      borderRadius: '50%',
                      backgroundColor: '#00d4e0',
                      border: '1.5px solid rgba(255,255,255,0.5)',
                      boxShadow: '0 1px 3px rgba(0,0,0,0.4)',
                    }}
                  />
                </div>
              )
            })}

            {/* Legend */}
            <div
              style={{
                position: 'absolute',
                bottom: 12,
                left: 12,
                background: 'rgba(31,41,55,0.95)',
                borderRadius: 8,
                padding: '8px 12px',
                fontSize: 11,
                zIndex: 15,
              }}
            >
              {Object.entries(densityColors).map(([name, color]) => (
                <div key={name} style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 2 }}>
                  <span style={{ width: 10, height: 10, borderRadius: '50%', backgroundColor: color, display: 'inline-block' }} />
                  <span style={{ color: '#d1d5db', textTransform: 'capitalize' }}>{name}</span>
                </div>
              ))}
            </div>

            {/* NY State label */}
            <div
              style={{
                position: 'absolute',
                top: 12,
                right: 12,
                color: '#6b7280',
                fontSize: 11,
                display: 'flex',
                alignItems: 'center',
                gap: 4,
              }}
            >
              <MapPin style={{ width: 12, height: 12 }} />
              New York State
            </div>
          </>
        )}

        {/* Detail Panel */}
        {selectedAnalysis && (
          <div
            style={{
              position: 'absolute',
              top: 0,
              right: 0,
              bottom: 0,
              width: 280,
              background: 'rgba(31,41,55,0.97)',
              borderLeft: '1px solid #374151',
              padding: 16,
              overflowY: 'auto',
              zIndex: 30,
            }}
            className="animate-slide-in"
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
              <div style={{ flex: 1, minWidth: 0 }}>
                <h4 style={{ color: 'white', fontSize: 14, fontWeight: 600, margin: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {selectedAnalysis.camera_name || selectedAnalysis.camera_id}
                </h4>
                <p style={{ color: '#9ca3af', fontSize: 11, margin: '4px 0 0 0', display: 'flex', alignItems: 'center', gap: 4 }}>
                  <MapPin style={{ width: 12, height: 12 }} />
                  {selectedAnalysis.roadway} {selectedAnalysis.direction}
                </p>
              </div>
              <button
                onClick={() => onSelectCamera(null)}
                style={{ background: 'none', border: 'none', color: '#9ca3af', cursor: 'pointer', padding: 4 }}
              >
                <X style={{ width: 16, height: 16 }} />
              </button>
            </div>

            {/* Density badge */}
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 16 }}>
              <span style={{ width: 12, height: 12, borderRadius: '50%', backgroundColor: densityColors[selectedAnalysis.traffic_density] || '#6b7280', display: 'inline-block' }} />
              <span style={{ color: 'white', fontSize: 13, fontWeight: 500 }}>
                {densityLabels[selectedAnalysis.traffic_density] || selectedAnalysis.traffic_density} Traffic
              </span>
              {selectedAnalysis.incidents_detected && (
                <span style={{ marginLeft: 'auto', color: '#f87171', fontSize: 11, display: 'flex', alignItems: 'center', gap: 3 }}>
                  <AlertTriangle style={{ width: 12, height: 12 }} /> Incident
                </span>
              )}
            </div>

            {/* Details */}
            <div style={{ fontSize: 12, color: '#e5e7eb', lineHeight: 1.8 }}>
              <p><span style={{ color: '#9ca3af' }}>Vehicles:</span> {selectedAnalysis.vehicle_count} ({selectedAnalysis.vehicle_types_text || 'various'})</p>
              <p><span style={{ color: '#9ca3af' }}>Congestion:</span> {selectedAnalysis.congestion_level?.replace('_', ' ')}</p>
              {selectedAnalysis.speed_estimate && <p><span style={{ color: '#9ca3af' }}>Speed:</span> {selectedAnalysis.speed_estimate}</p>}
              <p><span style={{ color: '#9ca3af' }}>Road:</span> {selectedAnalysis.road_conditions || 'unknown'}</p>
              <p><span style={{ color: '#9ca3af' }}>Weather:</span> {selectedAnalysis.weather_visibility || 'unknown'}</p>
              <p><span style={{ color: '#9ca3af' }}>Captured:</span> {new Date(selectedAnalysis.capture_timestamp).toLocaleString()}</p>
            </div>

            {/* AI Summary */}
            <div style={{ marginTop: 12, paddingTop: 12, borderTop: '1px solid #374151' }}>
              <p style={{ color: '#9ca3af', fontSize: 11, fontWeight: 600, marginBottom: 4 }}>AI Analysis</p>
              <p style={{ color: '#d1d5db', fontSize: 12, lineHeight: 1.5 }}>{selectedAnalysis.ai_summary}</p>
            </div>

            {/* Incident */}
            {selectedAnalysis.incidents_detected && (
              <div style={{ marginTop: 10, padding: 8, background: 'rgba(127,29,29,0.3)', border: '1px solid rgba(185,28,28,0.4)', borderRadius: 6 }}>
                <p style={{ color: '#f87171', fontSize: 11, fontWeight: 600 }}>Incident: {selectedAnalysis.incident_types_text}</p>
                <p style={{ color: '#fca5a5', fontSize: 11 }}>Severity: {selectedAnalysis.incident_severity}</p>
              </div>
            )}

            {/* Observations */}
            {selectedAnalysis.notable_observations_text && (
              <div style={{ marginTop: 10, paddingTop: 10, borderTop: '1px solid #374151' }}>
                <p style={{ color: '#9ca3af', fontSize: 11, fontWeight: 600, marginBottom: 4 }}>Observations</p>
                <p style={{ color: '#d1d5db', fontSize: 12, lineHeight: 1.5 }}>{selectedAnalysis.notable_observations_text}</p>
              </div>
            )}

            {/* Coords */}
            <div style={{ marginTop: 10, paddingTop: 10, borderTop: '1px solid #374151', color: '#6b7280', fontSize: 11 }}>
              <p>{selectedAnalysis.latitude.toFixed(4)}, {selectedAnalysis.longitude.toFixed(4)}</p>
              <p>Model: {selectedAnalysis.ai_model_used || 'gemini-3.1-pro'}</p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
