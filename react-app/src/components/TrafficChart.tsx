import { VideoAnalysis } from '../types'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts'

interface TrafficChartProps {
  analyses: VideoAnalysis[]
}

const DENSITY_COLORS: Record<string, string> = {
  empty: '#6b7280',
  light: '#22c55e',
  moderate: '#eab308',
  heavy: '#f97316',
  gridlock: '#ef4444',
}

export default function TrafficChart({ analyses }: TrafficChartProps) {
  // Vehicle count by camera
  const barData = analyses.map(a => ({
    name: a.camera_name.length > 20 ? a.camera_name.slice(0, 20) + '...' : a.camera_name,
    vehicles: a.vehicle_count,
    pedestrians: a.pedestrian_count,
  }))

  // Traffic density distribution
  const densityCounts = analyses.reduce<Record<string, number>>((acc, a) => {
    acc[a.traffic_density] = (acc[a.traffic_density] || 0) + 1
    return acc
  }, {})

  const pieData = Object.entries(densityCounts).map(([name, value]) => ({
    name,
    value,
    color: DENSITY_COLORS[name] || '#6b7280',
  }))

  return (
    <div className="bg-gray-800 rounded-xl p-6 card-glow space-y-6">
      <div>
        <h3 className="text-sm font-medium text-gray-400 mb-3">Vehicle Count by Camera</h3>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={barData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
            <XAxis dataKey="name" tick={{ fill: '#9ca3af', fontSize: 10 }} />
            <YAxis tick={{ fill: '#9ca3af', fontSize: 11 }} />
            <Tooltip
              contentStyle={{ backgroundColor: '#1f2937', border: '1px solid #374151', borderRadius: '8px' }}
              labelStyle={{ color: '#fff' }}
            />
            <Bar dataKey="vehicles" fill="#29B5E8" radius={[4, 4, 0, 0]} />
            <Bar dataKey="pedestrians" fill="#a855f7" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div>
        <h3 className="text-sm font-medium text-gray-400 mb-3">Traffic Density Distribution</h3>
        <div className="flex items-center gap-4">
          <ResponsiveContainer width="50%" height={150}>
            <PieChart>
              <Pie data={pieData} cx="50%" cy="50%" outerRadius={60} dataKey="value" label={false}>
                {pieData.map((entry, index) => (
                  <Cell key={`cell-${index}`} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{ backgroundColor: '#1f2937', border: '1px solid #374151', borderRadius: '8px' }}
              />
            </PieChart>
          </ResponsiveContainer>
          <div className="space-y-1">
            {pieData.map(d => (
              <div key={d.name} className="flex items-center gap-2 text-xs">
                <span className="w-3 h-3 rounded-full" style={{ backgroundColor: d.color }} />
                <span className="text-gray-300 capitalize">{d.name}</span>
                <span className="text-gray-500">({d.value})</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
