"""Load one supplied EPRA pump-price CSV into PostgreSQL for review."""
import argparse
import csv
import hashlib
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
from app.database import SessionLocal
from app.models import (FuelPrice, FuelType, IngestionLog, IngestionRecordError,
                        PricePeriod, Publication, Town, ValidationLog)

ROOT = Path(__file__).resolve().parents[2]
FUEL_COLUMNS = {"Super (PMS)": "PMS", "Diesel (AGO)": "AGO", "Kerosene (IK)": "IK"}
FUEL_NAMES = {"PMS": "Super Petrol", "AGO": "Diesel", "IK": "Kerosene"}


def parse_date(value: str):
    value = value.strip()
    for date_format in ("%d %B, %Y", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue
    raise ValueError("Date must use DD Month, YYYY, DD-MM-YYYY or DD/MM/YYYY.")





def import_csv(path: Path, ingestion_id: int | None = None,
               source_root: Path | None = None, source_path: str | None = None) -> dict:
    path = path.resolve()
    if not path.is_file() or path.suffix.lower() != ".csv":
        raise ValueError("Input must be an existing CSV file.")
    data_root = (source_root or ROOT / "data").resolve()
    if not path.is_relative_to(data_root):
        raise ValueError("Price imports are restricted to the configured source directory.")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    rel_path = source_path or path.relative_to(ROOT).as_posix()
    with SessionLocal() as session:
        if ingestion_id is None:
            log = IngestionLog(source_type="local_csv", source_uri=rel_path, status="running")
            session.add(log)
            session.commit()
        else:
            log = session.get(IngestionLog, ingestion_id)
            if log is None:
                raise ValueError("The ingestion log was not found.")
            log.status = "running"
            log.error_message = None
            session.commit()
        try:
            previous = session.scalar(select(Publication).where(Publication.document_hash == digest))
            if previous:
                log.status = "duplicate"
                log.records_processed = 0
                log.completed_at = datetime.now(timezone.utc)
                session.commit()
                return {"status": "duplicate", "ingestion_id": log.ingestion_id,
                        "publication_id": previous.publication_id, "inserted": 0, "rejected": 0}
            predecessor = session.scalar(select(Publication).where(
                Publication.source_path == rel_path,
                Publication.publication_type == "pump_price_schedule",
            ).order_by(Publication.version.desc()).limit(1))

            fuel_rows = list(session.scalars(select(FuelType)))
            known_fuels = {fuel.fuel_code: fuel for fuel in fuel_rows}
            for code, name in FUEL_NAMES.items():
                if code not in known_fuels:
                    fuel = FuelType(fuel_code=code, fuel_name=name)
                    session.add(fuel)
                    known_fuels[code] = fuel
            session.flush()

            publication = Publication(
                title=path.stem,
                source_path=rel_path,
                publication_type="pump_price_schedule",
                publication_date=None,
                document_hash=digest,
                version=(predecessor.version + 1) if predecessor else 1,
                supersedes_publication_id=predecessor.publication_id if predecessor else None,
                review_status="extracted",
            )
            session.add(publication)
            session.flush()

            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                required = {"From", "To", "Town", *FUEL_COLUMNS}
                if not reader.fieldnames or not required.issubset(reader.fieldnames):
                    raise ValueError(f"CSV is missing required columns: {', '.join(sorted(required))}")
                raw_rows = list(reader)

            valid = []
            rejected = []
            seen = set()
            period_key = None
            for row_number, row in enumerate(raw_rows, start=2):
                try:
                    town_name = row.get("Town") or ""
                    if not town_name.strip():
                         raise ValueError("town is blank")
                    if len(town_name) > 150:
                        raise ValueError("town name exceeds 150 characters")
                    effective_from = parse_date(row["From"])
                    effective_to = parse_date(row["To"])
                    if effective_to < effective_from:
                        raise ValueError("expiry date precedes effective date")
                    if period_key is None:
                        period_key = (effective_from, effective_to)
                    if (effective_from, effective_to) != period_key:
                        raise ValueError("pricing period differs from the publication period")
                    town = session.scalar(
                         select(Town).where(Town.town_name == town_name)
                         )
                    if town is None:
                        town = Town(
                            town_name=town_name,
                            county_id=None
                        )
                        session.add(town)
                        session.flush()
                    row_prices = []
                    row_seen = set()
                    for column, code in FUEL_COLUMNS.items():
                        raw_price = (row.get(column) or "").strip()
                        if not raw_price:
                            continue
                        try:
                            price = Decimal(raw_price)
                        except InvalidOperation as exc:
                            raise ValueError(f"{column} is not numeric") from exc
                        if not price.is_finite() or price <= 0 or price != price.quantize(Decimal("0.01")):
                            raise ValueError(f"{column} must be positive with at most two decimals")
                        identity = (town_name, code)
                        if identity in seen or identity in row_seen:
                            raise ValueError(f"duplicate town/fuel record: {town_name} {code}")
                        row_seen.add(identity)
                        row_prices.append((town, known_fuels[code], price, row_number))
                    if not row_prices:
                        raise ValueError("row has no fuel price values")
                    seen.update(row_seen)
                    valid.extend(row_prices)
                except (ValueError, KeyError) as exc:
                    rejected.append((row_number, str(exc), row))

            if period_key is None:
                raise ValueError("CSV contains no rows with a valid pricing period.")
            effective_from, effective_to = period_key
            period = session.scalar(select(PricePeriod).where(
                PricePeriod.effective_from == effective_from,
                PricePeriod.effective_to == effective_to,
            ))
            if period is None:
                period = PricePeriod(effective_from=effective_from, effective_to=effective_to,
                                     publication_date=None, status="pending")
                session.add(period)
                session.flush()

            for town, fuel, price, row_number in valid:
                session.add(FuelPrice(
                    period_id=period.period_id, town_id=town.town_id, fuel_type_id=fuel.fuel_type_id,
                    publication_id=publication.publication_id, price_per_litre=price,
                    verification_status="pending_review", source_locator=f"CSV row {row_number}",
                ))
            publication.review_status = "pending_approval" if valid else "failed"
            session.add(ValidationLog(publication_id=publication.publication_id,
                validation_type="csv_row_validation", validation_result="passed" if not rejected else "warning",
                notes=f"Accepted {len(valid)} price records; rejected {len(rejected)} rows. Source rows are pending human verification."))
            if rejected:
                session.add(ValidationLog(publication_id=publication.publication_id,
                    validation_type="row_rejections", validation_result="warning",
                    notes="; ".join(f"row {n}: {error}" for n, error, _ in rejected[:100])))
                session.add_all([IngestionRecordError(ingestion_id=log.ingestion_id,
                    publication_id=publication.publication_id, source_locator=f"CSV row {n}",
                    raw_record=raw, reason=error) for n, error, raw in rejected])
            log.status = "completed_with_warnings" if rejected else "completed"
            log.records_processed = len(valid)
            log.records_failed = len(rejected)
            log.completed_at = datetime.now(timezone.utc)
            session.commit()
            return {"status": log.status, "ingestion_id": log.ingestion_id,
                    "publication_id": publication.publication_id,
                    "effective_from": effective_from.isoformat(), "effective_to": effective_to.isoformat(),
                    "inserted": len(valid), "rejected": len(rejected),
                    "publication_review_status": publication.review_status}
        except Exception as exc:
            session.rollback()
            failed_log = session.get(IngestionLog, log.ingestion_id)
            failed_log.status = "failed"
            failed_log.error_message = str(exc)
            failed_log.completed_at = datetime.now(timezone.utc)
            session.commit()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", nargs="?", type=Path,
        default=ROOT / "data" / "Pump Prices  Energy and Petroleum Regulatory Authority oct26.csv")
    parser.add_argument("--all", action="store_true", help="Import every pump-price CSV already present in data/.")
    args = parser.parse_args()
    files = sorted((ROOT / "data").glob("Pump Prices*.csv")) if args.all else [args.csv_file]
    failures = 0
    for file in files:
        try:
            result = import_csv(file)
            failures += result["status"] == "failed"
            print({"file": file.name, **result})
        except Exception as exc:
            failures += 1
            print({"file": file.name, "status": "failed", "error": str(exc)[:300]})
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
