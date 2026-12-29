"""Rich CLI entrypoint for Voinalyzer (Phase 1 MVP)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .model_manager import delete_model, download_model, get_models_dir, import_model_file, list_model_status
from .models import AnalysisReport, TargetProfile
from .pipeline import analyze_audio, compare_reports
from .synth_fixtures import generate_synthetic_suite

app = typer.Typer(
    name="voinalyzer",
    help="Voinalyzer - 100% 本地离线的跨性别嗓音训练全维度声学评估工具",
    add_completion=False,
)
console = Console()


def _fmt(val: object, suffix: str = "") -> str:
    if val is None:
        return "[dim]N/A[/dim]"
    return f"{val}{suffix}"


def _render_report(report: AnalysisReport) -> None:
    q = report.quality
    status_color = {"good": "green", "warn": "yellow", "poor": "red"}[q.status]
    status_zh = {"good": "优良", "warn": "有提醒", "poor": "偏低"}[q.status]

    console.print(
        Panel.fit(
            f"[bold cyan]Voinalyzer v{report.engine_version}[/bold cyan] · 全维度声学体检报告\n"
            f"音频: [white]{Path(report.audio_path).name}[/white] ｜ "
            f"目标: [bold magenta]{report.target_ranges.label_zh}[/bold magenta] ｜ "
            f"录音质检: [{status_color}]{status_zh}[/{status_color}] "
            f"(SR {q.original_sample_rate_hz} Hz / 有效频宽 {q.effective_bandwidth_hz:.0f} Hz / SNR {q.snr_db:.1f} dB / 纯人声 {q.speech_duration_sec:.1f}s)",
            border_style="cyan",
        )
    )

    if q.warnings:
        for w in q.warnings:
            console.print(f"[yellow]⚠ 录音质检提示:[/yellow] {w}")

    # 1. Core Pillars Table
    interps = report.diagnostics.metric_interpretations
    t_core = Table(title="一、核心感知三元组与饱满度平衡", show_lines=True, expand=True)
    t_core.add_column("维度", style="bold cyan", ratio=14, overflow="fold")
    t_core.add_column("核心指标", style="white", ratio=38, overflow="fold")
    t_core.add_column("动态解读与状态", style="green", ratio=48, overflow="fold")

    p = report.pitch
    r = report.resonance
    w = report.weight
    f = report.fullness

    t_core.add_row(
        "音高 (Pitch)",
        f"中位数 {_fmt(p.f0_median_hz, ' Hz')} ｜ P10–P90: {_fmt(p.f0_p10_hz)}–{_fmt(p.f0_p90_hz, ' Hz')}\n"
        f"跨度 {_fmt(p.f0_range_semitones, ' 半音')} ｜ 目标区占比 {_fmt(round(p.target_zone_ratio * 100, 1) if p.target_zone_ratio is not None else None, '%')}",
        interps.get("pitch", ""),
    )
    t_core.add_row(
        "声道尺寸 (Size)",
        f"估算声道 VTL {_fmt(r.apparent_vtl_cm, ' cm')} ｜ 明亮度 {_fmt(r.size_index_0_100, '/100')}\n"
        f"F1={_fmt(r.f1_median_hz)} / F2={_fmt(r.f2_median_hz)} / F3={_fmt(r.f3_median_hz)} / F4={_fmt(r.f4_median_hz)} Hz (ΔF={_fmt(r.formant_dispersion_hz)})",
        interps.get("resonance", ""),
    )
    t_core.add_row(
        "声音重量 (Weight)",
        f"重量指数 {_fmt(w.weight_index_0_100, '/100')} ｜ 气声指数 {_fmt(w.breathiness_index_0_100, '/100')}\n"
        f"H1-H2={_fmt(w.h1_h2_db, ' dB')} ｜ Alpha={_fmt(w.ltas_alpha_ratio_db, ' dB')} ｜ Tilt={_fmt(w.spectral_tilt_db_per_oct, ' dB/oct')}\n"
        f"CPPS={_fmt(w.cpps_db, ' dB')} ｜ HNR={_fmt(w.hnr_db, ' dB')}",
        interps.get("weight", ""),
    )
    t_core.add_row(
        "饱满度 (Fullness)",
        f"[bold]{f.quadrant_label_zh}[/bold]\n偏差值 {_fmt(f.balance_gap)} (接近 0 为平衡，正值偏重，负值偏空)",
        interps.get("fullness", f.explanation_zh),
    )
    console.print(t_core)

    # 2. Style & Prosody Table
    s = report.style_prosody
    t_style = Table(title="二、风格、构音与中文语调", show_lines=True, expand=True)
    t_style.add_column("项目", style="bold cyan", ratio=20, overflow="fold")
    t_style.add_column("数值", style="white", ratio=20, overflow="fold")
    t_style.add_column("动态解读（基于本次数据）", style="bright_white", ratio=60, overflow="fold")

    t_style.add_row("清擦音频谱重心 (COG)", _fmt(s.fricative_cog_hz, " Hz"), interps.get("fricative_cog", ""))
    t_style.add_row("近似元音空间 (VSA)", _fmt(s.vsa_hz2, " Hz²"), interps.get("vsa", ""))
    t_style.add_row(
        "起音上升时间 / 硬起音比",
        f"{_fmt(s.onset_attack_ms, ' ms')} / {_fmt(round(s.hard_onset_ratio * 100, 1) if s.hard_onset_ratio is not None else None, '%')}",
        interps.get("onset", ""),
    )
    t_style.add_row("去字调宏观语调起伏", _fmt(s.macro_intonation_sd_st, " 半音 SD"), interps.get("macro_intonation", ""))
    t_style.add_row(
        "句尾音高斜率 / 音高-音量相关",
        f"{_fmt(s.final_pitch_slope_st_per_sec, ' st/s')} / {_fmt(s.pitch_intensity_corr)}",
        interps.get("final_slope_corr", ""),
    )
    t_style.add_row(
        "气泡音占比 / 鼻化度 A1-P0",
        f"{_fmt(round(s.vocal_fry_ratio * 100, 1) if s.vocal_fry_ratio is not None else None, '%')} / {_fmt(s.nasality_a1_p0_db, ' dB')}",
        interps.get("fry_nasality", ""),
    )
    t_style.add_row(
        "节奏 (%V 浊音比 / nPVI)",
        f"{_fmt(s.vowel_duration_ratio_pct, '%')} / {_fmt(s.rhythm_pvi)}",
        interps.get("rhythm", ""),
    )
    console.print(t_style)

    # 3. Stability & Health Table
    h = report.stability_health
    strain_color = {"low": "green", "moderate": "yellow", "high": "red"}[h.strain_risk_level]
    breath_color = {"low": "green", "moderate": "yellow", "high": "red"}[h.breathiness_risk_level]

    t_health = Table(title="三、稳定性与嗓音健康安全监测", show_lines=True, expand=True)
    t_health.add_column("项目", style="bold cyan", ratio=18, overflow="fold")
    t_health.add_column("检测结果", style="white", ratio=34, overflow="fold")
    t_health.add_column("动态解读与安全提示", style="bright_white", ratio=48, overflow="fold")
    t_health.add_row(
        "时间轴漂移 (每分钟)",
        f"音高 {_fmt(h.f0_drift_st_per_min, ' 半音/分')}\n声道 VTL {_fmt(h.vtl_drift_cm_per_min, ' cm/分')} ｜ 重量 {_fmt(h.weight_drift_per_min, '/分')}",
        interps.get("drift", ""),
    )
    t_health.add_row(
        "声带微扰与粗糙度",
        f"Jitter {_fmt(h.jitter_local_pct, '%')} ｜ Shimmer {_fmt(h.shimmer_local_pct, '%')}\n粗糙度代理 {_fmt(h.roughness_proxy_0_100, '/100')} ｜ 音高断层 {h.pitch_break_count} 次",
        interps.get("perturbation_roughness", ""),
    )
    t_health.add_row(
        "风险评级与耐力",
        f"喉部挤压/紧张: [{strain_color}]{h.strain_risk_level.upper()}[/{strain_color}]\n"
        f"过度漏气风险: [{breath_color}]{h.breathiness_risk_level.upper()}[/{breath_color}]\n"
        f"最长连续浊音: {h.max_continuous_voiced_sec:.2f} s",
        interps.get("risk_mpt", "") + "\n" + "\n".join(f"• {n}" for n in h.health_notes),
    )
    console.print(t_health)

    # 3.5 Phase 3 Advanced Acoustics & Perceptual Slices Summary
    perc = report.perceptual
    t_adv = Table(title="三·进阶、高阶物理声学深度解析与听觉印象切片 (Phase 3)", show_lines=True, expand=True)
    t_adv.add_column("项目", style="bold cyan", ratio=18, overflow="fold")
    t_adv.add_column("实测与参考标尺", style="white", ratio=30, overflow="fold")
    t_adv.add_column("原理 · 深度交叉诊断 · 微调建议", style="bright_white", ratio=52, overflow="fold")
    for item in report.diagnostics.advanced_details:
        t_adv.add_row(
            item.title,
            f"{item.measured_summary}\n[dim]标尺: {item.reference_scale}[/dim]",
            f"[dim]原理:[/dim] {item.principle_zh}\n"
            f"[bold white]诊断:[/bold white] {item.diagnosis_zh}\n"
            f"[green]微调:[/green] {item.tuning_tip_zh}",
        )
    outlier_txt = (
        "\n".join(f"• {o.start_sec:.1f}–{o.end_sec:.1f}s (倾向 {o.feminine_tendency_0_100:.0f}/100): {o.note_zh}" for o in perc.outlier_moments)
        if perc.outlier_moments
        else "全程听觉印象稳定，未检测到显著偏离片段。"
    )
    t_adv.add_row(
        "听觉印象倾向切片",
        f"综合听觉倾向 {_fmt(perc.overall_feminine_tendency_0_100, '/100')} (0男–50中–100女)\n"
        f"波动标准差 SD={_fmt(perc.consistency_sd)} ｜ 切片数 {len(perc.slices)}",
        outlier_txt,
    )
    console.print(t_adv)

    # 4. Diagnostics Panel
    d = report.diagnostics
    scores_line = " ｜ ".join(
        f"{k}: {_fmt(v)}" for k, v in d.pillar_scores.items()
    )
    diag_lines = [
        f"[bold]{d.summary_zh}[/bold]",
        f"[dim]六大支柱参考分 (0-100): {scores_line}[/dim]",
        "",
        "[bold green]优势与已达标项:[/bold green]",
        *[f"  ✓ {x}" for x in d.strengths],
    ]
    if d.priorities:
        diag_lines.append("\n[bold yellow]优先微调项:[/bold yellow]")
        diag_lines.extend(f"  → {x}" for x in d.priorities)
    diag_lines.append("\n[bold cyan]核心要点速览:[/bold cyan]")
    diag_lines.extend(f"  • {x}" for x in d.actionable_tips)

    console.print(Panel("\n".join(diag_lines), title="四、综合诊断总览", border_style="magenta"))

    # 5. Detailed Step-by-Step Training Plan
    if d.training_plan:
        prio_colors = {
            "安全热身": "green",
            "P1 核心优先": "bold red",
            "P2 关键巩固": "bold yellow",
            "P3 细节雕琢": "bold cyan",
        }
        plan_blocks = []
        for idx, ex in enumerate(d.training_plan, start=1):
            p_col = prio_colors.get(ex.priority, "white")
            step_lines = "\n".join(f"    {i}. {st}" for i, st in enumerate(ex.steps, start=1))
            block = (
                f"[{p_col}][{ex.priority}][/{p_col}] [bold white]{idx}. {ex.title}[/bold white]\n"
                f"  [dim]针对问题:[/dim] {ex.target_issue}\n"
                f"  [dim]练习目标:[/dim] {ex.goal_zh}\n"
                f"  [bold cyan]实操步骤:[/bold cyan]\n{step_lines}\n"
                f"  [bold green]自检与避坑:[/bold green] {ex.self_check}\n"
                f"  [dim]建议频次:[/dim] {ex.dosage}"
            )
            plan_blocks.append(block)
        console.print(
            Panel(
                "\n\n".join(plan_blocks),
                title="五、定制实操训练处方（按优先级排序）",
                border_style="cyan",
            )
        )


@app.command()
def analyze(
    audio_path: Path = typer.Argument(..., help="本地录音文件路径 (支持 wav/mp3/m4a/flac)"),
    target: TargetProfile = typer.Option(
        TargetProfile.MTF, "--target", "-t", help="训练目标区间: mtf / ftm / androgynous"
    ),
    reference: Optional[Path] = typer.Option(
        None, "--reference", "-r", help="可选：导入一段参考人声录音作为自定义目标模板"
    ),
    json_out: Optional[Path] = typer.Option(
        None, "--json-out", "-o", help="可选：将完整结构化 JSON 报告保存到文件"
    ),
) -> None:
    """对单条本地录音执行全维度声学评估。"""
    report = analyze_audio(
        audio_path=audio_path,
        target_profile=target,
        reference_audio_path=reference,
    )
    _render_report(report)
    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        console.print(f"\n[green]已导出结构化报告至:[/green] {json_out.resolve()}")


@app.command()
def compare(
    before_path: Path = typer.Argument(..., help="对比前录音 / 基准录音"),
    after_path: Path = typer.Argument(..., help="对比后录音 / 新录音"),
    target: TargetProfile = typer.Option(TargetProfile.MTF, "--target", "-t"),
) -> None:
    """对比两条录音（如训练前后、或自己与参考人声）的全维度变化。"""
    rep_a = analyze_audio(before_path, target_profile=target)
    rep_b = analyze_audio(after_path, target_profile=target)
    diff = compare_reports(rep_a, rep_b)

    t = Table(
        title=f"Voinalyzer A/B 对比: {before_path.name}  →  {after_path.name}",
        show_lines=True,
    )
    t.add_column("指标", style="bold cyan")
    t.add_column("Before", justify="right")
    t.add_column("After", justify="right")
    t.add_column("变化量 (Δ)", justify="right", style="bold yellow")

    for row in diff["metrics"]:
        delta_val = row["delta"]
        delta_str = f"{delta_val:+}" if delta_val is not None else "N/A"
        t.add_row(row["name"], _fmt(row["before"]), _fmt(row["after"]), delta_str)

    t.add_row("饱满度状态", diff["fullness_before"], diff["fullness_after"], "—")
    t.add_row("喉部挤压风险", diff["strain_before"].upper(), diff["strain_after"].upper(), "—")
    console.print(t)


@app.command()
def protocol() -> None:
    """显示《90 秒中文标准化嗓音体检协议》与朗读脚本。"""
    proto_path = Path(__file__).resolve().parents[2] / "protocols" / "mandarin_90s.json"
    if not proto_path.exists():
        console.print("[red]未找到协议文件 protocols/mandarin_90s.json[/red]")
        raise typer.Exit(1)
    data = json.loads(proto_path.read_text(encoding="utf-8"))
    console.print(Panel.fit(f"[bold cyan]{data['title']}[/bold cyan] (v{data['version']})"))
    setup = data["recommended_setup"]
    console.print(
        f"[dim]建议录音设置: {setup['sample_rate_hz']} Hz 单声道 ｜ 麦距 {setup['mic_distance_cm']} cm ｜ {setup['environment']}[/dim]\n"
    )
    for step in data["steps"]:
        prompts_text = "\n".join(f"  「{p}」" for p in step["prompts"])
        console.print(
            Panel(
                f"{step['instruction']}\n\n[bold yellow]测试提示/文本:[/bold yellow]\n{prompts_text}\n\n"
                f"[dim]重点提取指标: {', '.join(step['primary_metrics'])}[/dim]",
                title=f"Step {step['order']} · {step['title']} ({step['duration_sec']}s)",
                border_style="blue",
            )
        )


@app.command("self-test")
def self_test() -> None:
    """生成 4 组不同声学画像的合成语音并验证 Voinalyzer 区分度。"""
    with tempfile.TemporaryDirectory(prefix="voinalyzer_selftest_") as tmp:
        fixtures = generate_synthetic_suite(tmp)
        table = Table(title="Voinalyzer 合成声学样本自检汇总", show_lines=True)
        table.add_column("合成样本", style="bold cyan")
        table.add_column("F0 (Hz)", justify="right")
        table.add_column("VTL (cm)", justify="right")
        table.add_column("Size", justify="right")
        table.add_column("Weight", justify="right")
        table.add_column("H1-H2", justify="right")
        table.add_column("擦音COG", justify="right")
        table.add_column("饱满度判定", style="bold magenta")

        for name, wav_path in fixtures.items():
            rep = analyze_audio(wav_path, target_profile=TargetProfile.MTF)
            table.add_row(
                name,
                _fmt(rep.pitch.f0_median_hz),
                _fmt(rep.resonance.apparent_vtl_cm),
                _fmt(rep.resonance.size_index_0_100),
                _fmt(rep.weight.weight_index_0_100),
                _fmt(rep.weight.h1_h2_db),
                _fmt(rep.style_prosody.fricative_cog_hz),
                rep.fullness.quadrant_label_zh,
            )
        console.print(table)


@app.command("models")
def models_status(
    download: Optional[str] = typer.Option(
        None, "--download", "-d", help="一键下载指定 ONNX 模型（如 silero_vad_v5）"
    ),
    import_id: Optional[str] = typer.Option(
        None, "--import-id", help="要导入的模型 ID（如 wav2vec2_age_gender）"
    ),
    import_file: Optional[Path] = typer.Option(
        None, "--file", "-f", help="本地 .onnx 模型文件路径（配合 --import-id 使用）"
    ),
    remove: Optional[str] = typer.Option(
        None, "--delete", help="删除已安装的本地模型 ID"
    ),
) -> None:
    """查看、下载、导入或删除本地 ONNX 增强模型。"""
    if download:
        console.print(f"[cyan]正在下载本地 ONNX 模型: {download} ...[/cyan]")
        try:
            res = download_model(download)
            console.print(f"[green]✓ 下载成功:[/green] {res['path']} ({res['size_mb']} MB)")
        except Exception as exc:
            console.print(f"[red]下载失败:[/red] {exc}")
            raise typer.Exit(1)

    if import_id and import_file:
        console.print(f"[cyan]正在校验并导入 ONNX 模型 {import_id} <- {import_file} ...[/cyan]")
        try:
            res = import_model_file(import_id, import_file.read_bytes(), import_file.name)
            console.print(f"[green]✓ 导入并校验通过:[/green] {res['path']} ({res['size_mb']} MB)")
        except Exception as exc:
            console.print(f"[red]导入失败:[/red] {exc}")
            raise typer.Exit(1)

    if remove:
        try:
            res = delete_model(remove)
            console.print(f"[yellow]已删除模型 {remove}:[/yellow] {res['deleted']}")
        except Exception as exc:
            console.print(f"[red]删除失败:[/red] {exc}")
            raise typer.Exit(1)

    rows = list_model_status()
    t = Table(title=f"Voinalyzer 本地 ONNX 模型清单 (目录: {get_models_dir()})", show_lines=True, expand=True)
    t.add_column("模型 ID", style="bold cyan")
    t.add_column("档位")
    t.add_column("用途")
    t.add_column("参数量", justify="right")
    t.add_column("预估体积", justify="right")
    t.add_column("本地状态")
    for r in rows:
        if r["installed"]:
            state = f"[green]已就绪 ({r['installed_size_mb']} MB)[/green]"
        elif r["engine_ready"] and r["can_auto_download"]:
            state = "[yellow]未安装 (可一键下载 / 导入 .onnx)[/yellow]"
        elif r["engine_ready"]:
            state = "[cyan]未安装 (可导入本地 .onnx)[/cyan]"
        else:
            state = "[dim]路线图预留 (当前由 DSP 运行)[/dim]"
        t.add_row(str(r["id"]), str(r["tier"]), str(r["role_zh"]), str(r["params"]), f"~{r['size_mb']} MB", state)
    console.print(t)


@app.command("web")
def launch_web(
    host: str = typer.Option("127.0.0.1", "--host", help="监听地址（默认仅限本机隐私安全）"),
    port: int = typer.Option(8765, "--port", "-p", help="监听端口"),
    no_browser: bool = typer.Option(False, "--no-browser", help="启动时不自动打开浏览器"),
) -> None:
    """一键启动 Voinalyzer 本地可视化实验室界面（100% 离线运行）。"""
    import threading
    import time
    import webbrowser

    import uvicorn

    url = f"http://{host}:{port}"
    console.print(
        Panel.fit(
            f"[bold cyan]Voinalyzer v{__version__} · 本地声音分析实验室[/bold cyan]\n"
            f"访问地址: [bold green]{url}[/bold green]  ｜  隐私模式: [green]100% 本机离线[/green]\n"
            f"[dim]按 Ctrl+C 停止服务[/dim]",
            border_style="cyan",
        )
    )
    if not no_browser:
        def _open() -> None:
            time.sleep(1.0)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run("voinalyzer.server:app", host=host, port=port, log_level="warning")


if __name__ == "__main__":
    app()
