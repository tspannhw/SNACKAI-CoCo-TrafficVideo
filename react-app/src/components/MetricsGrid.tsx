import { DashboardMetrics } from '../types'
import { Video, Car, AlertTriangle, Camera } from 'lucide-react'

interface MetricsGridProps {
  metrics: DashboardMetrics
}

export default function MetricsGrid({ metrics }: MetricsGridProps) {
  const cards = [
    {
      label: 'Videos Analyzed',
      value: metrics.total_videos.toLocaleString(),
      icon: Video,
      color: 'text-snowflake-400',
      bgColor: 'bg-snowflake-900/30',
    },
    {
      label: 'Vehicles Detected',
      value: metrics.total_vehicles.toLocaleString(),
      icon: Car,
      color: 'text-green-400',
      bgColor: 'bg-green-900/30',
    },
    {
      label: 'Incidents Today',
      value: metrics.incident_count.toString(),
      icon: AlertTriangle,
      color: metrics.incident_count > 0 ? 'text-red-400' : 'text-gray-400',
      bgColor: metrics.incident_count > 0 ? 'bg-red-900/30' : 'bg-gray-800/30',
    },
    {
      label: 'Active Cameras',
      value: metrics.cameras_active.toString(),
      icon: Camera,
      color: 'text-purple-400',
      bgColor: 'bg-purple-900/30',
    },
  ]

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {cards.map(card => (
        <div
          key={card.label}
          className="bg-gray-800 rounded-xl p-5 card-glow flex items-center gap-4"
        >
          <div className={`p-3 rounded-lg ${card.bgColor}`}>
            <card.icon className={`w-6 h-6 ${card.color}`} />
          </div>
          <div>
            <p className="text-2xl font-bold text-white">{card.value}</p>
            <p className="text-sm text-gray-400">{card.label}</p>
          </div>
        </div>
      ))}
    </div>
  )
}
