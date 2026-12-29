"""Structured Pydantic models for Voinalyzer acoustic reports and target profiles."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class TargetProfile(str, Enum):
    MTF = "mtf"
    FTM = "ftm"
    ANDROGYNOUS = "androgynous"
    CUSTOM = "custom"


class TargetRanges(BaseModel):
    """Reference acoustic ranges for a given training target."""

    profile: TargetProfile
    label_zh: str
    f0_min_hz: float
    f0_max_hz: float
    vtl_min_cm: float
    vtl_max_cm: float
    size_score_min: float
    size_score_max: float
    weight_score_min: float
    weight_score_max: float
    fricative_cog_min_hz: float
    fricative_cog_max_hz: float
    reference_source: Optional[str] = None


DEFAULT_TARGET_RANGES: Dict[TargetProfile, TargetRanges] = {
    TargetProfile.MTF: TargetRanges(
        profile=TargetProfile.MTF,
        label_zh="女性化目标区 (MTF)",
        f0_min_hz=175.0,
        f0_max_hz=245.0,
        vtl_min_cm=13.5,
        vtl_max_cm=15.3,
        size_score_min=62.0,
        size_score_max=92.0,
        weight_score_min=18.0,
        weight_score_max=48.0,
        fricative_cog_min_hz=5800.0,
        fricative_cog_max_hz=9000.0,
    ),
    TargetProfile.FTM: TargetRanges(
        profile=TargetProfile.FTM,
        label_zh="男性化目标区 (FTM)",
        f0_min_hz=90.0,
        f0_max_hz=145.0,
        vtl_min_cm=16.2,
        vtl_max_cm=18.5,
        size_score_min=10.0,
        size_score_max=42.0,
        weight_score_min=55.0,
        weight_score_max=85.0,
        fricative_cog_min_hz=3500.0,
        fricative_cog_max_hz=5800.0,
    ),
    TargetProfile.ANDROGYNOUS: TargetRanges(
        profile=TargetProfile.ANDROGYNOUS,
        label_zh="中性化目标区 (Androgynous)",
        f0_min_hz=145.0,
        f0_max_hz=185.0,
        vtl_min_cm=15.0,
        vtl_max_cm=16.5,
        size_score_min=42.0,
        size_score_max=65.0,
        weight_score_min=38.0,
        weight_score_max=62.0,
        fricative_cog_min_hz=4800.0,
        fricative_cog_max_hz=6800.0,
    ),
}


class AudioQualityReport(BaseModel):
    original_sample_rate_hz: int
    analysis_sample_rate_hz: int
    duration_sec: float
    speech_duration_sec: float
    speech_ratio: float
    effective_bandwidth_hz: float
    snr_db: float
    clipping_ratio: float
    proximity_low_boost_db: float
    status: Literal["good", "warn", "poor"]
    warnings: List[str] = Field(default_factory=list)
    low_confidence_metrics: List[str] = Field(default_factory=list)


class PitchMetrics(BaseModel):
    f0_median_hz: Optional[float] = None
    f0_mean_hz: Optional[float] = None
    f0_p10_hz: Optional[float] = None
    f0_p90_hz: Optional[float] = None
    f0_min_hz: Optional[float] = None
    f0_max_hz: Optional[float] = None
    f0_iqr_semitones: Optional[float] = None
    f0_range_semitones: Optional[float] = None
    voiced_ratio: float = 0.0
    target_zone_ratio: Optional[float] = None


class ResonanceMetrics(BaseModel):
    f1_median_hz: Optional[float] = None
    f2_median_hz: Optional[float] = None
    f3_median_hz: Optional[float] = None
    f4_median_hz: Optional[float] = None
    formant_dispersion_hz: Optional[float] = None
    apparent_vtl_cm: Optional[float] = None
    max_formant_ceiling_hz: float = 5500.0
    size_index_0_100: Optional[float] = Field(
        default=None, description="0=极宽大暗沉声道, 100=极小巧明亮声道"
    )


class WeightMetrics(BaseModel):
    ltas_alpha_ratio_db: Optional[float] = Field(
        default=None, description="能量比: E(1-5kHz) - E(50Hz-1kHz), 越大越偏亮/硬，越小越偏柔/轻"
    )
    spectral_tilt_db_per_oct: Optional[float] = None
    h1_h2_db: Optional[float] = Field(
        default=None, description="第一与第二谐波幅度差 (越高越偏轻/气声，越低越偏重/紧闭合)"
    )
    cpps_db: Optional[float] = Field(
        default=None, description="平滑倒谱峰突出度 (越高声音越清晰周期性越强)"
    )
    hnr_db: Optional[float] = Field(
        default=None, description="谐噪比 (越高越清澈，过低表示气声漏气或粗糙噪声多)"
    )
    weight_index_0_100: Optional[float] = Field(
        default=None, description="0=极轻薄声带质量, 100=极厚重声带质量"
    )
    breathiness_index_0_100: Optional[float] = Field(
        default=None, description="0=无明显气声, 100=强漏气感"
    )


class FullnessBalance(BaseModel):
    quadrant: Literal[
        "balanced_bright",
        "balanced_dark",
        "balanced_neutral",
        "overfull_buzzy",
        "underfull_hollow",
        "breathy_weak",
        "unknown",
    ]
    quadrant_label_zh: str
    size_score: Optional[float] = None
    weight_score: Optional[float] = None
    balance_gap: Optional[float] = Field(
        default=None, description="正值偏过满/重，负值偏空洞/轻，接近0为平衡"
    )
    explanation_zh: str


class StyleProsodyMetrics(BaseModel):
    fricative_cog_hz: Optional[float] = None
    fricative_frame_ratio: float = 0.0
    vsa_hz2: Optional[float] = Field(
        default=None, description="近似元音空间面积 (F1-F2 分布包络面积)"
    )
    onset_attack_ms: Optional[float] = Field(
        default=None, description="语段起音包络上升时间 (ms)，越短越偏硬起音"
    )
    hard_onset_ratio: Optional[float] = None
    macro_intonation_sd_st: Optional[float] = Field(
        default=None, description="剥离字调后的短语级宏观语调起伏 (半音 SD)"
    )
    final_pitch_slope_st_per_sec: Optional[float] = None
    pitch_intensity_corr: Optional[float] = None
    vocal_fry_ratio: Optional[float] = Field(
        default=None, description="低频不规则气泡音占比 (0-1)"
    )
    nasality_a1_p0_db: Optional[float] = Field(
        default=None, description="F1幅度与低频鼻音峰幅度差，越低表示鼻化越重"
    )
    vowel_duration_ratio_pct: Optional[float] = None
    rhythm_pvi: Optional[float] = None


class TimelinePoint(BaseModel):
    time_sec: float
    f0_hz: Optional[float] = None
    vtl_cm: Optional[float] = None
    weight_score: Optional[float] = None
    hnr_db: Optional[float] = None
    rms_db: Optional[float] = None


class StabilityHealthMetrics(BaseModel):
    f0_drift_st_per_min: Optional[float] = None
    vtl_drift_cm_per_min: Optional[float] = None
    weight_drift_per_min: Optional[float] = None
    pitch_break_count: int = 0
    jitter_local_pct: Optional[float] = None
    shimmer_local_pct: Optional[float] = None
    roughness_proxy_0_100: Optional[float] = None
    strain_risk_level: Literal["low", "moderate", "high"] = "low"
    breathiness_risk_level: Literal["low", "moderate", "high"] = "low"
    max_continuous_voiced_sec: float = 0.0
    health_notes: List[str] = Field(default_factory=list)
    timeline: List[TimelinePoint] = Field(default_factory=list)


class TrainingExercise(BaseModel):
    """Concrete, step-by-step voice training exercise tailored to measured metrics."""

    priority: Literal["安全热身", "P1 核心优先", "P2 关键巩固", "P3 细节雕琢"]
    title: str
    target_issue: str
    goal_zh: str
    steps: List[str] = Field(default_factory=list)
    self_check: str
    dosage: str


class AdvancedMetricDetail(BaseModel):
    """Structured clinical-grade multi-layer explanation for a Phase 3 advanced metric group."""

    key: str
    title: str
    measured_summary: str
    reference_scale: str
    principle_zh: str
    diagnosis_zh: str
    tuning_tip_zh: str


class DiagnosticFeedback(BaseModel):
    target_profile: TargetProfile
    target_label_zh: str
    pillar_scores: Dict[str, Optional[float]] = Field(default_factory=dict)
    metric_interpretations: Dict[str, str] = Field(
        default_factory=dict,
        description="按单项指标生成的动态中文人话解读（供 CLI、JSON 及前端共用）",
    )
    advanced_details: List[AdvancedMetricDetail] = Field(
        default_factory=list,
        description="Phase 3 高阶声学实验室的分层深度解析（原理 + 参考标尺 + 交叉诊断 + 微调建议）",
    )
    summary_zh: str
    strengths: List[str] = Field(default_factory=list)
    priorities: List[str] = Field(default_factory=list)
    actionable_tips: List[str] = Field(default_factory=list)
    training_plan: List[TrainingExercise] = Field(
        default_factory=list,
        description="按优先级排列的详细实操训练处方",
    )


class PassaggioEvent(BaseModel):
    time_sec: float
    from_hz: float
    to_hz: float
    jump_semitones: float


class AdvancedAcousticsMetrics(BaseModel):
    """Phase 3 research-grade vocal tract, glottal inverse filtering, psychoacoustic & breath metrics."""

    # Glottal source (IAIF inverse filtering)
    glottal_open_quotient: Optional[float] = Field(
        default=None, description="声门开商 OQ (0-1)，越高越偏柔和/薄闭合，越低越偏紧厚"
    )
    glottal_naq: Optional[float] = Field(
        default=None, description="归一化振幅商 NAQ (典型 0.06-0.22)，越大越轻柔，越小越挤压/厚重"
    )
    # Fine vocal tract geometry
    b1_median_hz: Optional[float] = None
    b2_median_hz: Optional[float] = None
    b3_median_hz: Optional[float] = None
    b4_median_hz: Optional[float] = None
    f2_f1_ratio: Optional[float] = None
    f3_f2_ratio: Optional[float] = None
    piriform_zero_hz: Optional[float] = Field(
        default=None, description="梨状窝反共振峰凹陷中心频率 (3.5-5.5 kHz)，反映喉部腔体大小"
    )
    # Psychoacoustics (Bark scale)
    sharpness_acum: Optional[float] = Field(
        default=None, description="心理声学感知尖锐度 (Zwicker Bark 模型, acum)"
    )
    fluctuation_strength_0_100: Optional[float] = Field(
        default=None, description="4 Hz 语流慢速包络波动强度 (0-100)"
    )
    # Articulation timing & breath acoustics
    vot_proxy_ms: Optional[float] = Field(
        default=None, description="清塞音爆破至声带起振时间代理 VOT (ms)"
    )
    inhalation_count: int = 0
    inhalation_centroid_hz: Optional[float] = Field(
        default=None, description="换气吸气湍流频谱重心 (Hz)，反映声带放松时的真实气道尺寸"
    )
    avg_breath_group_sec: Optional[float] = None
    # Phrase-level intonation details
    rising_final_ratio: Optional[float] = None
    phrase_declination_st: Optional[float] = None
    # Detailed passaggio pitch break timestamps
    passaggio_events: List[PassaggioEvent] = Field(default_factory=list)


class PerceptualSlice(BaseModel):
    start_sec: float
    end_sec: float
    feminine_tendency_0_100: float = Field(
        description="0=典型男声听觉区间, 50=中性区间, 100=典型女声听觉区间"
    )
    f0_hz: Optional[float] = None
    vtl_cm: Optional[float] = None
    weight_score: Optional[float] = None
    note_zh: Optional[str] = None


class PerceptualImpressionReport(BaseModel):
    backend: str = "acoustic_perceptual_model"
    overall_feminine_tendency_0_100: Optional[float] = None
    consistency_sd: Optional[float] = None
    slices: List[PerceptualSlice] = Field(default_factory=list)
    outlier_moments: List[PerceptualSlice] = Field(
        default_factory=list,
        description="与用户当前目标偏离最明显的 1-3 个时间片段（方便点击跳转精听）",
    )


class AnalysisReport(BaseModel):
    engine_version: str
    analyzed_at: datetime
    audio_path: str
    vad_backend: str
    target_ranges: TargetRanges
    quality: AudioQualityReport
    pitch: PitchMetrics
    resonance: ResonanceMetrics
    weight: WeightMetrics
    fullness: FullnessBalance
    style_prosody: StyleProsodyMetrics
    stability_health: StabilityHealthMetrics
    advanced: AdvancedAcousticsMetrics = Field(default_factory=AdvancedAcousticsMetrics)
    perceptual: PerceptualImpressionReport = Field(default_factory=PerceptualImpressionReport)
    diagnostics: DiagnosticFeedback
