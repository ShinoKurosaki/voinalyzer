# Voinalyzer

> **100% 本地离线、面向跨性别嗓音训练（女性化 MTF / 男性化 FTM / 中性化 / 自定义参考音色）的全维度声学评估与可视化桌面实验室。**

所有音频采集、声学分析、历史数据库（SQLite）与可选 ONNX 神经推理均在**用户本机完成**，音频绝不上传至任何服务器。

---

## 核心功能亮点

1. **核心感知三元组与饱满度平衡矩阵（Fullness = Size × Weight）**
   * **音高（Pitch）**：双通自适应抗跳变基频追踪（中位数、P10–P90、半音跨度、目标区覆盖率）。
   * **声道尺寸 / 共鸣（Vocal Size）**：动态上限校正的 F1–F4、共振峰间距（ΔF）、表观声道长度（VTL）、F1–F2 元音共振峰定位图。
   * **声音重量（Vocal Weight）**：LTAS Alpha Ratio、Spectral Tilt、H1-H2、CPPS、HNR，精准区分“轻薄清晰”与“过度漏气”。
   * **二维饱满度象限**：直观定位「明亮平衡 / 浑厚平衡 / 中性平衡 / 过满嗡嗡（Overfull）/ 空洞发虚（Hollow）/ 漏气偏虚」。
2. **风格、构音与中文语调适配**
   * 清擦音频谱重心（`s/sh/x` COG）、近似元音空间面积（VSA）、硬/软起音上升时间、**剥离中文四声后的短语级宏观语调起伏**、气泡音占比、鼻化度（A1-P0）、节奏指数（%V / nPVI）。
3. **高阶物理声学实验室（Phase 3）**
   * **声门逆滤波（Alku IAIF）**：剥离声道还原声门气流波，提取开商（OQ）与归一化振幅商（NAQ）。
   * **精细声道几何**：共振峰带宽 `B1–B4`、非均匀比例 `F2/F1 · F3/F2`、梨状窝高频反共振峰零点。
   * **心理声学与防穿帮**：Zwicker Bark 24 临界频带尖锐度（acum）与 4 Hz 语流波动、塞音 VOT 代理、换气吸气声与呼吸群时长、分句自然落差（Declination）、换声点（Passaggio）断层精确秒数定位。
4. **稳定性追踪、嗓音健康安全预警与定制实操训练处方**
   * 滑动窗口时间轴漂移 + 波形点击跳转精听；喉部挤压代偿风险与过度漏气预警；按「安全热身 → P1 核心优先 → P2 关键巩固 → P3 细节雕琢」自动生成分步中文实操练声处方。
5. **多形态运行 & 可选本地 ONNX 增强**
   * 支持 **Tauri v2 原生 Windows 桌面端**、**本地 Web 实验室**与 **CLI 命令行**三种方式。
   * 内置 0 参数物理 DSP 引擎开箱即用；可选一键下载 **Silero VAD v5 ONNX（~2 MB）**，并支持手动导入 **audEERING `wav2vec2-age-gender` ONNX** 启用神经听觉性别切片打分。

---

## 快速开始

### 方式一：直接安装 Windows 桌面端（推荐）
前往本仓库 [Releases](https://github.com/ShinoKurosaki/voinalyzer/releases) 下载 `Voinalyzer_x.x.x_x64-setup.exe` 安装即可使用，无需安装 Python 或 Node.js。

### 方式二：源码运行（Python 3.11+ & Node 20+）

```powershell
# 1. 创建虚拟环境并安装后端（含 ONNX Runtime）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[ai,dev]"

# 2. 构建前端界面
cd frontend
npm install
npm run build
cd ..

# 3. 启动本地 Web 实验室（自动打开 http://127.0.0.1:8765）
.\.venv\Scripts\voinalyzer.exe web
```

### CLI 常用命令

```powershell
voinalyzer protocol                                      # 查看 90 秒中文标准体检协议
voinalyzer analyze path\to\voice.wav --target mtf        # 全维度评估 (mtf / ftm / androgynous)
voinalyzer analyze voice.wav --reference target.wav      # 以参考人声录音作为自定义目标
voinalyzer compare before.wav after.wav                  # A/B 纵向对比训练前后变化
voinalyzer models --download silero_vad_v5               # 一键拉取 2 MB 本地 Silero VAD ONNX
voinalyzer self-test                                     # 生成合成声学样本自检管线
```

### 自行构建 Windows 桌面安装包（需要 Rust + MSVC）

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_desktop.ps1
```

---

## 目录结构

* `src/voinalyzer/`：Python 核心声学 DSP、IAIF 逆滤波、ONNX 推理、FastAPI 服务与 CLI
* `frontend/`：React + TypeScript + TailwindCSS + ECharts 深色实验室前端
* `src-tauri/`：Tauri v2 原生桌面外壳与 Sidecar 进程树托管
* `protocols/`：《90 秒中文标准化嗓音体检协议》定义
* `docs/`：项目架构计划书与协议设计文档
* `tests/`：声学分离度、边界容错、API/WebSocket 与 ONNX 回归测试

---

## 免责声明

Voinalyzer 是一款开源声学量化与训练辅助工具，**不构成任何医学诊断或临床言语治疗建议**。练声过程中如出现持续声哑、喉部疼痛或明显发声疲劳，请立即停止训练并咨询耳鼻喉科医师或专业言语治疗师（SLP）。

## License

[MIT](./LICENSE)
