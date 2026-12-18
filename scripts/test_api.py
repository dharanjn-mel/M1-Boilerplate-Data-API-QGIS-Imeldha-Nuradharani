import os
import requests
from dotenv import load_dotenv

# Membaca file .env dari folder utama proyek
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(PROJECT_DIR, ".env")

load_dotenv(ENV_PATH)

BASE_URL = os.getenv("API_BASE_URL")
API_KEY = os.getenv("API_KEY")

# Memeriksa konfigurasi
if not BASE_URL or not API_KEY:
    raise ValueError("API_BASE_URL atau API_KEY belum diisi di file .env")

# Endpoint pencarian wilayah
url = f"{BASE_URL.rstrip('/')}/wilayah/search"

params = {
    "q": "Yogyakarta",
    "limit": 5
}

headers = {
    "X-API-Key": API_KEY,
    "Accept": "application/json"
}

try:
    response = requests.get(
        url,
        headers=headers,
        params=params,
        timeout=30
    )

    print("HTTP Status:", response.status_code)
    print("URL yang diakses:", response.url)
    print("Data Version:", response.headers.get("X-Data-Version"))
    print("Content-Type:", response.headers.get("Content-Type"))

    try:
        result = response.json()
        print("\nRespons API:")
        print(result)
    except ValueError:
        print("\nRespons bukan JSON:")
        print(repr(response.text[:1000]))

except requests.exceptions.RequestException as error:
    print("Koneksi API gagal:", error)