# 小说翻译服务 (Novel Translator Service)

[English README](README.md)

基于 **Sakura-32B** (通过外部 llama-server) 和 **AMD AI Max 395** 优化的本地高质量小说翻译服务。

## ✨ 功能特点

- **高质量翻译**: 使用专为中日小说翻译微调的 Sakura-32B 模型。
- **硬件加速**: 通过外部 `llama-server.exe` 完美支持 AMD ROCm 硬件加速 (也支持 NVIDIA/macOS)。
- **多站点支持**:
  - **P站**: 支持直接提取 P站小说链接。
  - **K站**: 支持从 K站 归档中导入内容。
- **图文并茂**: 
  - **自动抓图**: 自动提取并显示小说中的插图。
  - **图片代理**: 内置反向代理，解决图片防盗链无法加载的问题。
- **智能处理**:
  - **双队列系统**: 提取与翻译并行处理，互不阻塞。
  - **智能分段**: 自动合并短段落、拆分长段落，最大化利用上下文窗口。
  - **上下文感知**: 保持翻译的连贯性，通过 prompt 传递前文摘要。
- **移动端优先体验**:
  - **安全访问**: 通过二维码扫码认证，仅限本地局域网用户访问。
  - **网页配置**: 直接在浏览器中配置 Cookie，无需修改配置文件。
  - **阅读进度记忆**: 自动保存阅读位置，手机端随时继续阅读。
  - **响应式界面**: 专为手机阅读优化的清爽界面。
- **系统集成**:
  - **防休眠**: 翻译任务进行时自动阻止 Windows 进入睡眠模式。
  - **自动浏览器**: 启动时自动打开 Web 界面。

## 📋 环境要求

### 1. 硬件
- **GPU**: 
  - **AMD**: 支持 ROCm 的显卡 (如 AMD AI Max 395, MI300, Radeon 7900XTX)
  - **NVIDIA**: RTX 3090/4090 (推荐 24GB+ 显存以运行 32B 模型)
  - **Apple Silicon**: M1/M2/M3 Max 或 Ultra (统一内存 64GB+)
- **内存/显存**: 
  - 运行 **32B 模型 (Q4量化)**: 需要约 20GB+ 显存/统一内存。
  - 运行 **72B 模型**: 需要约 48GB+ 显存。
- **操作系统**: Windows, Linux, 或 macOS

### 2. 软件
- Python 3.10+
- **llama-server** (请从 [llama.cpp releases](https://github.com/ggerganov/llama.cpp/releases) 下载对应版本):
  - **AMD 用户**: 下载 `llama-bxxxx-bin-win-rocm-x64.zip`
  - **NVIDIA 用户**: 下载 `llama-bxxxx-bin-win-cuda-cuXX.x-x64.zip`
  - **macOS 用户**: 使用 `brew install llama.cpp` 或自行编译
- Playwright (用于网页抓取)

### 3. 模型
- 下载 **Sakura-32B-Qwen2.5beta-v1.0-Q4_K_M.gguf** (约 20GB)
- 建议放置在固定目录 (例如: `D:\Models\`)

## 🚀 安装指南

1. **安装 Python 依赖**:
   ```bash
   pip install -r requirements.txt
   ```

2. **安装 Playwright 浏览器**:
   ```bash
   playwright install chromium
   ```

## 📖 使用说明

### 第一步：启动 LLM 服务器 (后端)

根据你的硬件选择启动方式，确保端口设置为 **5001**。

#### 选项 A: AMD 显卡 (ROCm)
```powershell
./llama-server.exe -m "D:\Models\sakura-32b.gguf" -c 8192 -ngl 99 --host 0.0.0.0 --port 5001
```

#### 选项 B: NVIDIA 显卡 (CUDA)
确保已安装 CUDA 驱动。
```powershell
./llama-server.exe -m "D:\Models\sakura-32b.gguf" -c 8192 -ngl 99 --host 0.0.0.0 --port 5001
```

#### 选项 C: Apple Silicon (macOS)
```bash
llama-server -m "/path/to/sakura-32b.gguf" -c 8192 -ngl 99 --host 0.0.0.0 --port 5001
```

* **-c 8192**: 上下文窗口大小 (小说翻译建议设置大一些)。
* **-ngl 99**: 将所有层加载到 GPU (对速度至关重要)。
* **--port 5001**: 翻译服务默认连接 5001 端口。

### 第二步：启动翻译服务 (前端与逻辑)

在本项目目录下打开新的终端窗口：

```powershell
# 运行启动脚本 (包含 Windows 信号处理修复)
start_windows.bat

# 或者直接使用 python 运行，支持自定义参数
python run.py --llm-port 5001
```

**命令行参数说明:**
- `--llm-port <端口>`: 指定 `llama-server` 运行的端口 (默认: 5001)。
- `--port <端口>`: 指定翻译服务 Web 界面的端口 (默认: 5000)。
- `--headless`: 启动时不自动打开浏览器。

### 第三步：连接与配置

1. 服务启动后会自动在浏览器打开 `http://localhost:5000`。
2. **P站 配置**:
   - 如果你需要访问限制级内容或避免 P站 访问频率限制，请按照界面上的指引填入 `PHPSESSID`。
   - 配置会自动保存到 `app_secrets.py` (该文件已被 git 忽略)。
3. **手机连接**:
   - 使用手机扫描屏幕上的二维码，即可将阅读界面无缝转移到手机上。

### 第四步：开始翻译

1. **找小说**:
   - 复制 **P站** 或 **K站** 的小说链接。
2. **开始任务**:
   - 将链接粘贴到 Web 界面的输入框中。
   - 点击 **"Start Task"**。
3. **阅读**:
   - 系统会立即开始提取和翻译。
   - 翻译好的段落和**插图**会实时显示出来。

## ⚙️ 配置说明

编辑 `config.py` 可以自定义：
- **TRANSLATION_CONFIG**: 调整 `temperature`, `top_p` 等生成参数。
- **PARAGRAPH_LIMITS**: 调整段落合并的最小/最大字符数。

## ❓ 常见问题

- **二维码扫不出来？** 
  - 检查手机和电脑是否在同一网络。
  - 检查 Windows 防火墙是否允许了 Python/端口 5000。
  - 尝试在 Landing 页面的下拉框选择其他 IP 地址。

- **翻译卡住不动？**
  - 检查 `llama-server.exe` 终端是否有报错或卡死。
  - 确保显存足够，没有爆显存。

- **Landing 页面显示 "Access Denied"？**
  - 为了安全，Landing 页面 (显示二维码和配置的页面) 仅允许本机 (`localhost`) 访问。

## 🔒 安全说明

- **凭据安全**: `app_secrets.py` 文件默认被 git 忽略，请勿将含有真实 Cookie 的文件上传到公开仓库。
- **局域网访问**: 服务设计为局域网内部使用，请勿直接暴露在公网环境下。
