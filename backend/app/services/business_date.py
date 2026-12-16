from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def compute_business_date(utc_dt: datetime, timezone_name: str, cutoff: time) -> date:
    """Calcula la fecha de negocio local según la hora de corte de la sucursal."""
    aware_utc = utc_dt.replace(tzinfo=UTC) if utc_dt.tzinfo is None else utc_dt.astimezone(UTC)
    local_dt = aware_utc.astimezone(ZoneInfo(timezone_name))
    if local_dt.timetz().replace(tzinfo=None) < cutoff:
        return local_dt.date() - timedelta(days=1)
    return local_dt.date()
