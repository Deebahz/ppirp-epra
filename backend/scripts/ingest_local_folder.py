"""Process existing local pump-price CSVs and index data-folder documents."""
import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))
load_dotenv(BACKEND / ".env")

from app.pg_rag import index_documents
from scripts.import_sample_prices import import_csv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices-only", action="store_true", help="Import local pump-price CSVs without calling the embedding API.")
    args = parser.parse_args()
    results = []
    for path in sorted((ROOT / "data").glob("Pump Prices*.csv")):
        try:
            results.append({"file": path.name, **import_csv(path)})
        except Exception as exc:
            results.append({"file": path.name, "status": "failed", "error": str(exc)[:300]})
    print({"price_imports": results})
    failed = any(item["status"] == "failed" for item in results)
    if not args.prices_only:
        index_result = index_documents()
        failed = failed or bool(index_result["failed"])
        print({"document_index": index_result})
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
