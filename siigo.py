"""
Script: download_siigo_invoices.py

Requisitos:
    pip install httpx python-dotenv  # dotenv opcional, si quieres cargar .env

Variables de entorno requeridas:
    SIIGO_USERNAME   -> usuario API generado en Siigo
    SIIGO_ACCESS_KEY -> access_key API
    SIIGO_PARTNER_ID -> nombre corto de tu integración
    SIIGO_BASE_URL   -> opcional (por defecto: https://api.siigo.com)
    SIIGO_IS_TEST    -> "true" para ambiente de pruebas (10 req/min),
                        "false" para producción (100 req/min)

Características:
    - Rate limiting automático: 10 req/min (test) o 100 req/min (producción)
    - Exponential backoff: reintentos automáticos con espera creciente (1s, 2s, 4s, 8s, 16s)
    - Manejo robusto de errores 429 (Too Many Requests)
"""

import os
from dotenv import load_dotenv
load_dotenv()
import json
import datetime
import time
from typing import Dict, Any, Generator, List

import httpx


def get_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


SIIGO_USERNAME = get_env("SIIGO_USERNAME")
SIIGO_ACCESS_KEY = get_env("SIIGO_ACCESS_KEY")
SIIGO_PARTNER_ID = get_env("SIIGO_PARTNER_ID")
BASE_URL = os.getenv("SIIGO_BASE_URL", "https://api.siigo.com")

# Rate limiting configuration
IS_TEST_ENVIRONMENT = os.getenv("SIIGO_IS_TEST", "true").lower() == "true"
REQUESTS_PER_MINUTE = 10 if IS_TEST_ENVIRONMENT else 100
REQUEST_INTERVAL = 60.0 / REQUESTS_PER_MINUTE  # seconds between requests


class RateLimiter:
    """
    Rate limiter with exponential backoff for Siigo API.

    - Test environment: 10 requests/minute
    - Production environment: 100 requests/minute
    """

    def __init__(self, requests_per_minute: int):
        self.requests_per_minute = requests_per_minute
        self.min_interval = 60.0 / requests_per_minute
        self.last_request_time = 0.0
        self.request_count = 0

    def wait_if_needed(self):
        """Wait if necessary to respect rate limits."""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time

        if time_since_last < self.min_interval:
            sleep_time = self.min_interval - time_since_last
            time.sleep(sleep_time)

        self.last_request_time = time.time()
        self.request_count += 1

    def exponential_backoff(self, attempt: int, max_attempts: int = 5) -> bool:
        """
        Implement exponential backoff strategy.

        Returns True if should retry, False if max attempts reached.
        """
        if attempt >= max_attempts:
            return False

        # Exponential backoff: 2^attempt seconds (1s, 2s, 4s, 8s, 16s)
        wait_time = min(2 ** attempt, 60)  # Cap at 60 seconds
        print(f"Rate limit hit. Waiting {wait_time}s before retry (attempt {attempt + 1}/{max_attempts})...")
        time.sleep(wait_time)
        return True


# Global rate limiter instance
rate_limiter = RateLimiter(REQUESTS_PER_MINUTE)


def get_access_token() -> str:
    """
    Autenticación contra Siigo:
    POST {BASE_URL}/auth/token
    Body: { "username": "...", "access_key": "..." }
    Headers: Content-Type: application/json, Partner-Id: <...>
    """
    auth_url = f"{BASE_URL}/auth/token"

    payload = {
        "username": SIIGO_USERNAME,
        "access_key": SIIGO_ACCESS_KEY,
    }

    headers = {
        "Content-Type": "application/json",
        "Partner-Id": SIIGO_PARTNER_ID,
    }

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(auth_url, json=payload, headers=headers)
        try:
            resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise RuntimeError(
                f"Error getting Siigo token "
                f"(status={resp.status_code}, body={resp.text})"
            ) from e

    data = resp.json()
    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"No 'access_token' field in Siigo auth response: {data}")

    return token


def iter_invoices(
    access_token: str,
    created_start: str,
    created_end: str,
    page_size: int = 100,
) -> Generator[Dict[str, Any], None, None]:
    """
    Itera sobre todas las facturas dentro del rango de fechas usando paginación.

    GET {BASE_URL}/v1/invoices?created_start=YYYY-MM-DD&created_end=YYYY-MM-DD&page=N&page_size=K

    El response típico de Siigo para listas es algo tipo:
      {
        "results": [ ... ],
        "pagination": { ... }  # puede variar
      }
    Aquí hacemos la lógica mínima: avanzamos mientras len(results) == page_size.
    """
    url = f"{BASE_URL}/v1/invoices"

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Partner-Id": SIIGO_PARTNER_ID,
        "Content-Type": "application/json",
    }

    page = 1

    with httpx.Client(timeout=30.0) as client:
        while True:
            params = {
                "created_start": created_start,
                "created_end": created_end,
                "page": page,
                "page_size": page_size,
            }

            # Rate limiting with exponential backoff
            attempt = 0
            max_attempts = 5
            resp = None

            while attempt < max_attempts:
                try:
                    # Wait before making request to respect rate limits
                    print(f"Fetching invoices page={page}, attempt={attempt + 1}...")
                    rate_limiter.wait_if_needed()

                    resp = client.get(url, headers=headers, params=params)
                    resp.raise_for_status()
                    break  # Success, exit retry loop

                except httpx.HTTPStatusError as e:
                    # Check if it's a rate limit error (429)
                    if e.response.status_code == 429:
                        if not rate_limiter.exponential_backoff(attempt, max_attempts):
                            raise RuntimeError(
                                f"Rate limit exceeded after {max_attempts} attempts on page={page}"
                            ) from e
                        attempt += 1
                    else:
                        # Other HTTP errors, raise immediately
                        raise RuntimeError(
                            f"Error fetching invoices page={page} "
                            f"(status={e.response.status_code}, body={e.response.text})"
                        ) from e

            if resp is None:
                raise RuntimeError(f"Failed to fetch page={page} after {max_attempts} attempts")

            payload = resp.json()

            # Según ejemplos reales de Siigo, las listas vienen en 'results'
            results: List[Dict[str, Any]] = payload.get("results", [])
            if not results:
                break

            for invoice in results:
                yield invoice

            # Estrategia simple de paginación:
            if len(results) < page_size:
                break

            page += 1


def main():
    # 1) Rango de fechas: desde 2025-01-01 hasta HOY
    created_start = "2025-01-01"
    created_end = datetime.date.today().isoformat()

    print(f"Fetching Siigo invoices from {created_start} to {created_end} ...")

    # 2) Token
    token = get_access_token()
    print("Siigo access token acquired.")

    # 3) Descarga con paginación
    invoices: List[Dict[str, Any]] = list(
        iter_invoices(
            access_token=token,
            created_start=created_start,
            created_end=created_end,
            page_size=100,
        )
    )

    print(f"Total invoices downloaded: {len(invoices)}")

    # 4) Guardar en JSON para luego matchear con tu DWH / PowerBI
    output_file = "siigo_invoices_2025.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(invoices, f, ensure_ascii=False, indent=2)

    print(f"Invoices saved to {output_file}")


if __name__ == "__main__":
    main()