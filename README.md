# 🚀 Private RAG Desktop Client

**A fully offline, privacy-focused desktop application for chatting with your documents using local LLMs.**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/GUI-PyQt6-green.svg)](https://www.riverbankcomputing.com/software/pyqt/)
[![Ollama](https://img.shields.io/badge/LLM-Ollama-black.svg)](https://ollama.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

🇷🇺 **[Read in Russian (README.ru.md)](README.ru.md)**

## 📖 Overview

**Private RAG Desktop Client** is a local-first AI assistant that lets you query your documents (PDF, DOCX, TXT) without sending any data to the cloud. It uses **Ollama** for local LLM inference, **ChromaDB** for vector storage, and **PyQt6** for a responsive, modern desktop interface.

Perfect for lawyers, researchers, or anyone who needs to extract answers from sensitive documents while keeping everything **100% offline**.

## 📸 Screenshots

![Private RAG Desktop Client - Chat Interface](https://github.com/user-attachments/assets/3e0ee53d-b710-471e-81f8-5505f573fba4)
*Private RAG Desktop Client - Main Interface (Dark Theme) showing clickable sources with distance metrics.*

## ✨ Features

- 🔒 **100% Offline & Private**: No data leaves your machine. No API keys required.
- 📂 **Multi-format Support**: Parse `.pdf`, `.docx`, and `.txt` files.
- 📌 **Source Citations & Highlighting**: Every answer includes clickable sources with distance metrics. Click a citation to instantly highlight the document it came from in the file list.
- 🗑️ **Document Management**: Easily delete documents from the knowledge base (single or batch delete). The app auto-loads existing files from the database on startup.
- 🤖 **Dynamic Model Support**: Auto-detects all models currently installed in your Ollama environment.
- ⚡ **Streaming Responses**: See the answer appear word-by-word, just like ChatGPT.
- 🌍 **Full Localization**: English and Russian interfaces included. Switch languages on the fly.
- 🎨 **Dark & Light Themes**: Switch instantly without restarting.
- 🛡️ **Robust Error Handling**: Gracefully handles scanned PDFs, missing models, and Ollama disconnection.

## 🛠️ Tech Stack

- **Language**: Python 3.10+
- **GUI**: PyQt6
- **Local LLM Engine**: Ollama
- **Vector Database**: ChromaDB
- **Text Splitting**: LangChain
- **PDF Parsing**: PyMuPDF
- **Build Tool**: PyInstaller

## 🚀 Getting Started

### Prerequisites
- Windows 10/11 (64-bit)
- [Ollama](https://ollama.com/) installed and running.

### 1. Install Ollama (PowerShell)
Open PowerShell and run:
```powershell
irm https://ollama.com/install.ps1 | iex
```
*(Or download the installer manually from [ollama.com/download](https://ollama.com/download).)*

### 2. Download Models (Choose based on your hardware)

You need one **Chat Model** and one **Embedding Model** (required for indexing).

**Required Embedding Model (for all tiers):**
*   `nomic-embed-text` — **Disk:** ~274 MB | **VRAM:** 0 GB (runs on CPU)
```powershell
ollama pull nomic-embed-text
```

**Choose ONE Chat Model based on your PC specs:**

| Tier | Model | Best For | Disk Space | VRAM Required | RAM (if no GPU) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 🟢 **Light** | `phi3` | Weak PCs, fast answers | ~2.3 GB | 4 GB | 8 GB |
| 🟡 **Balanced** | `mistral` / `llama3` | Everyday use, good logic | ~4.1 – 4.7 GB | 6-8 GB | 16 GB |
| 🔴 **Advanced** | `qwen2.5:7b` | Best for Russian language, complex queries | ~4.7 GB | 8+ GB | 16+ GB |

*Example commands (pick one):*
```powershell
# For weak PCs
ollama pull phi3

# For mid-range PCs (Recommended)
ollama pull llama3

# For best Russian language support
ollama pull qwen2.5:7b
```

### 3. Run the Application

- **Option A (Ready-to-use)**: Download the `.zip` from the [Releases](../../releases) page, extract it, and run `RAG_Desktop_Client.exe`.
- **Option B (From Source)**:
  ```bash
  git clone https://github.com/mountspir-coder/private-rag-desktop-client.git
  cd private-rag-desktop-client
  python -m venv .venv
  .\.venv\Scripts\activate
  pip install -r requirements.txt
  python main.py
  ```

## 📁 Project Structure

```text
rag_desktop_client/
├── core/                  # RAG engine, Ollama client, ChromaDB
├── parsers/               # PDF, DOCX, TXT extractors
├── ui/                    # PyQt6 interface, themes, workers, i18n
├── main.py                # Entry point
├── requirements.txt
└── README.md
```

## 📄 License
This project is licensed under the MIT License.
