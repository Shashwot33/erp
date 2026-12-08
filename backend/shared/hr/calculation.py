from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Any

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from shared.finance.services import basis_amount, checked_paisa
from shared.hr.models import AttendanceLog, Contract, LeaveRequest, PayrollRule, SalaryStructure


def rate(value: object) -> int:
    if type(value) is not int or not 0 <= value <= 10000:
        raise ValidationError(_("Configure a rate from 0 to 10,000 basis points."))
    return value


def rule_amount(gross: int, rule: PayrollRule) -> int:
    taxable = min(gross, rule.base_ceiling) if rule.base_ceiling is not None else gross
    if not rule.slabs:
        return basis_amount(taxable, rate(rule.basis_points))
    if not isinstance(rule.slabs, list):
        raise ValidationError(_("Configure payroll slabs as a list."))
    lower = 0
    weighted = 0
    for index, slab in enumerate(rule.slabs):
        if not isinstance(slab, dict):
            raise ValidationError(_("Each payroll slab requires a ceiling and a rate."))
        upper = slab.get("up_to")
        if upper is None:
            if index != len(rule.slabs) - 1:
                raise ValidationError(_("Only the last payroll slab can be open-ended."))
            bound = max(taxable, lower)
        elif type(upper) is int and upper > lower:
            bound = upper
        else:
            raise ValidationError(_("Payroll slab ceilings must increase."))
        weighted += max(0, min(taxable, bound) - lower) * rate(slab.get("basis_points"))
        lower = bound
    if lower < taxable:
        raise ValidationError(_("Payroll slabs do not cover the calculated wage base."))
    return (weighted + 5000) // 10000


def adjusted_gross(
    structure: SalaryStructure,
    month: date,
    amount: int,
) -> tuple[int, dict[str, Any]]:
    policy = structure.attendance_policy
    if not policy:
        return amount, {}
    if not isinstance(policy, dict):
        raise ValidationError(_("Configure a valid attendance policy."))
    weekdays = policy.get("workdays")
    if (
        not isinstance(weekdays, list)
        or not weekdays
        or any(type(value) is not int or not 0 <= value <= 6 for value in weekdays)
    ):
        raise ValidationError(_("Configure weekdays as integers from 0 through 6."))
    grace = policy.get("grace_minutes", 0)
    if type(grace) is not int or not 0 <= grace <= 1440:
        raise ValidationError(_("Configure a valid late grace period."))
    absence_rate = rate(policy.get("absence_basis_points", 0))
    late_rate = rate(policy.get("late_basis_points", 0))
    last = month.replace(day=monthrange(month.year, month.month)[1])
    dated_contracts = list(
        Contract.objects.filter(
            employee_id=structure.employee_id,
            starts_on__lte=last,
            is_void=False,
        ).filter(Q(ends_on__isnull=True) | Q(ends_on__gte=month))
    )
    if not dated_contracts:
        raise ValidationError(_("Configure a contract covering the payroll period."))
    try:
        closed = {date.fromisoformat(value) for value in policy.get("nonworking_dates", [])}
    except (TypeError, ValueError) as exc:
        raise ValidationError(_("Configure nonworking dates as Gregorian ISO dates.")) from exc
    days = [
        day
        for offset in range(last.day)
        if (day := month + timedelta(days=offset)).weekday() in weekdays and day not in closed
    ]
    eligible = [
        day
        for day in days
        if any(
            row.starts_on <= day and (row.ends_on is None or day <= row.ends_on)
            for row in dated_contracts
        )
    ]
    if not eligible:
        raise ValidationError(_("There are no eligible workdays this month."))
    presence: dict[date, tuple[datetime, bool]] = {}
    logs = (
        AttendanceLog.objects.filter(
            employee_id=structure.employee_id,
            recorded_at__date__range=(month, last),
            direction="in",
            is_void=False,
        )
        .select_related("shift")
        .order_by("recorded_at", "id")
    )
    for row in logs:
        arrival = timezone.localtime(row.recorded_at)
        day = arrival.date()
        shift = row.shift
        late = False
        if shift is not None:
            start = datetime.combine(day, shift.starts_at, tzinfo=arrival.tzinfo)
            late = arrival > start + timedelta(minutes=grace)
        presence.setdefault(day, (arrival, late))
    leaves = list(
        LeaveRequest.objects.filter(
            employee_id=structure.employee_id,
            starts_on__lte=last,
            ends_on__gte=month,
            is_void=False,
            workflow__status="approved",
            workflow__is_void=False,
        ).select_related("leave_type")
    )
    absences = late_days = unpaid = 0
    for day in eligible:
        active_leave = next((row for row in leaves if row.starts_on <= day <= row.ends_on), None)
        if active_leave:
            unpaid += int(active_leave.leave_type.unpaid)
        elif day not in presence:
            absences += 1
        else:
            late_days += int(presence[day][1])
    units = len(eligible) * 10000 - unpaid * 10000 - absences * absence_rate - late_days * late_rate
    denominator = len(days) * 10000
    gross = checked_paisa((amount * units + denominator // 2) // denominator)
    return gross, {
        "scheduled_days": len(days),
        "eligible_days": len(eligible),
        "unpaid_days": unpaid,
        "absences": absences,
        "late_days": late_days,
    }
