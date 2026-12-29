"""Non-dysphoria-inducing, actionable Chinese diagnostic rule engine and custom target builder."""

from __future__ import annotations

from typing import Dict, List, Optional

from .models import (
    AdvancedAcousticsMetrics,
    AdvancedMetricDetail,
    AnalysisReport,
    AudioQualityReport,
    DiagnosticFeedback,
    FullnessBalance,
    PitchMetrics,
    ResonanceMetrics,
    StabilityHealthMetrics,
    StyleProsodyMetrics,
    TargetProfile,
    TargetRanges,
    TrainingExercise,
    WeightMetrics,
)


def _range_score(val: Optional[float], lo: float, hi: float, falloff: float) -> Optional[float]:
    if val is None:
        return None
    if lo <= val <= hi:
        return 100.0
    dist = (lo - val) if val < lo else (val - hi)
    return round(max(0.0, 100.0 - (dist / max(falloff, 1e-6)) * 100.0), 1)


def build_custom_target_from_report(ref: AnalysisReport) -> TargetRanges:
    """Create a personalized TargetRanges centered around a user-supplied reference recording."""
    f0 = ref.pitch.f0_median_hz or 175.0
    vtl = ref.resonance.apparent_vtl_cm or 15.2
    size = ref.resonance.size_index_0_100 if ref.resonance.size_index_0_100 is not None else 55.0
    weight = ref.weight.weight_index_0_100 if ref.weight.weight_index_0_100 is not None else 45.0
    cog = ref.style_prosody.fricative_cog_hz or 6000.0

    return TargetRanges(
        profile=TargetProfile.CUSTOM,
        label_zh=f"自定义参考音色 ({ref.audio_path.split('\\')[-1].split('/')[-1]})",
        f0_min_hz=round(max(65.0, f0 * 0.88), 1),
        f0_max_hz=round(min(380.0, f0 * 1.12), 1),
        vtl_min_cm=round(max(12.5, vtl - 0.65), 2),
        vtl_max_cm=round(min(19.5, vtl + 0.65), 2),
        size_score_min=round(max(0.0, size - 12.0), 1),
        size_score_max=round(min(100.0, size + 12.0), 1),
        weight_score_min=round(max(0.0, weight - 14.0), 1),
        weight_score_max=round(min(100.0, weight + 14.0), 1),
        fricative_cog_min_hz=round(max(2800.0, cog - 900.0), 1),
        fricative_cog_max_hz=round(min(11000.0, cog + 900.0), 1),
        reference_source=ref.audio_path,
    )


def _build_metric_interpretations(
    target: TargetRanges,
    quality: AudioQualityReport,
    pitch: PitchMetrics,
    resonance: ResonanceMetrics,
    weight: WeightMetrics,
    fullness: FullnessBalance,
    style: StyleProsodyMetrics,
    health: StabilityHealthMetrics,
    advanced: Optional[AdvancedAcousticsMetrics] = None,
) -> Dict[str, str]:
    """Generate rich, dynamic Chinese interpretations for every displayed metric row."""
    low_conf = set(quality.low_confidence_metrics)
    interps: Dict[str, str] = {}

    # --- 1. Pitch ---
    if pitch.f0_median_hz is not None:
        f0 = pitch.f0_median_hz
        if f0 < 145.0:
            zone = "典型男声低音区"
        elif f0 < 165.0:
            zone = "中性偏低区"
        elif f0 <= 185.0:
            zone = "男女重叠中性区"
        elif f0 <= 255.0:
            zone = "典型女声常态区"
        else:
            zone = "偏高音区"

        if target.f0_min_hz <= f0 <= target.f0_max_hz:
            fit = f"已落入目标区间 ({target.f0_min_hz:.0f}–{target.f0_max_hz:.0f} Hz)"
        elif f0 < target.f0_min_hz:
            gap_hz = target.f0_min_hz - f0
            fit = f"距目标下限还差约 {gap_hz:.0f} Hz"
        else:
            gap_hz = f0 - target.f0_max_hz
            fit = f"高于目标上限约 {gap_hz:.0f} Hz"

        parts = [f"【{zone}】中位数 {fit}"]
        if pitch.target_zone_ratio is not None:
            parts.append(f"落入目标区占比 {pitch.target_zone_ratio * 100:.1f}%")
        if pitch.f0_p10_hz is not None and pitch.f0_p90_hz is not None:
            if pitch.f0_p10_hz < 135.0 and target.profile == TargetProfile.MTF:
                parts.append(f"下限 P10 掉至 {pitch.f0_p10_hz:.0f} Hz（句尾或低音易滑回男声区）")
            elif pitch.f0_p90_hz > 180.0 and target.profile == TargetProfile.FTM:
                parts.append(f"上限 P90 偏高至 {pitch.f0_p90_hz:.0f} Hz（激动/高字调时容易偏亮）")
            if pitch.f0_range_semitones is not None and pitch.f0_range_semitones > 10.0:
                parts.append(f"跨度 {pitch.f0_range_semitones:.1f} 半音偏大（若为滑音属正常，若为日常说话说明音高控制不够稳）")
        interps["pitch"] = "；".join(parts) + "。"
    else:
        interps["pitch"] = "有效浊音不足，无法稳定估算习惯音高。"

    # --- 2. Resonance / Size ---
    if resonance.apparent_vtl_cm is not None and resonance.size_index_0_100 is not None:
        vtl = resonance.apparent_vtl_cm
        sz = resonance.size_index_0_100
        if vtl <= 15.0:
            size_tag = "小巧明亮（女声共鸣带）"
        elif vtl <= 15.6:
            size_tag = "偏亮临界区（接近女声下沿）"
        elif vtl <= 16.4:
            size_tag = "中性共鸣区"
        else:
            size_tag = "宽大浑厚（男声共鸣带）"

        if target.vtl_min_cm <= vtl <= target.vtl_max_cm:
            vtl_fit = f"已进入目标参考带 ({target.vtl_min_cm}–{target.vtl_max_cm} cm)"
        elif vtl > target.vtl_max_cm:
            vtl_fit = f"声道偏长约 {vtl - target.vtl_max_cm:.2f} cm（共鸣仍偏大/偏暗，需进一步收敛咽口腔空间）"
        else:
            vtl_fit = f"声道偏短约 {target.vtl_min_cm - vtl:.2f} cm（共鸣偏小/偏亮）"

        detail = f"【{size_tag}】{vtl_fit}"
        if resonance.f3_median_hz is not None and resonance.f4_median_hz is not None:
            detail += f"；F3/F4 居中在 {resonance.f3_median_hz:.0f}/{resonance.f4_median_hz:.0f} Hz（直接反映喉位与声道总长）"
        interps["resonance"] = detail + "。"
    else:
        interps["resonance"] = "未能提取足够稳态元音共振峰，建议增加持续元音或清晰朗读。"

    # --- 3. Weight ---
    if weight.weight_index_0_100 is not None:
        w = weight.weight_index_0_100
        if w < 30.0:
            w_tag = "极轻薄"
        elif w < 48.0:
            w_tag = "轻盈柔和"
        elif w <= 62.0:
            w_tag = "中等扎实"
        else:
            w_tag = "偏厚重/强闭合"

        if target.weight_score_min <= w <= target.weight_score_max:
            w_fit = f"落在目标重量区间 ({target.weight_score_min:.0f}–{target.weight_score_max:.0f})"
        elif w > target.weight_score_max:
            w_fit = f"超出目标上限约 {w - target.weight_score_max:.0f} 分（声带振动偏厚/发力偏重，听感偏硬或偏男）"
        else:
            w_fit = f"低于目标下限约 {target.weight_score_min - w:.0f} 分（声音偏薄/偏轻）"

        w_parts = [f"【{w_tag}】{w_fit}"]
        if weight.h1_h2_db is not None:
            if weight.h1_h2_db < 1.0:
                w_parts.append(f"H1-H2={weight.h1_h2_db:.1f} dB 偏低（声门闭合很紧）")
            elif weight.h1_h2_db <= 4.5:
                w_parts.append(f"H1-H2={weight.h1_h2_db:.1f} dB 适中偏实")
            else:
                w_parts.append(f"H1-H2={weight.h1_h2_db:.1f} dB 偏高（声带较薄或略带气声）")
        if weight.hnr_db is not None:
            if weight.hnr_db >= 14.0:
                w_parts.append(f"HNR={weight.hnr_db:.1f} dB 清澈度良好（无明显漏气）")
            elif weight.hnr_db >= 10.5:
                w_parts.append(f"HNR={weight.hnr_db:.1f} dB 略带气声或轻微沙哑")
            else:
                w_parts.append(f"HNR={weight.hnr_db:.1f} dB 偏低（气声漏气或噪声成分偏多）")
        if weight.cpps_db is not None:
            if weight.cpps_db < 9.0:
                w_parts.append(f"CPPS={weight.cpps_db:.1f} dB 偏低（周期性略弱，常见于语流变化大、轻微沙哑或气声）")
            else:
                w_parts.append(f"CPPS={weight.cpps_db:.1f} dB 声音聚焦度良好")
        if "ltas_alpha_ratio_db" in low_conf:
            w_parts.append("（注：受带宽或近讲效应影响，高频重量参考置信度下降）")
        interps["weight"] = "；".join(w_parts) + "。"
    else:
        interps["weight"] = "数据不足，无法评估声带重量。"

    # --- 4. Fullness ---
    interps["fullness"] = fullness.explanation_zh

    # --- 5. Fricative COG ---
    if style.fricative_cog_hz is not None:
        cog = style.fricative_cog_hz
        if cog >= 6000.0:
            c_tag = "清脆靠前（偏女声齿音带 6–9 kHz）"
        elif cog >= 4800.0:
            c_tag = "中性齿音带（4.8–6 kHz）"
        else:
            c_tag = "厚实靠后（偏男声齿音带 <4.8 kHz）"
        fit = (
            "符合当前目标"
            if target.fricative_cog_min_hz <= cog <= target.fricative_cog_max_hz
            else f"目标参考为 {target.fricative_cog_min_hz:.0f}–{target.fricative_cog_max_hz:.0f} Hz"
        )
        warn_s = "（注：录音有效带宽偏窄，此项偏低可能是设备截断）" if "fricative_cog_hz" in low_conf else ""
        interps["fricative_cog"] = f"【{c_tag}】{fit}，反映发 s/sh/x 时口腔前部空间与舌尖靠前程度。{warn_s}"
    else:
        interps["fricative_cog"] = "未检测到足够清晰的清擦音（s/sh/x）片段，建议朗读标准短文获取该指标。"

    # --- 6. VSA ---
    if style.vsa_hz2 is not None:
        vsa = style.vsa_hz2
        if vsa >= 350000:
            v_tag = "元音开合饱满清晰"
            v_desc = "F1–F2 覆盖面积大，咬字区分度充足、口型打开充分（若为单一持续元音则不适用此项）。"
        elif vsa >= 150000:
            v_tag = "咬字清晰度中等"
            v_desc = "日常口语常见范围，吐字自然。"
        else:
            v_tag = "元音空间偏窄"
            v_desc = "可能是仅发了单一元音，或说话时口型偏小/略显含糊。"
        interps["vsa"] = f"【{v_tag}】{v_desc}"
    else:
        interps["vsa"] = "浊音点过少，无法构建 F1–F2 元音分布包络。"

    # --- 7. Onset Attack ---
    if style.onset_attack_ms is not None and style.hard_onset_ratio is not None:
        atk = style.onset_attack_ms
        hr = style.hard_onset_ratio * 100.0
        if hr >= 40.0 or atk < 28.0:
            o_tag = "偏硬起音（喉塞爆破偏多）"
            o_desc = "起音瞬间能量冲得较快，听感干脆偏硬；女性化训练可尝试词首轻放气流、柔化进入。"
        elif hr >= 20.0:
            o_tag = "均衡起音"
            o_desc = "软硬起音比例自然，既有清晰度又不显生硬。"
        else:
            o_tag = "柔和软起音为主"
            o_desc = "语段起音平缓顺滑，听感亲和柔和（男性化若觉得偏软可适当增强起音果断感）。"
        interps["onset"] = f"【{o_tag}】中位上升 {atk:.1f} ms，硬起音占 {hr:.1f}%；{o_desc}"
    else:
        interps["onset"] = "语段数量过少，暂无法统计起音习惯。"

    # --- 8. Macro Intonation ---
    if style.macro_intonation_sd_st is not None:
        sd = style.macro_intonation_sd_st
        if sd >= 2.5:
            m_tag = "语调起伏丰富灵动"
            m_desc = "剥离中文四声后短语级音高动态仍很大，富有表现力，偏向女性化/活泼口语风格。"
        elif sd >= 1.3:
            m_tag = "语调起伏适中自然"
            m_desc = "日常对话舒适区间，抑扬顿挫自然不呆板。"
        else:
            m_tag = "语调偏平缓沉稳"
            m_desc = "短语级音高线条较平直，偏向沉稳/男性化叙事风格（女性化可适当放宽句中重点词音高起伏）。"
        interps["macro_intonation"] = f"【{m_tag}】{m_desc}"
    else:
        interps["macro_intonation"] = "连续语句偏短，暂无法剥离字调计算短语级语调起伏。"

    # --- 9. Final Pitch Slope & Pitch-Intensity Corr ---
    f_parts: List[str] = []
    if style.final_pitch_slope_st_per_sec is not None:
        sl = style.final_pitch_slope_st_per_sec
        if sl < -2.5:
            f_parts.append("句尾下沉较明显（果断收尾，注意是否连带掉音高/掉喉位）")
        elif sl <= 0.8:
            f_parts.append("句尾平缓微落（自然陈述语气）")
        else:
            f_parts.append("句尾略带轻扬（柔和/疑问倾向）")
    if style.pitch_intensity_corr is not None:
        c = style.pitch_intensity_corr
        if c >= 0.55:
            f_parts.append(f"音高-音量强相关 ({c:.2f})：强调重音时倾向靠加大音量拉高音，注意避免大声时喉部发紧")
        elif c >= 0.20:
            f_parts.append(f"音高-音量轻度相关 ({c:.2f})：音高与音量独立控制较好")
        else:
            f_parts.append(f"音高-音量高度解耦 ({c:.2f})：能独立控制音高而不依赖喊大声")
    interps["final_slope_corr"] = ("；".join(f_parts) + "。") if f_parts else "语句段过短，暂无法分析句尾趋势与重音策略。"

    # --- 10. Vocal Fry & Nasality ---
    fn_parts: List[str] = []
    if style.vocal_fry_ratio is not None:
        fr = style.vocal_fry_ratio * 100.0
        if fr < 5.0:
            fn_parts.append(f"几乎无气泡音 ({fr:.1f}%)，声带振动规律")
        elif fr < 15.0:
            fn_parts.append(f"轻度气泡音 ({fr:.1f}%)，常见于句尾放松收音")
        else:
            fn_parts.append(f"气泡音偏多 ({fr:.1f}%)，可能拉低整体听感或反映句尾气力不足")
    if style.nasality_a1_p0_db is not None:
        ap = style.nasality_a1_p0_db
        if ap < -2.0:
            fn_parts.append(f"鼻化倾向偏明显 (A1-P0={ap:.1f} dB)，注意排查是否把高鼻音当成口腔高共鸣")
        elif ap < 2.0:
            fn_parts.append(f"鼻化度低至正常 (A1-P0={ap:.1f} dB)，共鸣主要集中在口腔而非鼻腔")
        else:
            fn_parts.append(f"口音纯净无明显鼻音 (A1-P0={ap:.1f} dB)")
    interps["fry_nasality"] = ("；".join(fn_parts) + "。") if fn_parts else "开元音样本不足，暂无法评估鼻化度。"

    # --- 11. Rhythm ---
    if style.vowel_duration_ratio_pct is not None and style.rhythm_pvi is not None:
        vp = style.vowel_duration_ratio_pct
        pvi = style.rhythm_pvi
        v_str = "浊音/元音占比充沛（语流连贯圆润）" if vp >= 58.0 else "清辅音/停顿占比偏高（语流偏干脆利落）"
        p_str = "音节长短弹性丰富（偏自然口语）" if pvi >= 55.0 else "音节时长较均匀（偏朗读/匀速节奏）"
        interps["rhythm"] = f"{v_str}；{p_str}。"
    else:
        interps["rhythm"] = "有效语流偏短，暂无法计算节奏指数。"

    # --- 12. Timeline Drift ---
    drift_parts: List[str] = []
    if health.f0_drift_st_per_min is not None:
        fd = health.f0_drift_st_per_min
        if abs(fd) < 1.5:
            drift_parts.append("音高全程稳定")
        elif fd <= -1.5:
            drift_parts.append(f"音高随时间明显下滑 ({fd:+.1f} 半音/分，后半段易松懈回落)")
        else:
            drift_parts.append(f"音高随时间上飘 ({fd:+.1f} 半音/分，可能存在越说越紧张/越提越高的倾向)")
    if health.vtl_drift_cm_per_min is not None:
        vd = health.vtl_drift_cm_per_min
        if abs(vd) < 0.35:
            drift_parts.append("喉位/声道长度稳定")
        elif vd >= 0.35:
            drift_parts.append(f"声道逐渐拉长 ({vd:+.2f} cm/分，说明后半段喉位在缓慢下沉)")
        else:
            drift_parts.append(f"声道逐渐收紧 ({vd:+.2f} cm/分，后半段共鸣越收越紧)")
    if health.weight_drift_per_min is not None:
        wd = health.weight_drift_per_min
        if abs(wd) < 8.0:
            drift_parts.append("声带重量稳定")
        elif wd >= 8.0:
            drift_parts.append(f"声带重量逐渐加重 ({wd:+.1f}/分，后半段发声变厚/疲劳代偿)")
        else:
            drift_parts.append(f"声带重量逐渐变轻 ({wd:+.1f}/分，后半段气力渐弱)")
    if drift_parts:
        interps["drift"] = "；".join(drift_parts) + "。（注：若音频包含滑音或音量阶梯测试，漂移值仅作参考）"
    else:
        interps["drift"] = "有效录音时长不足 8 秒，暂不计算时间轴耐久漂移（建议 15 秒以上连续口语评估耐力）。"

    # --- 13. Perturbation, Roughness & Pitch Breaks ---
    p_parts: List[str] = []
    if health.jitter_local_pct is not None:
        j = health.jitter_local_pct
        if j <= 1.04:
            p_parts.append(f"Jitter={j:.2f}% 正常平稳（临床稳态参考 ≤1.04%）")
        elif j <= 1.8:
            p_parts.append(f"Jitter={j:.2f}% 轻度偏高（连续说话或轻度声带微颤常见）")
        else:
            p_parts.append(f"Jitter={j:.2f}% 明显偏高（声带振动不稳或存在紧绷/疲劳）")
    if health.shimmer_local_pct is not None:
        sh = health.shimmer_local_pct
        if sh <= 3.81:
            p_parts.append(f"Shimmer={sh:.2f}% 振幅稳定（临床稳态参考 ≤3.81%）")
        elif sh <= 6.5:
            p_parts.append(f"Shimmer={sh:.2f}% 轻度偏高（连续口语重音起伏下常见）")
        else:
            p_parts.append(f"Shimmer={sh:.2f}% 偏高（音量/声门闭合波动较大，或有轻微发声疲劳）")
    if health.roughness_proxy_0_100 is not None:
        rg = health.roughness_proxy_0_100
        if rg < 40.0:
            p_parts.append(f"粗糙度 {rg:.0f}/100 顺滑细腻")
        elif rg < 60.0:
            p_parts.append(f"粗糙度 {rg:.0f}/100 中等（带有少量颗粒感或轻微发力感）")
        else:
            p_parts.append(f"粗糙度 {rg:.0f}/100 偏高（颗粒感/挤压感较强）")
    if health.pitch_break_count > 0:
        p_parts.append(
            f"检测到 {health.pitch_break_count} 次 >5 半音断层（若非刻意跳音/快读四声，说明换声点衔接还不够顺滑）"
        )
    else:
        p_parts.append("无音高断层，过渡顺滑")
    interps["perturbation_roughness"] = "；".join(p_parts) + "。"

    # --- 14. Risk & MPT ---
    mpt = health.max_continuous_voiced_sec
    mpt_note = (
        f"最长连续浊音 {mpt:.1f}s（气息支撑良好）"
        if mpt >= 8.0
        else (f"最长连续浊音 {mpt:.1f}s（属正常对话语段长度）" if mpt >= 2.0 else f"最长连续浊音 {mpt:.1f}s 偏短")
    )
    interps["risk_mpt"] = (
        f"挤压风险 {health.strain_risk_level.upper()} / 漏气风险 {health.breathiness_risk_level.upper()}；{mpt_note}。"
    )

    # --- 15. Phase 3 Advanced Acoustics Interpretations ---
    if advanced is not None:
        # IAIF Glottal Source
        gl_parts: List[str] = []
        if advanced.glottal_naq is not None:
            naq = advanced.glottal_naq
            if naq < 0.09:
                gl_parts.append(f"NAQ={naq:.3f} 偏低（声门闭合偏硬/偏厚重，挤压感较强）")
            elif naq <= 0.16:
                gl_parts.append(f"NAQ={naq:.3f} 处于正常平衡区间（发声模式自然省力）")
            else:
                gl_parts.append(f"NAQ={naq:.3f} 偏高（声门偏柔和轻薄，接近轻声或微气声模式）")
        if advanced.glottal_open_quotient is not None:
            oq = advanced.glottal_open_quotient
            gl_parts.append(
                f"开商 OQ={oq:.2f}（{'声带张开占比高，发声较轻柔' if oq >= 0.55 else '闭合相充分，声音偏扎实'}）"
            )
        interps["iaif_glottal"] = (
            ("；".join(gl_parts) + "。") if gl_parts else "稳态浊音不足，未能完成声门逆滤波波形还原。"
        )

        # Vocal Tract Geometry (Bandwidths & Piriform Fossa)
        vt_parts: List[str] = []
        if advanced.b1_median_hz is not None and advanced.b2_median_hz is not None:
            vt_parts.append(
                f"带宽 B1={advanced.b1_median_hz:.0f} / B2={advanced.b2_median_hz:.0f} Hz（{'共振峰偏宽柔和' if advanced.b1_median_hz >= 110 else '共振峰峰形较锐利'}）"
            )
        if advanced.f2_f1_ratio is not None and advanced.f3_f2_ratio is not None:
            vt_parts.append(f"非均匀比例 F2/F1={advanced.f2_f1_ratio:.2f}, F3/F2={advanced.f3_f2_ratio:.2f}")
        if advanced.piriform_zero_hz is not None:
            pz = advanced.piriform_zero_hz
            vt_parts.append(
                f"梨状窝反共振峰凹陷位于 {pz:.0f} Hz（{'偏高频，喉部腔体偏紧凑' if pz >= 4500 else '偏中低频，喉部腔体偏宽大'}）"
            )
        interps["tract_geometry"] = ("；".join(vt_parts) + "。") if vt_parts else "暂未提取完整精细声道几何参数。"

        # Psychoacoustics
        psy_parts: List[str] = []
        if advanced.sharpness_acum is not None:
            sh = advanced.sharpness_acum
            psy_parts.append(
                f"感知尖锐度 {sh:.2f} acum（{'听感明亮偏尖锐' if sh >= 1.8 else ('听感清亮均衡' if sh >= 1.25 else '听感温暖偏暗厚')}）"
            )
        if advanced.fluctuation_strength_0_100 is not None:
            psy_parts.append(f"语流 4Hz 波动强度 {advanced.fluctuation_strength_0_100:.0f}/100（反映音节起伏鲜明度）")
        interps["psychoacoustics"] = ("；".join(psy_parts) + "。") if psy_parts else "语段偏短，暂未计算心理声学指标。"

        # Breath & VOT
        bv_parts: List[str] = []
        if advanced.vot_proxy_ms is not None:
            bv_parts.append(
                f"塞音起振 VOT 约 {advanced.vot_proxy_ms:.0f} ms（{'送气偏长偏轻柔' if advanced.vot_proxy_ms >= 55 else '起振干脆利落'}）"
            )
        if advanced.avg_breath_group_sec is not None:
            bv_parts.append(f"平均呼吸群 {advanced.avg_breath_group_sec:.1f}s")
        if advanced.inhalation_count > 0:
            inh_str = (
                f"（吸气频谱重心 {advanced.inhalation_centroid_hz:.0f} Hz，反映声带放松时的气道本底）"
                if advanced.inhalation_centroid_hz is not None
                else ""
            )
            bv_parts.append(f"捕捉到 {advanced.inhalation_count} 次换气吸气声{inh_str}")
        else:
            bv_parts.append("未检测到明显换气吸气声")
        interps["breath_vot"] = "；".join(bv_parts) + "。"

        # Phrase Intonation Details
        pi_parts: List[str] = []
        if advanced.rising_final_ratio is not None:
            pi_parts.append(f"句尾轻扬占比 {advanced.rising_final_ratio * 100:.0f}%")
        if advanced.phrase_declination_st is not None:
            pi_parts.append(
                f"句首→句尾音高自然落差 {advanced.phrase_declination_st:+.1f} 半音（{'句尾下沉较明显' if advanced.phrase_declination_st < -2.0 else '句尾托持较好'}）"
            )
        interps["phrase_intonation"] = (
            ("；".join(pi_parts) + "。") if pi_parts else "有效完整分句少于 1 句，暂未统计分句落差。"
        )

    return interps


def _build_advanced_details(
    target: TargetRanges,
    pitch: PitchMetrics,
    resonance: ResonanceMetrics,
    weight: WeightMetrics,
    fullness: FullnessBalance,
    advanced: Optional[AdvancedAcousticsMetrics],
) -> List[AdvancedMetricDetail]:
    """Generate deep, multi-layer clinical explanations for Phase 3 Advanced Acoustics."""
    if advanced is None:
        return []

    details: List[AdvancedMetricDetail] = []

    # 1. IAIF Glottal Source (OQ & NAQ cross-interpreted with Weight / HNR)
    oq = advanced.glottal_open_quotient
    naq = advanced.glottal_naq
    oq_str = f"{oq:.3f}" if oq is not None else "N/A"
    naq_str = f"{naq:.3f}" if naq is not None else "N/A"
    if oq is not None or naq is not None:
        if oq is not None and naq is not None:
            if oq < 0.50 and naq >= 0.17:
                gl_diag = (
                    f"出现一组非常典型的组合信号：开商 OQ={oq:.2f}（声带在每个振动周期内闭合占比约 {(1 - oq) * 100:.0f}%，闭合时间充分、几乎不漏气），"
                    f"但归一化振幅商 NAQ={naq:.3f} 偏高（说明声门闭合刹那并不是粗暴猛撞，而是偏圆润柔和的减速闭合）。"
                    f"这代表你目前的发声比较安全、没有恶性硬挤声带，但因为闭合时长依然偏长（OQ 偏低），听感上声音重量（{weight.weight_index_0_100 if weight.weight_index_0_100 is not None else '—'}/100）仍显偏厚实。"
                )
            elif oq < 0.50 and naq < 0.10:
                gl_diag = (
                    f"开商 OQ={oq:.2f} 偏低且 NAQ={naq:.3f} 偏低：声带不仅闭合时间长，而且闭合瞬间的撞击加速度很快（典型厚重/紧压发声态）。"
                    "这种模式高频泛音极其强劲，男性化训练可带来饱满穿透力，但在女性化训练中容易显得偏硬或造成喉部疲劳。"
                )
            elif oq >= 0.55 and naq >= 0.16:
                gl_diag = (
                    f"开商 OQ={oq:.2f} 偏高且 NAQ={naq:.3f} 偏高：声带张开相占比大、闭合轻柔缓和，属于典型的轻薄/柔和发声态。"
                    + (
                        f"结合 HNR={weight.hnr_db:.1f} dB 来看，当前声音依然保持清晰，属于效率不错的轻重量状态。"
                        if (weight.hnr_db is not None and weight.hnr_db >= 12.5)
                        else "需结合 HNR 留意气声是否过多，避免滑向纯漏气。"
                    )
                )
            else:
                gl_diag = (
                    f"开商 OQ={oq:.2f}（张开相占比 {oq * 100:.0f}%）与 NAQ={naq:.3f} 处于自然平衡带，声带接触柔和且无明显猛烈撞击或过度松弛。"
                )
        else:
            gl_diag = f"提取到部分声门逆滤波参数（OQ={oq_str}，NAQ={naq_str}），建议用 3–5 秒稳态单元音“啊/衣”获得最高精度。"

        if target.profile == TargetProfile.MTF and (oq is not None and oq < 0.52):
            gl_tip = "想进一步减轻声带厚度，核心是把 OQ 从当前的偏紧闭合温和推向 0.55–0.65：保持现在柔和不猛撞的闭合习惯，同时减小胸声推力与声带接触面积（练极轻哼鸣 → 轻薄元音）。"
        elif target.profile == TargetProfile.FTM and (oq is not None and oq > 0.56):
            gl_tip = "男性化训练可适度增加声带闭合相占比（向 OQ 0.40–0.50 靠拢），通过胸腔共鸣哼鸣让发声更扎实，避免 NAQ 过高显得发虚。"
        else:
            gl_tip = "当前声门动力学表现健康平稳，继续维持省力、不挤压的发声模式即可。"
    else:
        gl_diag = "稳态浊音段不足，未能通过 IAIF 逆滤波稳定分离出声门气流波形。"
        gl_tip = "建议录制 3–5 秒平稳持续的“啊（a）”元音进行精准声门波评估。"

    details.append(
        AdvancedMetricDetail(
            key="iaif_glottal",
            title="声门逆滤波波形 (IAIF Glottal Source)",
            measured_summary=f"开商 OQ = {oq_str} ｜ 归一化振幅商 NAQ = {naq_str}",
            reference_scale="开商 OQ：男声/厚重参考 0.38–0.50，女声/轻薄参考 0.55–0.72 ｜ NAQ：挤压 <0.09，平衡 0.10–0.16，柔和/轻声 >0.17",
            principle_zh="通过逆滤波数学剥离口腔与咽腔的共鸣滤镜，直接观察声带本身每毫秒张开、闭合的气流脉冲形态。OQ 看“闭了多久”，NAQ 看“闭合瞬间有多硬还是多柔和”。",
            diagnosis_zh=gl_diag,
            tuning_tip_zh=gl_tip,
        )
    )

    # 2. Fine Vocal Tract Geometry (Bandwidths B1-B4, F2/F1, F3/F2, Piriform Fossa Zero)
    b_vals = [advanced.b1_median_hz, advanced.b2_median_hz, advanced.b3_median_hz, advanced.b4_median_hz]
    b_str = " / ".join(f"B{i+1}={v:.0f}" if v is not None else f"B{i+1}=N/A" for i, v in enumerate(b_vals))
    r21_str = f"{advanced.f2_f1_ratio:.2f}" if advanced.f2_f1_ratio is not None else "N/A"
    r32_str = f"{advanced.f3_f2_ratio:.2f}" if advanced.f3_f2_ratio is not None else "N/A"
    pz = advanced.piriform_zero_hz
    pz_str = f"{pz:.0f} Hz" if pz is not None else "未检出明显深凹陷"

    vt_sentences: List[str] = []
    if advanced.b1_median_hz is not None and advanced.b2_median_hz is not None:
        if advanced.b1_median_hz >= 105.0 or advanced.b2_median_hz >= 220.0:
            vt_sentences.append(
                f"共振峰带宽 B1={advanced.b1_median_hz:.0f} Hz、B2={advanced.b2_median_hz:.0f} Hz 相对较宽，说明声道壁阻尼与声门耦合偏柔和，音色峰形圆润不刺耳（这是较贴近女声柔和质感的特征）。"
            )
        else:
            vt_sentences.append(
                f"共振峰带宽 B1={advanced.b1_median_hz:.0f} Hz、B2={advanced.b2_median_hz:.0f} Hz 较窄且峰形尖锐，说明声道共振聚焦度高、低中频能量集中（偏扎实/浑厚听感）。"
            )
    if advanced.f2_f1_ratio is not None and advanced.f3_f2_ratio is not None:
        r21 = advanced.f2_f1_ratio
        r32 = advanced.f3_f2_ratio
        front_note = (
            "舌位偏靠前、口腔前部空间收敛明显（清亮感强）"
            if r21 >= 3.0
            else ("口腔前后开合比例均衡" if r21 >= 2.2 else "口腔开口偏大或舌位偏靠后（音色偏厚重）")
        )
        vt_sentences.append(
            f"非均匀共振峰比 F2/F1={r21:.2f}、F3/F2={r32:.2f}：{front_note}；因为成年男性咽腔相对口腔更长，这两个比值能辅助剥离“光靠拉扯嘴角”和“真正调整咽腔空间”的区别。"
        )
    if pz is not None:
        if pz >= 4550.0:
            vt_sentences.append(
                f"在 {pz:.0f} Hz 处检测到梨状窝反共振峰凹陷（位于高频区），反映喉部下端梨状窝腔体较紧凑、喉位整体偏上，对女性化共鸣是积极的解剖声学信号。"
            )
        elif pz >= 4000.0:
            vt_sentences.append(
                f"梨状窝反共振峰凹陷位于 {pz:.0f} Hz（中高频中性带），说明喉部腔体尺寸处于中间位置。"
            )
        else:
            vt_sentences.append(
                f"梨状窝反共振峰凹陷偏低（{pz:.0f} Hz），反映下咽/梨状窝腔体较宽大，带有典型的低沉浑厚喉部空间特征。"
            )
    else:
        vt_sentences.append("3.4–5.6 kHz 频段内未检出深度 >1.5 dB 的孤立梨状窝凹陷，可能受录音语料或高频带宽影响。")

    vtl_prefix = (
        f"当前估算总声道 VTL={resonance.apparent_vtl_cm:.2f} cm，结合上述精细结构："
        if resonance.apparent_vtl_cm is not None
        else "结合声道精细结构："
    )
    vt_tip = (
        f"{vtl_prefix}继续保持自然靠前的口腔共鸣，无需刻意僵硬咧嘴，重点放在咽腔轻柔收拢与声带减重配合。"
        if target.profile == TargetProfile.MTF
        else (
            "男性化训练想增加浑厚度，可适当放松前舌靠前张力（降低 F2/F1），微开咽腔让梨状窝与后腔空间更宽阔。"
            if target.profile == TargetProfile.FTM
            else "精细声道比例处于均衡可控区间，可按个人偏好微调口腔明暗度。"
        )
    )

    details.append(
        AdvancedMetricDetail(
            key="tract_geometry",
            title="精细声道几何（带宽 B1–B4 · 非均匀比例 · 梨状窝零点）",
            measured_summary=f"{b_str} Hz ｜ F2/F1={r21_str} · F3/F2={r32_str} ｜ 梨状窝零点={pz_str}",
            reference_scale="带宽 B1：尖锐 <95 Hz，柔和 >110 Hz ｜ 梨状窝反共振峰：男声参考 ~3.6–4.3 kHz，女声参考 ~4.5–5.3 kHz",
            principle_zh="男女声道不是简单等比例缩放——男性咽腔拉长远多于口腔。带宽反映共鸣峰是“尖锐浑厚”还是“宽平柔和”；梨状窝零点是喉部两侧小囊腔吸收特定高频形成的天然“频谱指纹”。",
            diagnosis_zh="".join(vt_sentences) if vt_sentences else "有效元音帧偏少，暂无法完整还原精细声道几何。",
            tuning_tip_zh=vt_tip,
        )
    )

    # 3. Psychoacoustics (Zwicker Bark Sharpness & 4Hz Fluctuation Strength)
    sh = advanced.sharpness_acum
    fl = advanced.fluctuation_strength_0_100
    sh_str = f"{sh:.2f} acum" if sh is not None else "N/A"
    fl_str = f"{fl:.1f}/100" if fl is not None else "N/A"
    psy_sentences: List[str] = []
    if sh is not None:
        if sh >= 1.95:
            psy_sentences.append(
                f"感知尖锐度 {sh:.2f} acum 偏高，人耳会觉得高频能量非常突出，若同时声音重量偏重（当前 {fullness.quadrant_label_zh}），容易显得偏尖、偏硬或有“刺耳/金属感”。"
            )
        elif sh >= 1.45:
            psy_sentences.append(
                f"感知尖锐度 {sh:.2f} acum 处于清亮区（{('贴近明亮上沿' if sh >= 1.75 else '清亮舒适带')}），人耳主观听感偏清脆明亮、具备良好女声高频存在感。"
            )
        elif sh >= 1.15:
            psy_sentences.append(
                f"感知尖锐度 {sh:.2f} acum 处于温和中性带，听感圆润自然、不刺耳也不发闷。"
            )
        else:
            psy_sentences.append(
                f"感知尖锐度 {sh:.2f} acum 偏低，中低频听感占主导，主观感受偏向温暖、低沉或偏暗。"
            )
    if fl is not None:
        if fl >= 55.0:
            psy_sentences.append(
                f"4 Hz 语流波动强度 {fl:.0f}/100 较鲜明：说明音节之间的重轻对比与语流节奏律动感强，听起来生动、不死板（一般清晰口语在 45–75 之间）。"
            )
        elif fl >= 35.0:
            psy_sentences.append(
                f"4 Hz 语流波动强度 {fl:.0f}/100 适中平稳，说话节奏匀称自然。"
            )
        else:
            psy_sentences.append(
                f"4 Hz 语流波动强度 {fl:.0f}/100 偏平，语流包络起伏较少，听感偏匀速/平淡或略显含糊。"
            )

    if sh is not None and sh >= 1.75 and fullness.quadrant == "overfull_buzzy":
        psy_tip = "你的高频感知尖锐度已很足（1.75+ acum），此刻不要再刻意往尖了挤！只需减轻声带重量，听感立刻会从“尖硬/过满”转变为“清亮柔美”。"
    elif sh is not None and sh < 1.35 and target.profile == TargetProfile.MTF:
        psy_tip = "感知尖锐度偏暗，可通过提升口腔前部共鸣和清擦音靠前度，让声音高频更清透明亮。"
    elif sh is not None and sh > 1.55 and target.profile == TargetProfile.FTM:
        psy_tip = "感知尖锐度偏亮，放松嘴角拉宽与高频用力，可让听感更沉稳温和。"
    else:
        psy_tip = "心理声学质感与音节律动表现协调，继续保持自然口语状态即可。"

    details.append(
        AdvancedMetricDetail(
            key="psychoacoustics",
            title="心理声学感知模型 (Zwicker Bark 24 临界频带)",
            measured_summary=f"感知尖锐度 = {sh_str} ｜ 4 Hz 语流波动强度 = {fl_str}",
            reference_scale="尖锐度 Sharpness：温暖低沉 1.00–1.30 acum，均衡清亮 1.35–1.85 acum，偏尖刺 >1.95 acum ｜ 语流波动：平淡 <35，鲜明生动 45–75",
            principle_zh="人耳对频率和响度的感知是非线性的（按 24 个 Bark 临界频带加权）。Sharpness 量化人耳直觉里的“清脆/明亮 vs 闷厚”；4 Hz 波动强度对应人类每秒 3–5 个音节的自然语流律动感。",
            diagnosis_zh="".join(psy_sentences) if psy_sentences else "有效语段过短，未能稳定计算心理声学指标。",
            tuning_tip_zh=psy_tip,
        )
    )

    # 4. Breath, Inhalation Acoustics & VOT
    vot = advanced.vot_proxy_ms
    bg = advanced.avg_breath_group_sec
    inh_cnt = advanced.inhalation_count
    inh_cog = advanced.inhalation_centroid_hz
    vot_str = f"{vot:.1f} ms" if vot is not None else "N/A"
    bg_str = f"{bg:.2f} s" if bg is not None else "N/A"
    inh_str = f"{inh_cnt} 次" + (f" (重心 {inh_cog:.0f} Hz)" if inh_cog is not None else "")

    bv_sentences: List[str] = []
    if vot is not None:
        if vot >= 60.0:
            bv_sentences.append(
                f"清塞音起振时间代理 VOT={vot:.0f} ms 偏长且柔和，说明发 p/t/k 等送气塞音时气流释放舒展、不猛冲（语音学统计显示女声送气 VOT 通常比男声长约 10–20 ms，听感偏轻柔）。"
            )
        elif vot >= 35.0:
            bv_sentences.append(
                f"VOT={vot:.0f} ms 处于中文标准中性范围，塞音爆破清晰自然。"
            )
        else:
            bv_sentences.append(
                f"VOT={vot:.0f} ms 偏短，辅音到元音切换干脆有力、爆破感较强（偏利落/男性化构音习惯）。"
            )
    if bg is not None:
        if bg >= 4.2:
            bv_sentences.append(
                f"平均呼吸群长达 {bg:.2f} 秒：单口气说得比较长，虽然说明肺活量与气息支撑充足，但在训练期一口气撑太长往往容易在句尾缺气并连带掉音高/掉喉位。"
            )
        elif bg >= 2.0:
            bv_sentences.append(
                f"平均呼吸群 {bg:.2f} 秒处于理想自然对话长度（2.0–4.2s），既有连贯性又方便及时换气锚定发声状态。"
            )
        else:
            bv_sentences.append(
                f"平均呼吸群仅 {bg:.2f} 秒偏短，提示停顿较频繁或漏气导致单口气撑不久。"
            )
    if inh_cnt > 0:
        cog_note = (
            f"，吸气湍流重心约 {inh_cog:.0f} Hz（{'偏高频，放松态气道偏紧凑' if inh_cog >= 2400 else '偏中低频，放松态气道偏宽阔'}）"
            if inh_cog is not None
            else ""
        )
        bv_sentences.append(f"在停顿间隙捕捉到 {inh_cnt} 次明显换气吸气声{cog_note}。")
    else:
        bv_sentences.append(
            "未检测到明显张口湍流吸气声（可能你习惯安静鼻吸气、麦克风降噪切掉了微弱呼吸，或录音段内换气很少——这是好现象，安静换气不易暴露本底气道音色）。"
        )

    bv_tip = (
        "若发现后半句容易掉音高或变沉，可以刻意把单次呼吸群控制在 2.5–3.5 秒左右，借自然逗号换气并轻轻重置轻重量与喉位；换气尽量保持安静轻柔。"
        if (bg is not None and bg >= 3.5)
        else "辅音送气与呼吸节奏控制良好，可在 30 秒以上即兴口语中继续保持自然换气。"
    )

    details.append(
        AdvancedMetricDetail(
            key="breath_vot",
            title="构音瞬态 (VOT) · 呼吸群耐力 · 换气吸气声",
            measured_summary=f"VOT 代理 = {vot_str} ｜ 平均呼吸群 = {bg_str} ｜ 换气吸气 = {inh_str}",
            reference_scale="中文送气 VOT：干脆短促 25–45 ms，柔和舒展 55–95 ms ｜ 舒适呼吸群：2.0–4.0 s（>4.2 s 易句尾力竭）",
            principle_zh="VOT 衡量发 p/t/k 爆破到声带起振的时间差；呼吸群长度反映单口气支撑时长；吸气瞬间声带完全放松，大声倒吸气极易暴露未修饰的气道频谱。",
            diagnosis_zh="".join(bv_sentences),
            tuning_tip_zh=bv_tip,
        )
    )

    # 5. Phrase-Level Intonation & Declination (cross-interpreted with Pitch P10)
    rr = advanced.rising_final_ratio
    decl = advanced.phrase_declination_st
    rr_str = f"{rr * 100:.0f}%" if rr is not None else "N/A"
    decl_str = f"{decl:+.2f} 半音" if decl is not None else "N/A"

    pi_sentences: List[str] = []
    if decl is not None:
        if decl <= -2.5:
            p10_hint = (
                f"（这直接解释了为什么你的音高下限 P10 会跌至 {pitch.f0_p10_hz:.0f} Hz）"
                if (pitch.f0_p10_hz is not None and pitch.f0_p10_hz < 145.0)
                else ""
            )
            pi_sentences.append(
                f"句首到句尾的自然音高落差高达 {decl:+.2f} 半音，属于较陡峭的句尾下沉{p10_hint}。虽然陈述句自然都会略微走低，但超过 2.5 半音的回落会让听众在每句话最后两个字听到明显的“掉回低音区”感。"
            )
        elif decl <= -0.8:
            pi_sentences.append(
                f"句首→句尾落差 {decl:+.2f} 半音处于非常自然的中文陈述句缓降范围（-0.8 到 -2.2 半音），句尾托持稳健而不僵硬。"
            )
        else:
            pi_sentences.append(
                f"句首→句尾几乎不下沉甚至微升（{decl:+.2f} 半音），整体语气偏轻快上扬或带较多疑问/亲和尾音。"
            )
    if rr is not None:
        if rr < 0.15:
            pi_sentences.append(
                f"句尾轻扬占比 {rr * 100:.0f}% 偏低，绝大多数分句都以下沉收尾（陈述感/果断感强）。"
            )
        elif rr <= 0.45:
            pi_sentences.append(
                f"句尾轻扬占比 {rr * 100:.0f}% 比例自然，陈述与轻扬停顿搭配富有对话感。"
            )
        else:
            pi_sentences.append(
                f"句尾轻扬占比 {rr * 100:.0f}% 偏高，频繁上挑在普通陈述句里容易显得像一直在提问或略显刻意。"
            )

    if decl is not None and decl <= -2.5 and target.profile == TargetProfile.MTF:
        pi_tip = "非常高价值的突破口：说话时在每句「最后 2 个字」稍微留住一点气息轻托住，把句首→句尾落差从 -3+ 半音收窄到 -1.5 半音以内，不用拔高整体音高就能大幅减少“句尾露馅”。"
    elif decl is not None and decl > -0.5 and target.profile == TargetProfile.FTM:
        pi_tip = "男性化陈述句可在句尾更干脆自然地下沉 1.5–2.5 半音，减少无意识句尾上扬。"
    else:
        pi_tip = "分句语调曲线与句尾收音处理自然，继续结合真实对话语境练习即可。"

    details.append(
        AdvancedMetricDetail(
            key="phrase_intonation",
            title="分句级语调曲线与自然落差 (Phrase Declination)",
            measured_summary=f"句尾轻扬占比 = {rr_str} ｜ 句首→句尾音高落差 = {decl_str}",
            reference_scale="自然陈述句落差：稳健托持 -0.8 至 -2.2 半音，句尾明显下砸 <-2.5 半音 ｜ 对话轻扬占比参考 15%–40%",
            principle_zh="剥离中文单字四声后，按整句的前 30% 与后 30% 对比计算宏观走势。很多训练者“开头很稳、句尾掉回原声”，核心病根往往藏在分句落差里。",
            diagnosis_zh="".join(pi_sentences) if pi_sentences else "有效完整分句少于 1 句，建议录制 15 秒以上多句朗读或口语以激活分句语调分析。",
            tuning_tip_zh=pi_tip,
        )
    )

    return details


def _build_training_plan(
    target: TargetRanges,
    quality: AudioQualityReport,
    pitch: PitchMetrics,
    resonance: ResonanceMetrics,
    weight: WeightMetrics,
    fullness: FullnessBalance,
    style: StyleProsodyMetrics,
    health: StabilityHealthMetrics,
) -> List[TrainingExercise]:
    """Generate a tailored, step-by-step vocal training prescription from measured metrics."""
    plan: List[TrainingExercise] = []
    low_conf = set(quality.low_confidence_metrics)

    # 0. Safety / SOVT warm-up (always included when strain/roughness/overfull/shimmer elevated)
    needs_sovt = (
        health.strain_risk_level != "low"
        or fullness.quadrant == "overfull_buzzy"
        or (health.roughness_proxy_0_100 is not None and health.roughness_proxy_0_100 >= 48.0)
        or (health.shimmer_local_pct is not None and health.shimmer_local_pct >= 6.5)
    )
    if needs_sovt:
        reason_bits = []
        if health.strain_risk_level != "low":
            reason_bits.append(f"喉部挤压风险 {health.strain_risk_level.upper()}")
        if fullness.quadrant == "overfull_buzzy":
            gap_txt = f" (+{fullness.balance_gap})" if fullness.balance_gap is not None else ""
            reason_bits.append(f"饱满度偏过满{gap_txt}")
        if health.roughness_proxy_0_100 is not None and health.roughness_proxy_0_100 >= 48.0:
            reason_bits.append(f"粗糙度 {health.roughness_proxy_0_100:.0f}/100")
        if health.shimmer_local_pct is not None and health.shimmer_local_pct >= 6.5:
            reason_bits.append(f"Shimmer {health.shimmer_local_pct:.2f}% 偏高")

        plan.append(
            TrainingExercise(
                priority="安全热身",
                title="SOVT 半闭声道放松热身（吸管发声 / 轻闭唇哼鸣）",
                target_issue="、".join(reason_bits) or "声带预热与喉部去紧绷",
                goal_zh="先用稳定背压卸掉假声带与颈前肌群的代偿紧绷，让声带进入省力、均匀的振动状态再开始音色训练。",
                steps=[
                    "准备一根普通细吸管（或轻轻抿嘴发“呜/m”哼鸣），深吸一口气，肩膀与下颌完全放松。",
                    "用你最舒适、不费力的音量通过吸管匀速吹气并轻声发“呜——”，持续 4–5 秒（若放进装少量水的杯子里，保持水面冒均匀细小气泡，不要剧烈翻滚）。",
                    "保持同样的轻松体感，在吸管里做小幅度上下滑音（类似轻柔叹气），重复 5 次。",
                    "拿开吸管，立刻用刚才残留的轻松气流轻声说出“嗯——你好”，体会喉咙不卡、不推的感觉。",
                ],
                self_check="正确体感：嘴唇/鼻梁微麻、喉咙几乎没感觉、声音干净不卡顿。避坑：若觉得脖子发紧、太阳穴憋胀，立刻把音量再降 30%。",
                dosage="每次正式练声前 2–3 分钟；练声中途喉咙发干/发紧时随时插入 1 分钟。",
            )
        )

    # 1. Vocal Weight Reduction (for MTF / Androgynous when Weight > target max or overfull)
    w_val = weight.weight_index_0_100
    if (
        w_val is not None
        and (w_val > target.weight_score_max + 2.0 or fullness.quadrant == "overfull_buzzy")
    ):
        plan.append(
            TrainingExercise(
                priority="P1 核心优先",
                title="声带减重训练：极轻音量梯度（区分“轻薄”与“漏气”）",
                target_issue=f"声音重量 {w_val:.1f}/100（目标 {target.weight_score_min:.0f}–{target.weight_score_max:.0f}），当前呈「{fullness.quadrant_label_zh}」",
                goal_zh="在保持声音清晰（不变成纯气声漏气）的前提下，减小声带接触厚度，消除“小空间配重声带”的嗡嗡/硬质感。",
                steps=[
                    "第一步（找最轻清晰点）：先用几乎只有自己能听见的极轻音量（约平时的 20%）发稳态“嗯（m）——”，找到声音刚好清晰成音、但没有明显“呼呼”漏气声的临界点。",
                    "第二步（哼鸣带元音）：保持这种极轻的声带接触，顺滑过渡到“m——衣——啊”，注意从 m 转到元音的瞬间「不要突然加胸腔推力」。",
                    "第三步（音量爬坡不增重）：将音量从 20% 缓慢提升到 50%–60%（日常室内聊天音量），同时用手轻贴锁骨下方——目标是不让胸口震动突然变强。",
                    "第四步（重/轻开关对比）：故意用“重声带”说一句“今天天气很好”，紧接着马上用“轻薄声带”再说一遍，交替 5 组，建立清晰的肌肉开关记忆。",
                ],
                self_check="自检标准：录音回放时听起来更柔和纤细，H1-H2 升高至约 4–8 dB，同时 HNR 仍保持在 12 dB 以上（说明没有靠大漏气糊弄）。",
                dosage="每天 2 组 × 4 分钟，优先练好此项，常能直接大幅提升整体自然度。",
            )
        )

    # 2. Vocal Weight Increase (for FTM when Weight < target min or underfull)
    elif (
        w_val is not None
        and target.profile == TargetProfile.FTM
        and (w_val < target.weight_score_min - 2.0 or fullness.quadrant == "underfull_hollow")
    ):
        plan.append(
            TrainingExercise(
                priority="P1 核心优先",
                title="温和增重与胸腔扎实度训练（避免空洞发虚）",
                target_issue=f"声音重量 {w_val:.1f}/100 偏轻（目标 {target.weight_score_min:.0f}–{target.weight_score_max:.0f}）",
                goal_zh="在保持大共鸣空间的同时增加声带闭合厚度与低频谐波能量，消除打哈欠式的“空洞感”。",
                steps=[
                    "手掌轻贴胸口正中，放松下巴，用舒适偏低音发闭口哼鸣“m——”，感受胸骨产生明显且平稳的震动。",
                    "保持胸口震动感，慢慢张开嘴发“m——哦（o）——啊（a）”，体会声音扎实落地而非飘在口腔上方。",
                    "用沉稳、略带果断感的语气朗读短句（如“没问题，明天上午我来安排”），重音靠稳健气息支撑，不靠压下巴硬挤。",
                ],
                self_check="正确体感：胸口共鸣饱满、声音不虚也不哑。避坑：切忌猛压喉结或憋气硬吼，若出现刺痛/粗糙感立刻停。",
                dosage="每天 2 组 × 3 分钟。",
            )
        )

    # 3. Breathiness / Closure efficiency fix
    if fullness.quadrant == "breathy_weak" or health.breathiness_risk_level != "low":
        plan.append(
            TrainingExercise(
                priority="P1 核心优先",
                title="轻触闭合效率训练（戒除无效漏气）",
                target_issue=(
                    f"气声指数 {weight.breathiness_index_0_100 if weight.breathiness_index_0_100 is not None else '偏高'}/100，"
                    f"HNR={weight.hnr_db if weight.hnr_db is not None else '偏低'} dB，存在发声漏气低效风险"
                ),
                goal_zh="让声带边缘实现省力的轻触闭合，把“虚弱漏气声”转化为“清澈轻薄声”，避免长说干哑。",
                steps=[
                    "先发带清晰鼻腔震动的“n——”（舌尖顶上齿龈），感受气流几乎不从嘴里漏出、声音集中而清晰。",
                    "由“n”平滑过渡到短元音：“n-衣、n-诶、n-啊”，每个音持续 2 秒，刻意留意元音开头不要散开变成“呼呼”的气流声。",
                    "把刚才的清晰感带入短句，同时做“最长舒适发声”测试：用轻薄但不漏气的声音平稳发“啊——”，逐步拉长到 10 秒以上且不费气。",
                ],
                self_check="自检标准：说话时胸口不累、嗓子不易干渴，回放录音中嘶嘶的气流底噪明显减少。",
                dosage="每天 2 组 × 3 分钟。",
            )
        )

    # 4. Resonance / Size Brightening (MTF / Androgynous when size below target)
    sz = resonance.size_index_0_100
    vtl = resonance.apparent_vtl_cm
    if sz is not None and vtl is not None:
        if sz < target.size_score_min - 2.0 or vtl > target.vtl_max_cm + 0.15:
            plan.append(
                TrainingExercise(
                    priority="P1 核心优先",
                    title="共鸣明亮度提升：气喘变调法 + 前元音共鸣链",
                    target_issue=f"估算声道 VTL {vtl:.2f} cm（目标 {target.vtl_min_cm}–{target.vtl_max_cm} cm），共鸣空间偏宽大/偏暗",
                    goal_zh="在不硬绷颈部的前提下缩小咽腔与口腔后部空间，把整体共振峰（F1–F4）自然上移。",
                    steps=[
                        "第一步（无声气喘找空间变化）：张嘴只哈气不发声，先模仿“大狗喘气”（气流声低沉空洞），再逐渐过渡到“小狗喘气”（气流声变尖细清亮），感受舌根微微前移、咽腔自然变小。",
                        "第二步（锁住小空间发元音）：保持“小狗喘气”末端的清爽空间，轻轻带入声音发“h-衣（i）”，注意不要一发声喉咙又塌回大空间。",
                        "第三步（前元音共鸣迁移）：连续缓慢滑音“衣（i）→ 诶（e）→ 啊（a）”，尽量把“衣”那种靠前、清亮的感觉保留在“啊”里面，不让“啊”掉到喉咙深处。",
                        "第四步（高频词句迁移）：用这个明亮空间轻声读中文词组：“清晨细雨 / 青石板路 / 轻轻听听”，再过渡到包含开口音的句子。",
                    ],
                    self_check="自检标准：只调“明暗（空间大小）”而不必把音高飙太高，录音中 VTL 向 14.0–15.0 cm 靠拢。避坑：手指轻摸喉结上方下颌底，若硬如石头说明舌根代偿发力，需立刻放松。",
                    dosage="每天 2–3 组 × 3 分钟，每次练完喝水休息。",
                )
            )
        elif target.profile == TargetProfile.FTM and (
            sz > target.size_score_max + 2.0 or vtl < target.vtl_min_cm - 0.15
        ):
            plan.append(
                TrainingExercise(
                    priority="P1 核心优先",
                    title="共鸣浑厚度扩展：微哈欠开咽腔 + 后元音共鸣链",
                    target_issue=f"估算声道 VTL {vtl:.2f} cm（目标 {target.vtl_min_cm}–{target.vtl_max_cm} cm），共鸣仍偏亮/偏小",
                    goal_zh="通过放松式微开咽腔增大声道容积，让共振峰自然下沉、音色更浑厚沉稳。",
                    steps=[
                        "做一个刚要打哈欠的吸气动作（只开 30%，不要夸张撑大），体会软腭微抬、咽腔变宽、喉位自然放松下沉。",
                        "带着这个宽阔感轻轻叹气并带出“呜（u）→ 哦（o）→ 啊（a）”滑音，感受声音在口腔中后部饱满回响。",
                        "将这种沉稳空间带入日常短句，注意嘴唇不必过度拉宽（微笑唇会让共鸣变亮）。",
                    ],
                    self_check="正确体感：喉部宽松沉稳、毫无挤压感。避坑：不要靠低头夹下巴强行压低喉结，那会导致声音发闷失真。",
                    dosage="每天 2 组 × 3 分钟。",
                )
            )

    # 5. Pitch Baseline & Floor Anchoring
    if pitch.f0_median_hz is not None:
        f0 = pitch.f0_median_hz
        low_p10_mtf = (
            target.profile == TargetProfile.MTF
            and pitch.f0_p10_hz is not None
            and pitch.f0_p10_hz < 140.0
        )
        if f0 < target.f0_min_hz or low_p10_mtf:
            anchor_lo = max(175, int(target.f0_min_hz + 10))
            anchor_hi = min(230, int(target.f0_min_hz + 35))
            plan.append(
                TrainingExercise(
                    priority="P2 关键巩固",
                    title="习惯音高托底与句尾防下沉（锚定词训练）",
                    target_issue=(
                    f"当前音高中位数 {f0:.0f} Hz（目标 {target.f0_min_hz:.0f}–{target.f0_max_hz:.0f} Hz）"
                    + (f"，P10 下限跌至 {pitch.f0_p10_hz:.0f} Hz" if pitch.f0_p10_hz is not None else "")
                ),
                    goal_zh="在不硬扯嗓子的前提下，把日常起音基线自然抬稳，尤其改掉句尾与三声/四声字突然砸进低音区的惯性。",
                    steps=[
                        f"挑一个你每天常说的短锚定词（如“嗯哼—”或“你好—”），对照调音器或实时音高线，轻声定在 {anchor_lo}–{anchor_hi} Hz 左右并记住该体感。",
                        "练习“单音接短句”：先轻说锚定词稳住音高，不中断直接接 6–8 字短句（例如：“嗯哼—今天天气很舒服”），重点盯住「最后两个字」，允许自然微落但不砸到 150 Hz 以下。",
                        "专门挑中文三声/四声结尾的短语（如“好好休息 / 马上过来 / 确实挺好”）慢速朗读，体会三声不必压到喉咙最底、轻轻拐一下就足够听清。",
                    ],
                    self_check="自检标准：复测时 P10 下限逐步抬升到 150–160 Hz 以上，目标区占比突破 60%–75%，且说话全程不觉得吊嗓子。",
                    dosage="每天 1–2 组 × 3 分钟，也可融入日常开口第一句话前默念锚定。",
                )
            )
        elif f0 > target.f0_max_hz:
            plan.append(
                TrainingExercise(
                    priority="P2 关键巩固",
                    title="习惯音高放松下放训练",
                    target_issue=f"当前音高中位数 {f0:.0f} Hz 高于目标上限 ({target.f0_max_hz:.0f} Hz)",
                    goal_zh="通过放松声带纵张力自然下放基线，同时避免压喉代偿。",
                    steps=[
                        "做一次放松的叹气“哈——”，顺着呼气尾端自然落到目标音区（不刻意往下压到底）。",
                        "在舒适低音上朗读平缓陈述句，刻意减弱激动时音高骤然上挑的幅度。",
                    ],
                    self_check="正确体感：音高下降但喉咙依然松弛，无卡顿或剧烈气泡音。",
                    dosage="每天 1–2 组 × 3 分钟。",
                )
            )

    # 6. Endurance / Anti-Drift Training (when timeline shows significant drift)
    has_drift = (
        (health.f0_drift_st_per_min is not None and abs(health.f0_drift_st_per_min) >= 2.2)
        or (health.vtl_drift_cm_per_min is not None and abs(health.vtl_drift_cm_per_min) >= 0.4)
        or (health.weight_drift_per_min is not None and abs(health.weight_drift_per_min) >= 12.0)
    )
    if has_drift:
        drift_desc = []
        if health.f0_drift_st_per_min is not None:
            drift_desc.append(f"音高 {health.f0_drift_st_per_min:+.1f} 半音/分")
        if health.vtl_drift_cm_per_min is not None:
            drift_desc.append(f"VTL {health.vtl_drift_cm_per_min:+.2f} cm/分")
        if health.weight_drift_per_min is not None:
            drift_desc.append(f"重量 {health.weight_drift_per_min:+.1f}/分")
        plan.append(
            TrainingExercise(
                priority="P1 核心优先" if (len(plan) < 3) else "P2 关键巩固",
                title="长段耐力防回落：“换气即重置（Breath-Reset）”三段法",
                target_issue=f"长段说话出现明显耐力漂移（{'、'.join(drift_desc)}），后半段肌肉记忆易滑回旧基线",
                goal_zh="打破“前两句很像、说到第 15 秒喉位和声音重量全掉回去”的瓶颈，把短期发声技巧固化为长对话耐力。",
                steps=[
                    "第一阶段（单句重置）：读标准短文时，「每读完 1 个逗号/句号停顿 1 秒」；换气吸气时微微上提笑肌、脑中闪回轻薄明亮状态，再开下一句。",
                    "第二阶段（两句连读）：连续说 2 句后再做一次“换气重置”，重点检查第 2 句结尾有没有比第 1 句沉。",
                    "第三阶段（30 秒即兴口语实战）：随便聊今天吃了什么，规定每次说“嗯/然后/就是”这类停顿填充词时，顺手用极轻的声带重量把喉位重新归位。",
                ],
                self_check="自检标准：复测 30 秒以上即兴口语时，时间轴音高漂移收窄到 ±1.5 半音/分以内，VTL 漂移收窄到 ±0.3 cm/分以内。",
                dosage="每天 1 次 5 分钟长段朗读 + 即兴复述，坚持 1–2 周可显著稳固肌肉耐力。",
            )
        )

    # 7. Passaggio / Pitch Break Smoothing
    if health.pitch_break_count >= 3:
        plan.append(
            TrainingExercise(
                priority="P2 关键巩固",
                title="换声点（Passaggio）平滑衔接：轻音量 `ng` 滑音",
                target_issue=f"检测到 {health.pitch_break_count} 次 >5 半音的音高断层，声区切换不够平滑",
                goal_zh="消除真声与混声/头声交界处的突兀断层（破音或突然跳假声），让语调大起伏时依然连贯自然。",
                steps=[
                    "发后鼻音“ng——”（就像发“哼/英”末尾的鼻音，舌后部贴软腭，嘴巴微张），先找到最省力的中低音。",
                    "像救护车鸣笛一样做慢速滑音（低 → 高 → 低），关键秘诀：「每当滑到快要破音/发紧的高度时，主动把音量再放轻 30%，绝不顶气硬冲」。",
                    "滑音全程不断裂后，把 `ng` 换成 `u`（呜）重复 5 次，再过渡到带大起伏疑问句（如“真的假的呀？居然这么巧！”）。",
                ],
                self_check="自检标准：上下滑音像拉小提琴一样连贯，无“咔嗒”一声跳变；复测音高断层次数降至 0–2 次。",
                dosage="每天 1 组 × 2–3 分钟（适合在 SOVT 热身后立刻练）。",
            )
        )

    # 8. Hard Glottal Onset Softening (mainly for MTF / Androgynous or high hard onset ratio)
    if (
        style.hard_onset_ratio is not None
        and style.hard_onset_ratio >= 0.35
        and target.profile != TargetProfile.FTM
    ):
        plan.append(
            TrainingExercise(
                priority="P3 细节雕琢",
                title="硬起音柔化：`h-` 微气流软着陆训练",
                target_issue=(
                    f"硬起音占比偏高（{style.hard_onset_ratio * 100:.1f}%"
                    + (f"，中位上升 {style.onset_attack_ms:.1f} ms" if style.onset_attack_ms is not None else "")
                    + "），词首略显干脆偏硬"
                ),
                goal_zh="减少元音开头声门瞬间撞击的爆破感，让每句话的起音更柔和顺滑、同时减轻声带冲击磨损。",
                steps=[
                    "选一组中文零声母/开口词：安静、一点、屋檐、偶尔、一定。",
                    "第一轮刻意在词首加一个轻柔的英文 `h` 气流：读成“h-安静、h-一点、h-屋檐”，体会声带先有气流掠过再轻轻起振。",
                    "第二轮把 `h` 缩减到只剩 20%（几乎听不见叹气声），保留那种“先松后振”的顺滑感，再带入完整短句朗读。",
                ],
                self_check="自检标准：录音中词首不再有明显的“咯噔”喉塞爆破音，硬起音比例逐步降至 25% 以下。",
                dosage="每天 1 组 × 2 分钟，作为朗读前的精修练习。",
            )
        )

    # 9. Fricative Articulation Tuning
    if (
        style.fricative_cog_hz is not None
        and "fricative_cog_hz" not in low_conf
    ):
        cog = style.fricative_cog_hz
        if target.profile == TargetProfile.MTF and cog < target.fricative_cog_min_hz:
            plan.append(
                TrainingExercise(
                    priority="P3 细节雕琢",
                    title="清擦音靠前清脆化（s / sh / x 口腔前位练习）",
                    target_issue=f"清擦音频谱重心 {cog:.0f} Hz 偏低（目标 {target.fricative_cog_min_hz:.0f}–{target.fricative_cog_max_hz:.0f} Hz）",
                    goal_zh="微调舌尖靠前位置与嘴角轻展度，让齿音听感更轻盈清脆。",
                    steps=[
                        "嘴角微微自然上扬（像放松微笑，不要僵硬咧嘴），舌尖轻轻靠近下齿背或上齿龈前缘。",
                        "慢速轻念词串：“四、细、洒、思思、青石、轻轻、其实”，留意 `s/x` 的气流摩擦声集中在门牙附近而非口腔深处。",
                    ],
                    self_check="自检标准：齿音清脆自然但不刺耳喷麦，复测擦音 COG 上升至 6000 Hz 以上。",
                    dosage="每天 1 组 × 2 分钟。",
                )
            )
        elif target.profile == TargetProfile.FTM and cog > target.fricative_cog_max_hz:
            plan.append(
                TrainingExercise(
                    priority="P3 细节雕琢",
                    title="清擦音柔化厚实化（放松前舌与唇展）",
                    target_issue=f"清擦音频谱重心 {cog:.0f} Hz 偏尖亮（目标 {target.fricative_cog_min_hz:.0f}–{target.fricative_cog_max_hz:.0f} Hz）",
                    goal_zh="略微放松嘴角拉宽与舌前部紧张度，让辅音听感更厚实自然。",
                    steps=[
                        "放松唇角（保持中性唇形不外展），舌尖稍向后退 1–2 毫米。",
                        "用自然语速读“四点、细雨、石板、思绪”，让辅音与后续低沉元音自然衔接。",
                    ],
                    self_check="自检标准：齿音不再显得尖细突兀，复测 COG 回落至 4000–5600 Hz。",
                    dosage="每天 1 组 × 2 分钟。",
                )
            )

    # 10. Nasality Calibration
    if style.nasality_a1_p0_db is not None and style.nasality_a1_p0_db < -2.0:
        plan.append(
            TrainingExercise(
                priority="P3 细节雕琢",
                title="去鼻音排查与软腭抬升对比练习",
                target_issue=f"鼻化度指标偏重 (A1-P0 = {style.nasality_a1_p0_db:.1f} dB)",
                goal_zh="区分“口腔前部高共鸣”与“捏鼻式鼻音”，让音色更通透明亮。",
                steps=[
                    "用手指轻轻捏住鼻翼，连续发“啊—衣—乌”以及说不含 m/n/ng 的句子（如“大白兔吃萝卜”）。",
                    "如果捏鼻和松鼻时声音听感有明显闷塞变化，说明软腭漏气进了鼻腔；微微打开口腔后部（轻抬软腭），练到捏/松鼻子音色几乎完全一致。",
                ],
                self_check="自检标准：纯口音字捏鼻不变闷，A1-P0 回到 0 dB 以上。",
                dosage="每次发现声音发闷发鼻时自检 1 分钟。",
            )
        )

    # Fallback maintenance plan if everything is already balanced and on target
    if not plan:
        plan.append(
            TrainingExercise(
                priority="P2 关键巩固",
                title="高阶巩固：多情绪与音量阶梯情景实战",
                target_issue="当前各项核心声学指标已高度贴合目标区间且健康稳定",
                goal_zh="把实验室/安静环境下的理想声音泛化到日常聊天、打电话、大笑及情绪波动场景。",
                steps=[
                    "进行 3 级音量阶梯练习：用轻声 → 正常 → 稍大声（模拟叫隔壁房间的人）各说同一句，检查大声时是否仍保持平衡。",
                    "进行 60 秒以上自由脱稿聊天录音（模拟语音通话），关注笑声、停顿填充词“嗯/呃”是否与主语流和谐衔接。",
                    "每周用相同麦克风复测一次 90 秒标准协议，使用 `voinalyzer compare` 追踪长期稳定性曲线。",
                ],
                self_check="自检标准：大声说话不紧绷、60 秒自由口语无明显喉位/音高漂移。",
                dosage="每周巩固 2–3 次，每次 5 分钟即可。",
            )
        )

    return plan


def generate_diagnostics(
    target: TargetRanges,
    quality: AudioQualityReport,
    pitch: PitchMetrics,
    resonance: ResonanceMetrics,
    weight: WeightMetrics,
    fullness: FullnessBalance,
    style: StyleProsodyMetrics,
    health: StabilityHealthMetrics,
    advanced: Optional[AdvancedAcousticsMetrics] = None,
) -> DiagnosticFeedback:
    # 1. Pillar scores (0-100)
    s_pitch = _range_score(pitch.f0_median_hz, target.f0_min_hz, target.f0_max_hz, falloff=70.0)
    s_res = _range_score(
        resonance.size_index_0_100, target.size_score_min, target.size_score_max, falloff=40.0
    )
    s_weight = _range_score(
        weight.weight_index_0_100, target.weight_score_min, target.weight_score_max, falloff=45.0
    )

    # Style score combines fricative COG (if high confidence) + macro intonation presence
    style_parts: List[float] = []
    if (
        style.fricative_cog_hz is not None
        and "fricative_cog_hz" not in quality.low_confidence_metrics
    ):
        sc = _range_score(
            style.fricative_cog_hz,
            target.fricative_cog_min_hz,
            target.fricative_cog_max_hz,
            falloff=2800.0,
        )
        if sc is not None:
            style_parts.append(sc)
    if style.macro_intonation_sd_st is not None:
        if target.profile == TargetProfile.MTF:
            style_parts.append(
                _range_score(style.macro_intonation_sd_st, 1.4, 4.5, falloff=2.5) or 70.0
            )
        elif target.profile == TargetProfile.FTM:
            style_parts.append(
                _range_score(style.macro_intonation_sd_st, 0.5, 2.2, falloff=2.5) or 70.0
            )
        else:
            style_parts.append(
                _range_score(style.macro_intonation_sd_st, 0.9, 3.2, falloff=2.5) or 70.0
            )
    s_style = round(sum(style_parts) / len(style_parts), 1) if style_parts else None

    # Stability score
    stab_score = 100.0
    if health.pitch_break_count > 0:
        stab_score -= min(35.0, health.pitch_break_count * 10.0)
    if health.f0_drift_st_per_min is not None:
        stab_score -= min(30.0, max(0.0, abs(health.f0_drift_st_per_min) - 1.5) * 6.0)
    if health.vtl_drift_cm_per_min is not None:
        stab_score -= min(25.0, max(0.0, abs(health.vtl_drift_cm_per_min) - 0.5) * 15.0)
    s_stability = round(max(0.0, stab_score), 1)

    # Health score
    health_score = 100.0
    if health.strain_risk_level == "high":
        health_score -= 45.0
    elif health.strain_risk_level == "moderate":
        health_score -= 20.0
    if health.breathiness_risk_level == "high":
        health_score -= 35.0
    elif health.breathiness_risk_level == "moderate":
        health_score -= 15.0
    s_health = round(max(0.0, health_score), 1)

    pillar_scores: Dict[str, Optional[float]] = {
        "pitch": s_pitch,
        "resonance": s_res,
        "weight": s_weight,
        "style": s_style,
        "stability": s_stability,
        "health": s_health,
    }

    strengths: List[str] = []
    priorities: List[str] = []
    tips: List[str] = []

    # Pitch analysis
    if pitch.f0_median_hz is not None:
        if target.f0_min_hz <= pitch.f0_median_hz <= target.f0_max_hz:
            strengths.append(
                f"习惯音高（中位数 {pitch.f0_median_hz:.0f} Hz）已稳定落入「{target.label_zh}」区间。"
            )
        elif pitch.f0_median_hz < target.f0_min_hz:
            priorities.append(
                f"音高偏低（中位数 {pitch.f0_median_hz:.0f} Hz，目标参考 {target.f0_min_hz:.0f}–{target.f0_max_hz:.0f} Hz）。"
            )
            tips.append(
                "音高不必强行拔太高：先配合缩小共鸣空间并减轻声带重量，自然把习惯音高抬升 2–3 个半音会更省力。"
            )
        else:
            priorities.append(
                f"音高偏高（中位数 {pitch.f0_median_hz:.0f} Hz，目标参考 {target.f0_min_hz:.0f}–{target.f0_max_hz:.0f} Hz）。"
            )
            tips.append(
                "可放松喉部、略微下放习惯音高，注意不要用憋气或硬压下巴的方式强降音高。"
            )

    # Resonance / Size analysis (consistent with both VTL band and Size score!)
    if resonance.size_index_0_100 is not None and resonance.apparent_vtl_cm is not None:
        vtl_in = target.vtl_min_cm <= resonance.apparent_vtl_cm <= target.vtl_max_cm
        size_in = (target.size_score_min - 1.5) <= resonance.size_index_0_100 <= (target.size_score_max + 1.5)
        if vtl_in or size_in:
            edge_note = (
                "（已触及目标下沿，可继续温和巩固以留出安全余量）"
                if resonance.size_index_0_100 < target.size_score_min + 4.0 and target.profile == TargetProfile.MTF
                else ""
            )
            strengths.append(
                f"声道共鸣尺寸（估算声道 {resonance.apparent_vtl_cm:.2f} cm，明亮度 {resonance.size_index_0_100:.1f}/100）已进入目标区间{edge_note}。"
            )
        elif resonance.size_index_0_100 < target.size_score_min - 1.5:
            priorities.append(
                f"共鸣空间偏大/偏暗（估算声道 {resonance.apparent_vtl_cm:.2f} cm，明亮度 {resonance.size_index_0_100:.1f}/100）。"
            )
            tips.append(
                "提升共鸣明亮度比单纯提高音高更关键：可练习轻柔的“大狗→小狗气喘法 + 衣/诶/啊前元音迁移”，切忌颈部硬绷。"
            )
        else:
            priorities.append(
                f"共鸣空间偏小/偏亮（估算声道 {resonance.apparent_vtl_cm:.2f} cm，明亮度 {resonance.size_index_0_100:.1f}/100）。"
            )
            tips.append(
                "想让音色更厚实沉稳，可练习轻微“打哈欠开头”的咽腔打开感（放松而非强压喉结），扩大口腔后部空间。"
            )

    # Weight & Fullness balance
    if fullness.quadrant in ("balanced_bright", "balanced_dark", "balanced_neutral"):
        strengths.append(f"尺寸与声音重量协调：{fullness.quadrant_label_zh}。")
    elif fullness.quadrant == "overfull_buzzy":
        w_txt = f"重量 {weight.weight_index_0_100:.1f}/100 " if weight.weight_index_0_100 is not None else ""
        gap_txt = f"，偏差 {fullness.balance_gap:+.1f}" if fullness.balance_gap is not None else ""
        priorities.append(f"饱满度失衡：{fullness.quadrant_label_zh}（{w_txt}相对尺寸偏重{gap_txt}）。")
        tips.append(
            "当前属于“小空间配重声带”的典型状态：优先减重——从极轻清晰哼鸣过渡到日常音量，减小声带接触厚度与胸声推力，不要靠大漏气减重。"
        )
    elif fullness.quadrant == "underfull_hollow":
        priorities.append(f"饱满度失衡：{fullness.quadrant_label_zh}（空间偏大但重量偏轻）。")
        tips.append(
            "当前听感偏空洞：如果是女性化目标，优先缩小共鸣空间；如果是男性化目标，在保持大空间的同时适度增加声带闭合厚度。"
        )
    elif fullness.quadrant == "breathy_weak":
        priorities.append("声音偏虚/气声偏多：声带闭合效率偏低。")
        tips.append(
            "轻重量 ≠ 大漏气：先做轻声哼鸣（m/n）找声带轻触振动的清晰感，再过渡到元音，减少多余气流损耗。"
        )

    # Style strengths & cues
    if (
        style.fricative_cog_hz is not None
        and "fricative_cog_hz" not in quality.low_confidence_metrics
    ):
        if target.fricative_cog_min_hz <= style.fricative_cog_hz <= target.fricative_cog_max_hz:
            strengths.append(
                f"清擦音构音（COG {style.fricative_cog_hz:.0f} Hz）精准落入目标区，咬字清脆度表现极佳。"
            )
        elif target.profile == TargetProfile.MTF and style.fricative_cog_hz < target.fricative_cog_min_hz:
            tips.append(
                f"清擦音（s/sh/x）频谱重心偏低（{style.fricative_cog_hz:.0f} Hz），可尝试舌尖略微靠前、微笑唇形，让齿音更清脆。"
            )
        elif target.profile == TargetProfile.FTM and style.fricative_cog_hz > target.fricative_cog_max_hz:
            tips.append(
                f"清擦音频谱重心偏尖亮（{style.fricative_cog_hz:.0f} Hz），可略微放松唇部拉宽与舌前张力，让辅音更柔和厚实。"
            )

    if style.macro_intonation_sd_st is not None:
        if target.profile == TargetProfile.MTF and 1.4 <= style.macro_intonation_sd_st <= 5.0:
            strengths.append(
                f"去字调宏观语调起伏（{style.macro_intonation_sd_st:.2f} 半音 SD）丰富自然，具备灵动的表达韵律。"
            )
        elif target.profile == TargetProfile.FTM and 0.5 <= style.macro_intonation_sd_st <= 2.2:
            strengths.append(
                f"宏观语调起伏（{style.macro_intonation_sd_st:.2f} 半音 SD）沉稳克制，贴合目标语流风格。"
            )

    if style.nasality_a1_p0_db is not None:
        if style.nasality_a1_p0_db < -2.0:
            tips.append(
                f"检测到偏高鼻化倾向（A1-P0 = {style.nasality_a1_p0_db:.1f} dB），捏住鼻子发“啊/衣”测试声音是否明显变闷，注意区分高口腔共鸣与鼻音。"
            )
        elif style.nasality_a1_p0_db >= 0.0:
            strengths.append(f"鼻音控制干净（A1-P0 = {style.nasality_a1_p0_db:.2f} dB），高共鸣来自口腔而非捏鼻鼻音。")

    if (
        style.hard_onset_ratio is not None
        and style.hard_onset_ratio >= 0.35
        and target.profile != TargetProfile.FTM
    ):
        priorities.append(f"词首偏硬起音（占比 {style.hard_onset_ratio * 100:.1f}%），可适度柔化起音。")
        tips.append("练习在零声母词前加极轻的 `h-` 微气流软着陆，减轻声门起音撞击感。")

    # Stability & Health strengths / priorities
    if health.strain_risk_level == "low" and health.breathiness_risk_level == "low":
        hnr_str = f"（HNR {weight.hnr_db:.1f} dB 清澈无漏气）" if (weight.hnr_db and weight.hnr_db >= 13.5) else ""
        strengths.append(f"嗓音健康基底良好：未见明显喉部挤压或过度漏气风险{hnr_str}。")
    elif health.strain_risk_level in ("moderate", "high"):
        priorities.insert(0, f"嗓音健康提示：检测到{('较高' if health.strain_risk_level == 'high' else '轻度')}喉部紧绷/挤压代偿风险。")

    if health.pitch_break_count >= 3:
        priorities.append(f"换声点衔接有待平滑（检测到 {health.pitch_break_count} 次 >5 半音音高断层）。")
        tips.append("用小音量 `ng` 鼻韵母做慢速上下滑音，在容易破音的高度主动减轻音量让声区无缝交接。")

    if health.f0_drift_st_per_min is not None and abs(health.f0_drift_st_per_min) >= 2.5:
        direction = "下滑" if health.f0_drift_st_per_min < 0 else "上飘"
        extra_drift = []
        if health.vtl_drift_cm_per_min is not None and health.vtl_drift_cm_per_min >= 0.35:
            extra_drift.append(f"喉位同步下沉（VTL {health.vtl_drift_cm_per_min:+.2f} cm/分）")
        if health.weight_drift_per_min is not None and health.weight_drift_per_min >= 10.0:
            extra_drift.append(f"声音重量逐渐变沉（{health.weight_drift_per_min:+.1f}/分）")
        extra_str = f"，且伴随{'、'.join(extra_drift)}" if extra_drift else ""
        priorities.append(
            f"长段耐力漂移：连续说话时音高呈明显{direction}趋势（{health.f0_drift_st_per_min:+.1f} 半音/分钟）{extra_str}。"
        )
        tips.append("采用“换气即重置”法：每说 1–2 句换气停顿后，用轻柔笑肌吸气或极轻哼鸣重新锚定喉位与轻重量。")

    metric_interps = _build_metric_interpretations(
        target, quality, pitch, resonance, weight, fullness, style, health, advanced
    )
    advanced_details = _build_advanced_details(
        target, pitch, resonance, weight, fullness, advanced
    )
    training_plan = _build_training_plan(
        target, quality, pitch, resonance, weight, fullness, style, health
    )

    if not strengths:
        strengths.append("已完成全维度声学建档，后续可用同一麦克风纵向对比每次训练进步。")
    if not tips:
        tips.append("当前各维度协调度较好，下一步重点可通过 30 秒以上即兴口语与音量阶梯练习巩固肌肉记忆。")

    # Concise non-judgmental summary
    valid_core = [v for k, v in pillar_scores.items() if k in ("pitch", "resonance", "weight") and v is not None]
    core_avg = sum(valid_core) / len(valid_core) if valid_core else 0.0
    if health.strain_risk_level == "high":
        summary = f"【安全优先】本次录音检测到较明显的发声紧绷风险，建议先放松声带再微调音色（核心目标匹配参考分 {core_avg:.0f}/100）。"
    elif core_avg >= 82.0 and fullness.quadrant.startswith("balanced"):
        summary = f"整体声学画像与「{target.label_zh}」高度匹配（核心匹配参考 {core_avg:.0f}/100），尺寸与声音重量自然平衡，可重点向长段自然对话巩固。"
    elif core_avg >= 60.0:
        summary = f"核心方向已逐步接近「{target.label_zh}」（核心匹配参考 {core_avg:.0f}/100），当前状态为「{fullness.quadrant_label_zh}」，按下方定制处方优先攻克 P1 项即可明显提升自然度。"
    else:
        summary = f"当前声音距「{target.label_zh}」仍有一定调节空间（核心匹配参考 {core_avg:.0f}/100），建议按下方定制处方从共鸣尺寸与声带重量的平衡入手，循序渐进建立舒适的新基线。"

    return DiagnosticFeedback(
        target_profile=target.profile,
        target_label_zh=target.label_zh,
        pillar_scores=pillar_scores,
        metric_interpretations=metric_interps,
        advanced_details=advanced_details,
        summary_zh=summary,
        strengths=strengths,
        priorities=priorities,
        actionable_tips=tips,
        training_plan=training_plan,
    )
