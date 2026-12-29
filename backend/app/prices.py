"""Deterministic price queries; only published and approved records are public."""
from datetime import date
from decimal import Decimal
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import FuelPrice, FuelType, PricePeriod, Publication, Town

def price_query():
    return select(FuelPrice, Town, FuelType, PricePeriod, Publication).join(
        Town, Town.town_id == FuelPrice.town_id
    ).join(FuelType, FuelType.fuel_type_id == FuelPrice.fuel_type_id
    ).join(PricePeriod, PricePeriod.period_id == FuelPrice.period_id
    ).join(Publication, Publication.publication_id == FuelPrice.publication_id)


def public_filters():
    return (FuelPrice.verification_status == "approved", Publication.review_status == "published")


def resolve_fuel(session: Session, value: str | None):
    if not value or not value.strip():
        return None
    v = value.strip().lower()
    return session.scalar(select(FuelType).where(
        func.lower(FuelType.fuel_code) == v
        if v in {"pms", "ago", "ik"}
        else func.lower(FuelType.fuel_name).contains(v)
    ))



def town_filter(session: Session, value: str):
    town = session.scalar(
        select(Town).where(Town.town_name == value)
    )
    return Town.town_id == town.town_id if town else false()

def serialize_price(row) -> dict:
    price, town, fuel, period, publication = row
    return {
        "town": town.town_name,
        "fuel_code": fuel.fuel_code,
        "fuel": fuel.fuel_name,
        "price": Decimal(str(price.price_per_litre)),
        "currency": price.currency,
        "unit": price.unit,
        "effective_date": period.effective_from.isoformat(),
        "expiry_date": period.effective_to.isoformat(),
        "source_file": publication.source_path or publication.title,
        "source_url": publication.source_url,
        "publication_date": publication.publication_date.isoformat() if publication.publication_date else None,
        "publication_id": publication.publication_id,
        "verification_status": price.verification_status,
    }


def current_prices(session: Session, town: str | None = None, fuel: str | None = None, as_of: date | None = None):
    as_of = as_of or date.today()
    query = price_query().where(*public_filters(), PricePeriod.effective_from <= as_of, PricePeriod.effective_to >= as_of,
                                Town.is_active.is_(True), FuelType.is_active.is_(True))
    if town:
        query = query.where(town_filter(session, town))
    ft = resolve_fuel(session, fuel)
    if fuel and ft is None:
        return {"period": None, "prices": []}
    if ft:
        query = query.where(FuelPrice.fuel_type_id == ft.fuel_type_id)
    query = query.order_by(PricePeriod.effective_from.desc(), Publication.retrieved_at.desc(), Publication.version.desc(), Town.town_name)
    rows = session.execute(query).all()
    seen, result = set(), []
    for row in rows:
        identity = (row[1].town_id, row[2].fuel_type_id, row[3].period_id)
        if identity not in seen:
            seen.add(identity)
            result.append(serialize_price(row))
    period = None if not result else {"effective_date": result[0]["effective_date"], "expiry_date": result[0]["expiry_date"]}
    return {"period": period, "prices": result}


def historical_prices(session: Session, town: str, fuel: str, start: date | None = None, end: date | None = None):
    ft = resolve_fuel(session, fuel)
    if ft is None:
        return []
    query = price_query().where(*public_filters(), town_filter(session, town),
                                FuelPrice.fuel_type_id == ft.fuel_type_id)
    if start:
        query = query.where(PricePeriod.effective_to >= start)
    if end:
        query = query.where(PricePeriod.effective_from <= end)
    rows = session.execute(query.order_by(PricePeriod.effective_from, Publication.retrieved_at.desc(), Publication.version.desc())).all()
    seen, result = set(), []
    for row in rows:
        if row[3].period_id not in seen:
            seen.add(row[3].period_id)
            result.append(serialize_price(row))
    return result


def compare_prices(session: Session, town1: str, town2: str, fuel: str, as_of: date | None = None):
    result1 = current_prices(session, town1, fuel, as_of)["prices"]
    result2 = current_prices(session, town2, fuel, as_of)["prices"]
    first = result1[0] if result1 else None
    second = result2[0] if result2 else None
    return {"town1": first, "town2": second,
            "difference": round(first["price"] - second["price"], 2) if first and second else None}


def lowest_prices(session: Session, fuel: str, as_of: date | None = None, limit: int = 10):
    result = current_prices(session, fuel=fuel, as_of=as_of)["prices"]
    return sorted(result, key=lambda row: (row["price"], row["town"]))[:limit]


def price_movements(session: Session, town: str, fuel: str, as_of: date | None = None):
    rows = historical_prices(session, town, fuel)
    applicable = [r for r in rows if as_of is None or r["effective_date"] <= as_of.isoformat() <= r["expiry_date"]]
    if len(applicable) < 2:
        return {"current": applicable[-1] if applicable else None, "previous": None, "change": None, "percentage_change": None}
    previous, current = applicable[-2], applicable[-1]
    difference = round(current["price"] - previous["price"], 2)
    pct = round(difference * 100 / previous["price"], 2) if previous["price"] else None
    return {"current": current, "previous": previous, "change": difference, "percentage_change": pct}


def fuel_cost(session: Session, town: str, fuel: str, litres: Decimal, as_of: date | None = None):
    if not litres.is_finite() or litres <= 0 or litres > Decimal("1000000"):
        raise ValueError("litres must be greater than 0 and at most 1,000,000")
    prices = current_prices(session, town, fuel, as_of)["prices"]
    if not prices:
        return None
    row = prices[0]
    total = (Decimal(str(row["price"])) * litres).quantize(Decimal("0.01"))
    return {"town": town, "fuel": row["fuel"], "litres": float(litres), "price_per_litre": row["price"],
            "total_cost": float(total), "currency": row["currency"], "effective_date": row["effective_date"],
            "expiry_date": row["expiry_date"], "source_file": row["source_file"],
            "source_url": row.get("source_url"), "publication_date": row.get("publication_date"),
            "publication_id": row.get("publication_id")}
