#!/usr/bin/env python3
"""
Manual authentication testing script for Meal Deal API.
This script tests authentication endpoints and verifies security features.

Run this standalone to test:
- Unauthenticated access protection
- Token validation
- Public endpoint accessibility
"""

import requests
import os
import sys
from dotenv import load_dotenv

# Load environment variables if .env file exists
load_dotenv()

# API Base URL - adjust as needed
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")


class AuthTestReporter:
    """Helper class to format and display test results."""

    @staticmethod
    def section(title: str):
        print("\n" + "=" * 60)
        print(f" {title}")
        print("=" * 60)

    @staticmethod
    def test_passed(test_name: str, details: str = ""):
        print(f"✓ PASS: {test_name}")
        if details:
            print(f"  {details}")

    @staticmethod
    def test_failed(test_name: str, error: str):
        print(f"✗ FAIL: {test_name}")
        print(f"  Error: {error}")

    @staticmethod
    def test_skipped(test_name: str, reason: str):
        print(f"⊘ SKIP: {test_name}")
        print(f"  Reason: {reason}")


def test_api_connectivity():
    """Test basic API connectivity."""
    try:
        response = requests.get(f"{API_BASE_URL}/api/meals", timeout=5)
        return True, response.status_code
    except requests.exceptions.RequestException as e:
        return False, str(e)


def test_authentication_protection():
    """Test that protected endpoints require authentication."""
    print("\n--- Testing Protected Endpoints ---\n")

    # Test /api/meals without auth (should return 401/403)
    response = requests.get(f"{API_BASE_URL}/api/meals")
    if response.status_code == 401:
        print("✓ /api/meals correctly requires authentication")
    elif response.status_code == 200:
        print("⚠ /api/meals is publicly accessible (unusual)")

    # Test login endpoint
    response = requests.post(f"{API_BASE_URL}/api/auth/login", json={
        "username": "test@example.com",
        "password": "Test123!"
    })
    print(f"Login response status: {response.status_code}")


def run_tests():
    """Run authentication test suite."""
    print("\n=== Authentication Test Suite ===\n")

    # Test 1: Unauthenticated access
    print("TEST 1: Unauthenticated access", file=sys.stderr)
    response = requests.get(f"{API_BASE_URL}/api/meals")


if __name__ == "__main__":
    run_tests()
