## 📦 setup.py
from setuptools import setup, find_packages

setup(
    name="bbb-load-balancer",
    version="1.0.0",
    packages=find_packages(),
    install_requires=[
        "Django>=3.2",
        "requests>=2.25",
        "django-redis>=5.0",
    ],
    author="Your Name",
    description="BigBlueButton Server Load Balancer",
    long_description=open("README.md").read(),
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/bbb-load-balancer",
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Framework :: Django",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3.8+",
    ],
)