export type TargetProfile = "mtf" | "ftm" | "androgynous" | "custom";

export interface TargetRanges {
  profile: TargetProfile;
  label_zh: string;
  f0_min_hz: number;
  f0_max_hz: number;
  vtl_min_cm: number;
  vtl_max_cm: number;
  size_score_min: number;
  size_score_max: number;
  weight_score_min: number;
  weight_score_max: number;
  fricative_cog_min_hz: number;
  fricative_cog_max_hz: number;
  reference_source?: string | null;
}

export interface AudioQualityReport {
  original_sample_rate_hz: number;
  analysis_sample_rate_hz: number;
  duration_sec: number;
  speech_duration_sec: number;
  speech_ratio: number;
  effective_bandwidth_hz: number;
  snr_db: number;
  clipping_ratio: number;
  proximity_low_boost_db: number;
  status: "good" | "warn" | "poor";
  warnings: string[];
  low_confidence_metrics: string[];
}

export interface PitchMetrics {
  f0_median_hz: number | null;
  f0_mean_hz: number | null;
  f0_p10_hz: number | null;
  f0_p90_hz: number | null;
  f0_min_hz: number | null;
  f0_max_hz: number | null;
  f0_iqr_semitones: number | null;
  f0_range_semitones: number | null;
  voiced_ratio: number;
  target_zone_ratio: number | null;
}

export interface ResonanceMetrics {
  f1_median_hz: number | null;
  f2_median_hz: number | null;
  f3_median_hz: number | null;
  f4_median_hz: number | null;
  formant_dispersion_hz: number | null;
  apparent_vtl_cm: number | null;
  max_formant_ceiling_hz: number;
  size_index_0_100: number | null;
}

export interface WeightMetrics {
  ltas_alpha_ratio_db: number | null;
  spectral_tilt_db_per_oct: number | null;
  h1_h2_db: number | null;
  cpps_db: number | null;
  hnr_db: number | null;
  weight_index_0_100: number | null;
  breathiness_index_0_100: number | null;
}

export interface FullnessBalance {
  quadrant:
    | "balanced_bright"
    | "balanced_dark"
    | "balanced_neutral"
    | "overfull_buzzy"
    | "underfull_hollow"
    | "breathy_weak"
    | "unknown";
  quadrant_label_zh: string;
  size_score: number | null;
  weight_score: number | null;
  balance_gap: number | null;
  explanation_zh: string;
}

export interface StyleProsodyMetrics {
  fricative_cog_hz: number | null;
  fricative_frame_ratio: number;
  vsa_hz2: number | null;
  onset_attack_ms: number | null;
  hard_onset_ratio: number | null;
  macro_intonation_sd_st: number | null;
  final_pitch_slope_st_per_sec: number | null;
  pitch_intensity_corr: number | null;
  vocal_fry_ratio: number | null;
  nasality_a1_p0_db: number | null;
  vowel_duration_ratio_pct: number | null;
  rhythm_pvi: number | null;
}

export interface TimelinePoint {
  time_sec: number;
  f0_hz: number | null;
  vtl_cm: number | null;
  weight_score: number | null;
  hnr_db: number | null;
  rms_db: number | null;
}

export interface StabilityHealthMetrics {
  f0_drift_st_per_min: number | null;
  vtl_drift_cm_per_min: number | null;
  weight_drift_per_min: number | null;
  pitch_break_count: number;
  jitter_local_pct: number | null;
  shimmer_local_pct: number | null;
  roughness_proxy_0_100: number | null;
  strain_risk_level: "low" | "moderate" | "high";
  breathiness_risk_level: "low" | "moderate" | "high";
  max_continuous_voiced_sec: number;
  health_notes: string[];
  timeline: TimelinePoint[];
}

export interface TrainingExercise {
  priority: "安全热身" | "P1 核心优先" | "P2 关键巩固" | "P3 细节雕琢";
  title: string;
  target_issue: string;
  goal_zh: string;
  steps: string[];
  self_check: string;
  dosage: string;
}

export interface AdvancedMetricDetail {
  key: string;
  title: string;
  measured_summary: string;
  reference_scale: string;
  principle_zh: string;
  diagnosis_zh: string;
  tuning_tip_zh: string;
}

export interface DiagnosticFeedback {
  target_profile: TargetProfile;
  target_label_zh: string;
  pillar_scores: Record<string, number | null>;
  metric_interpretations: Record<string, string>;
  advanced_details?: AdvancedMetricDetail[];
  summary_zh: string;
  strengths: string[];
  priorities: string[];
  actionable_tips: string[];
  training_plan: TrainingExercise[];
}

export interface PassaggioEvent {
  time_sec: number;
  from_hz: number;
  to_hz: number;
  jump_semitones: number;
}

export interface AdvancedAcousticsMetrics {
  glottal_open_quotient: number | null;
  glottal_naq: number | null;
  b1_median_hz: number | null;
  b2_median_hz: number | null;
  b3_median_hz: number | null;
  b4_median_hz: number | null;
  f2_f1_ratio: number | null;
  f3_f2_ratio: number | null;
  piriform_zero_hz: number | null;
  sharpness_acum: number | null;
  fluctuation_strength_0_100: number | null;
  vot_proxy_ms: number | null;
  inhalation_count: number;
  inhalation_centroid_hz: number | null;
  avg_breath_group_sec: number | null;
  rising_final_ratio: number | null;
  phrase_declination_st: number | null;
  passaggio_events: PassaggioEvent[];
}

export interface PerceptualSlice {
  start_sec: number;
  end_sec: number;
  feminine_tendency_0_100: number;
  f0_hz: number | null;
  vtl_cm: number | null;
  weight_score: number | null;
  note_zh?: string | null;
}

export interface PerceptualImpressionReport {
  backend: string;
  overall_feminine_tendency_0_100: number | null;
  consistency_sd: number | null;
  slices: PerceptualSlice[];
  outlier_moments: PerceptualSlice[];
}

export interface LocalModelInfo {
  id: string;
  tier: string;
  role_zh: string;
  params: string;
  size_mb: number;
  engine_ready: boolean;
  installed: boolean;
  installed_size_mb: number;
  can_auto_download: boolean;
  can_manual_import: boolean;
  format_hint_zh?: string;
  path: string;
  repo_hint: string;
}

export interface AnalysisReport {
  engine_version: string;
  analyzed_at: string;
  audio_path: string;
  vad_backend: string;
  target_ranges: TargetRanges;
  quality: AudioQualityReport;
  pitch: PitchMetrics;
  resonance: ResonanceMetrics;
  weight: WeightMetrics;
  fullness: FullnessBalance;
  style_prosody: StyleProsodyMetrics;
  stability_health: StabilityHealthMetrics;
  advanced?: AdvancedAcousticsMetrics;
  perceptual?: PerceptualImpressionReport;
  diagnostics: DiagnosticFeedback;
}

export interface SessionDetail {
  id: string;
  created_at: string;
  label: string;
  original_filename: string;
  audio_url: string;
  report: AnalysisReport;
}

export interface SessionSummary {
  id: string;
  created_at: string;
  label: string;
  target_profile: string;
  target_label_zh: string;
  original_filename: string;
  duration_sec: number | null;
  f0_median_hz: number | null;
  vtl_cm: number | null;
  size_score: number | null;
  weight_score: number | null;
  fullness_quadrant: string | null;
  fullness_label_zh: string | null;
  strain_risk: string | null;
  quality_status: string | null;
}

export interface ProtocolStep {
  id: string;
  order: number;
  title: string;
  duration_sec: number;
  instruction: string;
  prompts: string[];
  primary_metrics: string[];
  phonetic_coverage_notes?: string;
}

export interface ProtocolSpec {
  protocol_id: string;
  title: string;
  version: string;
  recommended_setup: {
    sample_rate_hz: number;
    channels: number;
    mic_distance_cm: string;
    environment: string;
  };
  steps: ProtocolStep[];
}

export interface LiveFrame {
  voiced: boolean;
  rms_db: number;
  clipping: boolean;
  f0_hz: number | null;
  in_pitch_target?: boolean;
  f1_hz?: number | null;
  f2_hz?: number | null;
  vtl_cm: number | null;
  size_score: number | null;
  weight_score: number | null;
  quadrant: string | null;
}

export interface CompareResponse {
  before: SessionDetail;
  after: SessionDetail;
  diff: {
    target_label_zh: string;
    metrics: Array<{
      name: string;
      before: number | null;
      after: number | null;
      delta: number | null;
    }>;
    fullness_before: string;
    fullness_after: string;
    strain_before: string;
    strain_after: string;
  };
}
