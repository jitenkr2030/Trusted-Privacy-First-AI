#!/usr/bin/env python3
"""
TrustAI Python SDK
Client library for the TrustAI privacy-first AI platform
"""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

setup(
    name="trustai-sdk",
    version="1.0.0",
    author="TrustAI Platform Team",
    author_email="platform@trustai.ai",
    description="Privacy-First AI Platform SDK for Python",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/trustai/platform",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
        "Topic :: Software Development :: Libraries :: Python Modules",
    ],
    python_requires=">=3.9",
    install_requires=requirements,
    extras_require={
        "dev": [
            "pytest>=7.0",
            "pytest-cov>=4.0",
            "black>=22.0",
            "flake8>=5.0",
            "mypy>=1.0",
            "pre-commit>=2.20",
        ],
        "fhe": [
            "tenseal>=0.3.0",
            "numpy>=1.21.0",
            "scipy>=1.9.0",
        ],
        "ml": [
            "torch>=1.12.0",
            "tensorflow>=2.10.0",
            "scikit-learn>=1.1.0",
            "pandas>=1.4.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "trustai-cli=trustai.cli:main",
        ],
    },
    include_package_data=True,
    zip_safe=False,
)
