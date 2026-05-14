export interface CameraData {
  camera_id: string;
  camera_name: string;
  latitude: number;
  longitude: number;
  video_url: string;
  roadway: string;
  direction: string;
  is_active: boolean;
}

export interface VideoAnalysis {
  video_id: string;
  camera_id: string;
  camera_name: string;
  latitude: number;
  longitude: number;
  roadway: string;
  direction: string;
  video_filename: string;
  video_size_bytes: number;
  video_duration_seconds: number;
  capture_timestamp: string;
  ai_model_used: string;
  traffic_density: 'empty' | 'light' | 'moderate' | 'heavy' | 'gridlock';
  vehicle_count: number;
  vehicle_types_text: string;
  pedestrian_count: number;
  congestion_level: string;
  speed_estimate: string;
  road_conditions: string;
  weather_visibility: string;
  weather_conditions: string;
  time_of_day_detected: string;
  lighting_conditions: string;
  incidents_detected: boolean;
  incident_types_text: string;
  incident_severity: string;
  lane_count: number;
  lane_usage: string;
  notable_observations_text: string;
  ai_summary: string;
  processing_status: string;
  processed_at: string;
}

export interface DashboardMetrics {
  total_videos: number;
  total_vehicles: number;
  incident_count: number;
  cameras_active: number;
  avg_congestion: string;
}

export interface NycImage {
  camera_id: string;
  camera_name: string;
  latitude: number;
  longitude: number;
  roadway: string;
  direction: string;
  filename: string;
  url: string;
  location: string;
  traffic_conditions: string;
  road_features: string;
  image_text: string;
  capture_timestamp: string;
}
