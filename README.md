> [!IMPORTANT]
> 本项目已重构为 **Headless (无头) Linux 服务**，并集成了 AI 自动答题（PaddleOCR + LLM）。
> 专为低配置云服务器（如 2vCPU / 2GB 内存的 Debian/宝塔面板）优化。
> 取消了旧版的 PyQt5 图形界面，改为 Web UI 远程管理。

# RainClassroomAssistant (Headless AI 版)

## 介绍

&emsp;&emsp;基于Python的雨课堂线上课划水小助手，现已全面升级为云端无头服务。

&emsp;&emsp;由于部分线上水课会突袭发题，本项目支持在后台静默监听课堂状态。当检测到新题目时，支持 **一键/自动调用 AI (OCR提取 + 大语言模型) 进行答题**。此外，助手还能自动将下载的课堂 PPT 图片合成为 **可搜索文本的双层 PDF (Sandwich PDF)**，方便课后复习。

## 核心功能

- **自动化基础**：自动签到、自动发弹幕、监听课堂状态。
- **Web UI 管理**：轻量级 FastAPI 提供 Web 界面，随时随地在浏览器中预览 PPT、修改配置和手动触发答题。
- **低配服务器优化**：
  - **节省内存**：按需动态加载轻量级 PaddleOCR (CPU版) 与大语言模型客户端，执行完毕立即释放内存，保障在 2GB 内存下稳定运行。
  - **节省流量**：Web UI 预览 PPT 时自动生成 WebP 高压缩缩略图。
- **AI 智能答题**：兼容所有 OpenAI 格式的 API（如 DeepSeek, Moonshot/Kimi）。结合 OCR 技术，可自动解析图片题目并提交答案。
- **高级 PDF 合成**：利用 ReportLab 和 OCR 坐标，将纯图片 PPT 合成为带透明文本层的双层 PDF，文字可自由选中和搜索。
- **安全验证**：Web UI 默认不开启；开启时支持简单的 Passkey 环境变量鉴权，保护你的 API Key 与课件隐私。

## 使用前准备

1. 一台安装了 Python 3 的 Linux 服务器（推荐使用宝塔面板或 Supervisor 管理）。
2. OpenAI 格式的 LLM API Key (如 DeepSeek, Kimi)。

## 环境配置

本项目需要较多图像和 PDF 处理库，请确保系统已安装相应依赖。

```shell
# 1. 克隆代码
git clone https://github.com/your-repo/RainClassroomAssistant.git
cd RainClassroomAssistant

# 2. 安装依赖 (推荐在虚拟环境中安装)
pip install -r requirements.txt
```

## 配置项 (.env)

在项目根目录复制一份环境变量配置文件：
```shell
cp .env.example .env
```
根据你的 AI 接口提供商修改 `.env` 文件：
```ini
LLM_API_KEY=sk-xxxxxx
LLM_API_BASE=https://api.openai.com/v1
LLM_MODEL_NAME=gpt-3.5-turbo
# Web UI 的访问密码
WEBUI_PASSKEY=你的安全密码
```

## 启动程序

### 1. CLI 纯监听模式 (默认)

如果你只需要后台监听课堂、自动签到和弹幕功能：

```shell
python RainClassroomAssistant.py
```

### 2. 启动 Web UI 控制台

启动 FastAPI Web 服务器，允许通过浏览器远程管理、查看幻灯片及调用 AI 答题：

```shell
python RainClassroomAssistant.py --webui --port 8000
```
然后访问 `http://你的服务器IP:8000`。
*(如果你配置了 `WEBUI_PASSKEY`，首次访问需要输入密码登录。)*

## 部署教程 (以 Systemd / 宝塔面板 为例)

为保证助手 24 小时稳定运行，推荐使用 `systemd` 守护进程。项目内置了 `rainclassroom.service` 模板。

1. 修改 `rainclassroom.service`，确认 `WorkingDirectory`（例如 `/www/wwwroot/RainClassroomAssistant`） 和 `User`（如 `www` 或 `root`）。
2. 将服务文件复制到系统目录并启动：

```shell
sudo cp rainclassroom.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable rainclassroom.service
sudo systemctl start rainclassroom.service
```

3. 如果使用宝塔面板 (BT Panel)，你也可以直接在 **Python 项目管理器** 中添加项目：
   - 启动文件选择 `RainClassroomAssistant.py`
   - 运行参数添加 `--webui` (如果需要 Web 界面)
   - 端口填写 `8000`

## 致谢

- 原项目：<https://github.com/TrickyDeath/RainClassroomAssitant> (版权归原作者TrickyDeath所有，本仓库仅供学习交流使用，请勿用于商业用途)
- [FastAPI](https://fastapi.tiangolo.com/)
- [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)
- [ReportLab](https://www.reportlab.com/)
