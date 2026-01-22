# Novel Translator Service

[中文文档 (Chinese README)](README_CN.md)

A local, high-quality novel translation service powered by **Sakura-32B** (via external llama-server) and optimized for **AMD AI Max 395**.

## Features

- **High-Quality Translation**: Uses Sakura-32B model specifically fine-tuned for Japanese-to-Chinese novel translation.
- **Hardware Acceleration**: Fully optimized for AMD ROCm via external `llama-server.exe` (also supports NVIDIA/macOS).
- **Multi-Site Support**: 
  - **P-site**: Extracts novels directly from URLs.
  - **K-site**: Supports importing content from K-site archives.
- **Rich Content**: 
  - **Illustration Support**: Automatically fetches and displays novel illustrations alongside text.
  - **Image Proxy**: Built-in proxy to bypass hotlink protections.
- **Smart Processing**:
  - **Dual Queues**: Separate parallel queues for extraction and translation.
  - **Intelligent Batching**: Merges short paragraphs and splits long ones for optimal context window usage.
  - **Context-Aware**: Maintains context coherence across translation chunks.
- **Mobile-First Experience**:
  - **Secure Access**: QR code authentication ensures only local users can access.
  - **Web Configuration**: Configure cookies and settings directly from the browser.
  - **Reading History**: Automatically remembers reading position on your phone.
  - **Responsive UI**: Designed for comfortable reading on mobile devices.
- **System Integration**:
  - **Sleep Prevention**: Keeps Windows awake during long translation tasks.
  - **Auto-Browser**: Automatically opens the reading interface on launch.

## Prerequisites

### 1. Hardware
- **GPU**: 
  - **AMD**: ROCm supported (AMD AI Max 395, MI300, Radeon 7000 series)
  - **NVIDIA**: RTX 3090/4090 (24GB+ VRAM recommended for 32B model)
  - **Apple Silicon**: M1/M2/M3 Max or Ultra (Unified Memory 64GB+)
- **RAM/VRAM**: 
  - For **32B Model (Q4_K_M)**: Requires ~20GB+ VRAM/RAM.
  - For **72B Model**: Requires ~48GB+ VRAM/RAM.
- **OS**: Windows, Linux, or macOS

### 2. Software
- Python 3.10+
- **llama-server** (from [llama.cpp releases](https://github.com/ggerganov/llama.cpp/releases)):
  - **AMD**: Download `llama-bxxxx-bin-win-rocm-x64.zip`
  - **NVIDIA**: Download `llama-bxxxx-bin-win-cuda-cuXX.x-x64.zip`
  - **macOS**: Use `brew install llama.cpp` or compile from source.
- Playwright (for web extraction)

### 3. Model
- Download **Sakura-32B-Qwen2.5beta-v1.0-Q4_K_M.gguf** (approx. 20GB)
- Place it in a known directory (e.g., `D:\Models\`)

## Installation

1. **Install Python Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Install Playwright Browsers**:
   ```bash
   playwright install chromium
   ```

## Usage Guide

### Step 1: Start the LLM Server (Backend)

Launch `llama-server` based on your hardware. Ensure it runs on **port 5001**.

#### Option A: AMD GPU (ROCm)
```powershell
./llama-server.exe -m "D:\Models\sakura-32b.gguf" -c 8192 -ngl 99 --host 0.0.0.0 --port 5001
```

#### Option B: NVIDIA GPU (CUDA)
Ensure you have CUDA drivers installed.
```powershell
./llama-server.exe -m "D:\Models\sakura-32b.gguf" -c 8192 -ngl 99 --host 0.0.0.0 --port 5001
```

#### Option C: Apple Silicon (macOS)
```bash
llama-server -m "/path/to/sakura-32b.gguf" -c 8192 -ngl 99 --host 0.0.0.0 --port 5001
```

* **-c 8192**: Context window size.
* **-ngl 99**: Offload all layers to GPU (crucial for speed).
* **--port 5001**: The specific port required by this translator service.

### Step 2: Start the Translation Service (Frontend & Logic)

Open a new terminal window in this project's directory:

```powershell
# Run the startup script (handles signal cleanup properly)
start_windows.bat

# OR use python directly with optional arguments
python run.py --llm-port 5001
```

**Command Line Arguments:**
- `--llm-port <port>`: Specify the port of the running `llama-server` (default: 5001).
- `--port <port>`: Specify the web server port (default: 5000).
- `--headless`: Don't automatically open the browser on start.

### Step 3: Connect & Configure

1. The service will automatically open `http://localhost:5000` in your browser.
2. **P-site Configuration**:
   - If you need to access age-restricted content or avoid rate limits on P-site, follow the on-screen guide to enter your `PHPSESSID`.
   - The configuration is saved securely to `app_secrets.py` (which is ignored by git).
3. **Mobile Connect**:
   - Scan the QR code with your phone to transfer the session to your mobile device for comfortable reading.

### Step 4: Translate a Novel

1. **Find a Novel**:
   - Copy the URL of a novel from **P-site** or **K-site**.
2. **Start Translation**:
   - Paste the URL into the input box on the Web UI.
   - Tap **"Start Task"**.
3. **Read**:
   - The extraction and translation will start immediately.
   - Paragraphs and illustrations will appear in real-time.

## Configuration

Edit `config.py` to customize:
- **TRANSLATION_CONFIG**: Adjust `temperature`, `top_p` for translation style.
- **PARAGRAPH_LIMITS**: Tune `MIN_CHARS` and `MAX_CHARS` for batching performance.

## Troubleshooting

- **QR Code not working?** 
  - Ensure phone and PC are on the same network.
  - Check firewall settings (allow port 5000).
  - Try selecting a different IP address from the dropdown on the landing page.

- **Translation stuck?**
  - Check if `llama-server.exe` is still running and responding.
  - Look for error messages in the server terminal.

- **"Access Denied" on landing page?**
  - The landing page is only accessible from `localhost` (the host machine) for security.

