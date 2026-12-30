# Installation and Setup

<cite>
**Referenced Files in This Document**
- [download_csj.py](file://download_csj.py)
- [requirements.txt](file://requirements.txt)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Prerequisites](#prerequisites)
3. [Installation Steps](#installation-steps)
4. [Verification](#verification)
5. [Environment Setup](#environment-setup)
6. [Troubleshooting Guide](#troubleshooting-guide)
7. [Alternative Installation Methods](#alternative-installation-methods)
8. [Conclusion](#conclusion)

## Introduction

The CSJ PDF Downloader is a Python script that automatically downloads PDF decisions from the Penal Section of the Supreme Court of Justice of the Republic of Moldova. The tool enumerates internal document IDs, retrieves PDF files, extracts dossier numbers from the PDF content, and saves them with meaningful filenames. It supports parallel downloads, progress tracking through a manifest file, and resumption capabilities for interrupted runs.

This installation guide provides comprehensive instructions for setting up the CSJ PDF Downloader on your system, including all necessary prerequisites, step-by-step installation procedures, verification steps, and troubleshooting guidance for common issues.

## Prerequisites

Before installing the CSJ PDF Downloader, ensure your system meets the following requirements:

### System Requirements

- **Python Version**: Python 3.x (specifically Python 3.6 or higher)
- **Operating System**: Windows, macOS, or Linux
- **Internet Connection**: Required for downloading PDF documents
- **Disk Space**: Sufficient space for storing downloaded PDF files

### Required Dependencies

The application requires two main Python packages:

| Package | Minimum Version | Purpose |
|---------|----------------|---------|
| `requests` | >= 2.28 | HTTP client for downloading PDF files |
| `PyMuPDF` | >= 1.23 | PDF processing library for extracting text and metadata |

### System Compatibility

The CSJ PDF Downloader is designed to work across multiple operating systems:

- **Windows**: Fully supported with proper path handling
- **macOS**: Native support for PDF processing
- **Linux**: Compatible with standard Linux distributions

**Section sources**
- [download_csj.py:1-40](file://download_csj.py#L1-L40)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

## Installation Steps

Follow these step-by-step instructions to install the CSJ PDF Downloader:

### Step 1: Verify Python Installation

First, verify that Python 3.x is installed on your system:

```bash
python --version
```

You should see output similar to `Python 3.x.x`. If Python is not installed, download it from the official Python website.

### Step 2: Navigate to Project Directory

Navigate to the directory where you've extracted or cloned the CSJ PDF Downloader:

```bash
cd 
```

### Step 3: Install Dependencies Using pip

Install the required dependencies using pip:

```bash
pip install -r requirements.txt
```

This will install both `requests>=2.28` and `PyMuPDF>=1.23` as specified in the requirements file.

### Step 4: Verify Dependency Installation

Confirm that all dependencies were installed correctly:

```bash
pip list | grep -E "requests|PyMuPDF"
```

On Windows, use:

```bash
pip list | findstr /i "requests pymupdf"
```

### Step 5: Test Basic Functionality

Run a quick test to ensure the script can import its dependencies:

```bash
python download_csj.py --help
```

If the help message displays correctly, the installation was successful.

**Section sources**
- [download_csj.py:48-59](file://download_csj.py#L48-L59)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

## Verification

After completing the installation, perform these verification steps to ensure everything is working correctly:

### Dependency Verification

Test that both required packages are properly installed and importable:

```bash
python -c "import requests; print('requests version:', requests.__version__)"
python -c "import pymupdf; print('PyMuPDF version:', pymupdf.__version__)"
```

### Script Validation

Verify the main script can be executed without errors:

```bash
python download_csj.py --help
```

Expected output should show the command-line interface with all available options.

### Network Connectivity Test

Test network connectivity to the target server:

```bash
python -c "import requests; r = requests.get('http://jurisprudenta.csj.md', timeout=10); print('Status:', r.status_code)"
```

A status code of 200 indicates successful connection.

### Output Directory Creation

Create a test output directory to verify write permissions:

```bash
mkdir test_pdfs
python -c "import os; os.makedirs('test_pdfs', exist_ok=True); print('Directory created successfully')"
```

**Section sources**
- [download_csj.py:185-201](file://download_csj.py#L185-L201)
- [download_csj.py:203-213](file://download_csj.py#L203-L213)

## Environment Setup

### Virtual Environment Setup (Recommended)

Using a virtual environment isolates the CSJ PDF Downloader dependencies from other Python projects:

#### Creating a Virtual Environment

```bash
# Create virtual environment
python -m venv csj_env

# Activate virtual environment
# On Windows:
csj_env\Scripts\activate
# On macOS/Linux:
source csj_env/bin/activate
```

#### Installing Dependencies in Virtual Environment

```bash
# Activate the virtual environment first, then:
pip install -r requirements.txt
```

#### Deactivating Virtual Environment

```bash
deactivate
```

### Alternative Environment Managers

#### Using Conda

```bash
# Create conda environment
conda create -n csj_env python=3.9
conda activate csj_env

# Install dependencies
pip install -r requirements.txt
```

#### Using Poetry

```bash
# Initialize poetry project
poetry init
poetry add requests>=2.28
poetry add PyMuPDF>=1.23
```

### Environment Variables

While the CSJ PDF Downloader doesn't require specific environment variables, you can configure system-wide settings:

```bash
# Set proxy if needed
export HTTP_PROXY=http://your-proxy:port
export HTTPS_PROXY=http://your-proxy:port

# Set custom user agent if required
export CSJ_USER_AGENT="Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
```

### File Permissions

Ensure you have write permissions to the output directory:

```bash
# Check current directory permissions
ls -la

# Create output directory with proper permissions
mkdir pdfs
chmod 755 pdfs
```

**Section sources**
- [download_csj.py:189-200](file://download_csj.py#L189-L200)
- [download_csj.py:203-213](file://download_csj.py#L203-L213)

## Troubleshooting Guide

### Common Installation Issues

#### Python Version Conflicts

**Problem**: `Python 3.x is required but different version found`

**Solution**: 
```bash
# Check Python version
python --version

# Use specific Python version
python3.9 -m pip install -r requirements.txt
```

#### Permission Errors During Installation

**Problem**: `Permission denied while trying to add users to group`

**Solution**:
```bash
# Use user-level installation
pip install --user -r requirements.txt

# Or use virtual environment (recommended)
python -m venv env && source env/bin/activate
pip install -r requirements.txt
```

#### Dependency Resolution Conflicts

**Problem**: `ERROR: Could not find a version that satisfies the requirement`

**Solution**:
```bash
# Upgrade pip first
python -m pip install --upgrade pip

# Clear pip cache
pip cache purge

# Try installing with specific versions
pip install requests==2.28.0
pip install PyMuPDF==1.23.0
```

#### PyMuPDF Installation Issues

**Problem**: `Failed building wheel for PyMuPDF`

**Solution**:
```bash
# Install build dependencies
sudo apt-get install python3-dev libpoppler-cpp-dev pkg-config

# Then install PyMuPDF
pip install PyMuPDF
```

### Runtime Issues

#### Import Errors

**Problem**: `ModuleNotFoundError: No module named 'pymupdf'`

**Solution**:
```bash
# Check if package is installed
pip list | grep pymupdf

# Reinstall if missing
pip install PyMuPDF
```

#### Network Connection Problems

**Problem**: `ConnectionError: HTTPConnectionPool`

**Solution**:
```bash
# Test network connectivity
ping jurisprudenta.csj.md

# Configure proxy if needed
export HTTP_PROXY=http://proxy:port
export HTTPS_PROXY=http://proxy:port
```

#### Disk Space Issues

**Problem**: `No space left on device`

**Solution**:
```bash
# Check disk usage
df -h

# Clean up temporary files
rm -rf pdfs/*.part
```

### Performance Optimization

#### Memory Usage

For large batch downloads, monitor memory usage:

```bash
# Monitor memory during execution
top -p $(pgrep -f download_csj.py)

# Adjust worker count based on system resources
python download_csj.py --workers 2 --delay 0.5
```

#### Network Throttling

Control download speed to avoid overwhelming the server:

```bash
# Increase delay between requests
python download_csj.py --delay 1.0

# Reduce concurrent workers
python download_csj.py --workers 1
```

**Section sources**
- [download_csj.py:48-59](file://download_csj.py#L48-L59)
- [download_csj.py:143-147](file://download_csj.py#L143-L147)
- [download_csj.py:248-250](file://download_csj.py#L248-L250)

## Alternative Installation Methods

### Manual Installation Without requirements.txt

If you prefer manual control over dependency versions:

```bash
# Install individual packages
pip install requests>=2.28
pip install PyMuPDF>=1.23

# Verify installations
python -c "import requests; import pymupdf; print('All dependencies installed')"
```

### Docker Installation

Create a Docker container for isolated deployment:

```dockerfile
FROM python:3.9-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY download_csj.py .
CMD ["python", "download_csj.py"]
```

Build and run:

```bash
docker build -t csj-downloader .
docker run -v $(pwd)/pdfs:/app/pdfs csj-downloader
```

### System-Wide Installation

For system-wide availability:

```bash
# Install globally (requires admin privileges)
sudo pip install -r requirements.txt

# Create symlinks for easy access
sudo ln -s /usr/local/bin/download_csj.py /usr/local/bin/csj
```

### Development Installation

For developers who want to modify the code:

```bash
# Clone repository
git clone https://github.com/your-repo/csj-download-pdf.git
cd csj-download-pdf

# Install in development mode
pip install -e .

# Install development dependencies
pip install pytest black flake8
```

### Portable Installation

Create a portable version that includes all dependencies:

```bash
# Install dependencies locally
pip install --target=./libs -r requirements.txt

# Create standalone executable
pip install pyinstaller
pyinstaller --onefile download_csj.py

# Run the executable
./dist/download_csj
```

### Cloud Deployment

Deploy to cloud platforms:

#### AWS Lambda

```bash
# Create deployment package
zip -r deployment.zip download_csj.py libs/

# Upload to AWS Lambda
aws lambda create-function \
    --function-name csj-downloader \
    --runtime python3.9 \
    --handler download_csj.main \
    --zip-file fileb://deployment.zip
```

#### Google Cloud Functions

```bash
# Create function configuration
gcloud functions deploy csj_downloader \
    --runtime python39 \
    --trigger-http \
    --allow-unauthenticated
```

**Section sources**
- [download_csj.py:1-40](file://download_csj.py#L1-L40)
- [requirements.txt:1-3](file://requirements.txt#L1-L3)

## Conclusion

The CSJ PDF Downloader provides a robust solution for automated PDF document retrieval from the Moldovan Supreme Court's penal section database. By following this installation guide, you should have a fully functional setup that can handle batch downloads, resume interrupted operations, and maintain detailed progress tracking.

Key benefits of the installation approach include:

- **Cross-platform compatibility** across Windows, macOS, and Linux
- **Flexible dependency management** through pip and virtual environments
- **Comprehensive error handling** for network and file system operations
- **Scalable architecture** supporting parallel downloads and configurable performance parameters

For optimal results, always use virtual environments to isolate dependencies, monitor system resources during large batch operations, and configure appropriate delays to respect server rate limits. The troubleshooting section addresses most common issues, ensuring smooth operation across different system configurations.

Remember to regularly update your dependencies to benefit from security patches and performance improvements, and consult the script's built-in help system for advanced usage options and configuration parameters.