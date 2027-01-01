import argparse
import os
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from getpass import getpass
import secrets
import sys
from typing import Optional

from cryptography.fernet import Fernet
from sqlalchemy import func

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.audit import add_audit_log
from app.core.memberships import SPORTS_TIMEZONE, add_calendar_month, india_month, utc_now
from app.core.retention import purge_expired_letters
from app.core.registration_files import remove_registration_letter_files, store_registration_letter
from app.core.security import get_password_hash
from app.models.attendance import Attendance
from app.models.facility import Facility
from app.models.holiday import FacilityHoliday
from app.models.registration import Registration
from app.models.security import AuditLog, RefreshToken
from app.models.sport import Sport
from app.models.user import User
from app.schemas.auth import UserCreate


DEMO_FACILITIES = (
    {
        "name": "PlayGov Demo - Vastral Municipal Sports Complex",
        "address": "Vastral, Ahmedabad, Gujarat",
        "contact_number": "079-22891234",
        "capacity": 800,
        "sports": (
            ("Swimming", "Swimming sessions for adults and youth", "06:00", "09:00", "850.00", (0, 1, 2, 3, 4, 5), 80),
            ("Badminton", "Indoor badminton coaching and practice", "17:00", "21:00", "600.00", (0, 1, 2, 3, 4, 5, 6), 48),
            ("Yoga", "Community yoga sessions", "06:30", "08:00", "300.00", (0, 2, 4), 35),
            ("Table Tennis", "Table tennis practice sessions", "16:00", "20:00", "450.00", (1, 2, 3, 4, 5, 6), 24),
        ),
    },
    {
        "name": "PlayGov Demo - Bapunagar Municipal Sports Complex",
        "address": "Bapunagar, Ahmedabad, Gujarat",
        "contact_number": "079-22764567",
        "capacity": 500,
        "sports": (
            ("Athletics", "Track and field training", "06:00", "09:00", "500.00", (0, 1, 2, 3, 4, 5), 120),
            ("Yoga", "Community yoga sessions", "17:00", "19:00", "300.00", (0, 1, 2, 3, 4, 5, 6), 40),
            ("Swimming", "Learn-to-swim and fitness sessions", "07:00", "10:00", "750.00", (0, 1, 2, 3, 4, 5), 60),
            ("Volleyball", "Indoor volleyball practice", "17:00", "21:00", "550.00", (1, 2, 3, 4, 5, 6), 36),
        ),
    },
    {
        "name": "PlayGov Demo - Naroda Municipal Sports Complex",
        "address": "Naroda, Ahmedabad, Gujarat",
        "contact_number": "079-22983456",
        "capacity": 650,
        "sports": (
            ("Athletics", "Track and field training", "06:00", "09:00", "500.00", (0, 1, 2, 3, 4, 5), 100),
            ("Basketball", "Court practice for all levels", "16:00", "20:00", "650.00", (0, 1, 2, 3, 4, 5, 6), 32),
            ("Badminton", "Indoor badminton coaching and practice", "17:00", "21:00", "600.00", (0, 1, 2, 3, 4, 5, 6), 40),
            ("Yoga", "Community yoga sessions", "06:30", "08:00", "300.00", (0, 2, 4, 6), 30),
        ),
    },
)
DEMO_ACCOUNTS = (
    ("demo.manager.vastral@example.com", "Vastral Demo Manager", "complex_manager", 0, False),
    ("demo.manager.vastral.backup@example.com", "Vastral Assistant Manager", "complex_manager", 0, True),
    ("demo.manager.bapunagar@example.com", "Bapunagar Demo Manager", "complex_manager", 1, False),
    ("demo.manager.bapunagar.backup@example.com", "Bapunagar Assistant Manager", "complex_manager", 1, True),
    ("demo.manager.naroda@example.com", "Naroda Demo Manager", "complex_manager", 2, False),
    ("demo.manager.naroda.backup@example.com", "Naroda Assistant Manager", "complex_manager", 2, True),
    ("demo.citizen.pending@example.com", "Demo Citizen Pending", "citizen", None, False),
    ("demo.citizen.unpaid@example.com", "Demo Citizen Unpaid", "citizen", None, False),
    ("demo.citizen.active@example.com", "Demo Citizen Active Member", "citizen", None, False),
    ("demo.citizen.expired@example.com", "Demo Citizen Expired Member", "citizen", None, False),
    ("demo.citizen.rejected@example.com", "Demo Citizen Rejected", "citizen", None, False),
    ("demo.citizen.suspended@example.com", "Demo Citizen Suspended", "citizen", None, False),
    ("demo.citizen.lowattend@example.com", "Demo Citizen Low Attendance", "citizen", None, False),
    ("demo.citizen.naroda@example.com", "Demo Citizen Naroda Member", "citizen", None, False),
    ("demo.citizen.new@example.com", "Demo Citizen New Applicant", "citizen", None, False),
)

DEMO_REGISTRATIONS = (
    ("demo.citizen.pending@example.com", 0, "Swimming", "pending", "unpaid", None, None),
    ("demo.citizen.unpaid@example.com", 0, "Badminton", "approved", "unpaid", None, None),
    ("demo.citizen.active@example.com", 0, "Swimming", "approved", "paid", 20, None),
    ("demo.citizen.active@example.com", 0, "Swimming", "approved", "paid", 52, None),
    ("demo.citizen.expired@example.com", 1, "Yoga", "approved", "paid", 75, None),
    ("demo.citizen.rejected@example.com", 2, "Athletics", "rejected", "unpaid", None, "Certificate is not readable; upload a clear doctor-signed copy"),
    ("demo.citizen.suspended@example.com", 1, "Swimming", "suspended", "paid", 22, "Safety equipment was not returned"),
    ("demo.citizen.lowattend@example.com", 0, "Badminton", "approved", "paid", 18, None),
    ("demo.citizen.naroda@example.com", 2, "Basketball", "approved", "paid", 10, None),
)


def _validated_password(email: str, password: str, full_name: str) -> UserCreate:
    return UserCreate(email=email, password=password, full_name=full_name)


def create_super_admin(email: str, password: Optional[str], full_name: str) -> bool:
    if password is None:
        password = getpass("Password: ")
        confirmation = getpass("Confirm password: ")
        if password != confirmation:
            raise ValueError("The password entries do not match.")
    validated = _validated_password(email, password, full_name)
    with SessionLocal() as db:
        user = db.query(User).filter(func.lower(User.email) == validated.email).one_or_none()
        if user is not None:
            if user.role != "super_admin":
                raise ValueError("That email already belongs to a non-super-admin account.")
            if not user.is_active:
                user.is_active = True
                user.hashed_password = get_password_hash(validated.password)
                user.token_version += 1
                db.query(RefreshToken).filter(
                    RefreshToken.user_id == user.id,
                    RefreshToken.revoked_at.is_(None),
                ).update({RefreshToken.revoked_at: datetime.now(timezone.utc)})
                db.commit()
                return True
            return False
        db.add(User(
            email=validated.email,
            full_name=full_name.strip(),
            hashed_password=get_password_hash(validated.password),
            role="super_admin",
            is_active=True,
        ))
        db.commit()
        return True


def _get_or_create_facilities(db):
    facilities = []
    for data in DEMO_FACILITIES:
        facility = db.query(Facility).filter(Facility.name == data["name"]).one_or_none()
        if facility is None:
            facility = Facility(
                name=data["name"],
                address=data["address"],
                contact_number=data["contact_number"],
                capacity=data["capacity"],
                description="Development-only demonstration facility.",
            )
            db.add(facility)
            db.flush()
        elif not facility.contact_number:
            facility.contact_number = data["contact_number"]
        for name, description, start, end, price, operating_days, capacity in data["sports"]:
            sport = db.query(Sport).filter(
                Sport.facility_id == facility.id,
                Sport.name == name,
            ).one_or_none()
            if sport is None:
                db.add(Sport(
                    facility_id=facility.id,
                    name=name,
                    description=description,
                    monthly_price=Decimal(price),
                    start_time=time.fromisoformat(start),
                    end_time=time.fromisoformat(end),
                    operating_days=list(operating_days),
                    capacity=capacity,
                ))
            else:
                if sport.capacity is None:
                    sport.capacity = capacity
                if sport.operating_days is None:
                    sport.operating_days = list(operating_days)
        facilities.append(facility)
    db.flush()
    return facilities


def _demo_certificate_pdf() -> bytes:
    stream = b"BT /F1 15 Tf 72 720 Td (PLAYGOV DEMO CERTIFICATE - SAMPLE ONLY) Tj ET"
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream",
    )
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, content in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii"))
        pdf.extend(content)
        pdf.extend(b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


def seed_demo(password: Optional[str]) -> tuple[int, Optional[str]]:
    with SessionLocal() as db:
        try:
            existing_users = {
                row.email: row
                for row in db.query(User).filter(
                    User.email.in_([account[0] for account in DEMO_ACCOUNTS])
                ).all()
            }
            password_to_report = None
            missing_users = [account for account in DEMO_ACCOUNTS if account[0] not in existing_users]
            if missing_users and password is None:
                if existing_users:
                    raise ValueError(
                        "Some demo accounts already exist. Set DEMO_PASSWORD to safely add the missing accounts."
                    )
                password = "PlayGovDemo-9" + secrets.token_urlsafe(24)
                password_to_report = password
            if missing_users:
                for email, full_name, _, _, _ in missing_users:
                    _validated_password(email, password, full_name)
            facilities = _get_or_create_facilities(db)
            for email, full_name, role, facility_index, must_change_password in DEMO_ACCOUNTS:
                user = existing_users.get(email)
                facility_id = facilities[facility_index].id if facility_index is not None else None
                if user is None:
                    user = User(
                        email=email,
                        full_name=full_name,
                        hashed_password=get_password_hash(password),
                        role=role,
                        facility_id=facility_id,
                        is_active=True,
                        must_change_password=must_change_password,
                    )
                    db.add(user)
                    db.flush()
                elif user.role != role:
                    raise ValueError(f"Existing demo account {email} has an unexpected role.")
                elif facility_index is not None and user.facility_id != facility_id:
                    user.facility_id = facility_id
                if role == "citizen":
                    account_index = next(i for i, account in enumerate(DEMO_ACCOUNTS) if account[0] == email)
                    user.phone = user.phone or f"987650{account_index:04d}"
                    user.date_of_birth = user.date_of_birth or date(1988 + account_index % 18, 1 + account_index % 12, 10)
                    user.address = user.address or "Ahmedabad, Gujarat"
                    user.emergency_contact_name = user.emergency_contact_name or "Demo Emergency Contact"
                    user.emergency_contact_phone = user.emergency_contact_phone or "9876543210"

            db.flush()
            demo_users = {
                user.email: user
                for user in db.query(User).filter(
                    User.email.in_([account[0] for account in DEMO_ACCOUNTS])
                ).all()
            }
            now = utc_now()
            today_local = now.astimezone(SPORTS_TIMEZONE).date()
            holidays = (
                (today_local - timedelta(days=9), "Demo public holiday", None),
                (today_local, "Demo complex holiday", facilities[2].id),
                (today_local + timedelta(days=7), "Demo maintenance holiday", facilities[1].id),
            )
            for holiday_date, reason, holiday_facility_id in holidays:
                existing_holiday = db.query(FacilityHoliday.id).filter(
                    FacilityHoliday.date == holiday_date,
                    FacilityHoliday.facility_id == holiday_facility_id
                    if holiday_facility_id is not None
                    else FacilityHoliday.facility_id.is_(None),
                ).first()
                if existing_holiday is None:
                    created_by = next(
                        (user.id for user in demo_users.values() if user.role == "complex_manager" and user.facility_id == holiday_facility_id),
                        None,
                    )
                    db.add(FacilityHoliday(
                        date=holiday_date,
                        reason=reason,
                        facility_id=holiday_facility_id,
                        created_by=created_by,
                    ))
            db.flush()

            manager_by_facility = {}
            for user in demo_users.values():
                if user.role == "complex_manager" and user.facility_id is not None:
                    manager_by_facility.setdefault(user.facility_id, user)

            certificate = _demo_certificate_pdf()
            demo_registrations = []
            for (
                email,
                facility_index,
                sport_name,
                registration_status,
                payment_status,
                paid_days_ago,
                reason,
            ) in DEMO_REGISTRATIONS:
                user = demo_users[email]
                facility = facilities[facility_index]
                sport = db.query(Sport).filter(
                    Sport.facility_id == facility.id,
                    Sport.name == sport_name,
                ).one()
                paid_at = now - timedelta(days=paid_days_ago) if paid_days_ago is not None else None
                membership_month = india_month(paid_at or now)
                registration = db.query(Registration).filter(
                    Registration.user_id == user.id,
                    Registration.facility_id == facility.id,
                    Registration.sport_id == sport.id,
                    Registration.registration_month == membership_month,
                ).one_or_none()
                if registration is None:
                    registration = Registration(
                        user_id=user.id,
                        facility_id=facility.id,
                        sport_id=sport.id,
                        doctor_letter_path=store_registration_letter(".pdf", certificate, "application/pdf"),
                        status=registration_status,
                        rejection_reason=reason if registration_status == "rejected" else None,
                        suspended_at=now - timedelta(days=5) if registration_status == "suspended" else None,
                        suspension_reason=reason if registration_status == "suspended" else None,
                        payment_status=payment_status,
                        amount_paid=sport.monthly_price if payment_status == "paid" else None,
                        paid_at=paid_at,
                        membership_expires_at=add_calendar_month(paid_at) if paid_at else None,
                        payment_reference=f"demo-seed-{user.id}-{membership_month:%Y%m}" if paid_at else None,
                        receipt_number=f"PG-DEMO-{user.id.hex[:8]}-{membership_month:%Y%m}" if paid_at else None,
                        registration_month=membership_month,
                    )
                    db.add(registration)
                    db.flush()
                elif not registration.doctor_letter_path:
                    registration.doctor_letter_path = store_registration_letter(".pdf", certificate, "application/pdf")
                demo_registrations.append(registration)

            holidays_by_facility = {}
            for holiday_date, reason, holiday_facility_id in holidays:
                holidays_by_facility.setdefault(holiday_facility_id, set()).add(holiday_date)
            for registration in demo_registrations:
                if not registration.paid_at or not registration.membership_expires_at:
                    continue
                sport = registration.sport
                manager = manager_by_facility.get(registration.facility_id)
                if manager is None:
                    continue
                paid_date = registration.paid_at.astimezone(SPORTS_TIMEZONE).date()
                expiry_date = registration.membership_expires_at.astimezone(SPORTS_TIMEZONE).date()
                final_day = min(expiry_date, today_local - timedelta(days=1))
                if registration.status == "suspended" and registration.suspended_at:
                    final_day = min(final_day, registration.suspended_at.astimezone(SPORTS_TIMEZONE).date() - timedelta(days=1))
                day = paid_date
                while day <= final_day:
                    if (
                        day.weekday() in (sport.operating_days or [])
                        and day not in holidays_by_facility.get(None, set())
                        and day not in holidays_by_facility.get(registration.facility_id, set())
                        and day.day % 3 == registration.user_id.int % 3
                    ):
                        timestamp = datetime.combine(day, sport.start_time, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
                        day_start = datetime.combine(day, time.min, tzinfo=SPORTS_TIMEZONE).astimezone(timezone.utc)
                        day_end = day_start + timedelta(days=1)
                        existing_attendance = db.query(Attendance).filter(
                            Attendance.user_id == registration.user_id,
                            Attendance.facility_id == registration.facility_id,
                            Attendance.sport_id == registration.sport_id,
                            Attendance.type == "in",
                            Attendance.timestamp >= day_start,
                            Attendance.timestamp < day_end,
                        ).first()
                        if existing_attendance is None:
                            use_manual = (
                                registration.user.email in {
                                    "demo.citizen.active@example.com",
                                    "demo.citizen.lowattend@example.com",
                                }
                                and registration.paid_at >= now - timedelta(days=40)
                            )
                            record = Attendance(
                                user_id=registration.user_id,
                                facility_id=registration.facility_id,
                                sport_id=registration.sport_id,
                                type="in",
                                verification_method="staff_manual" if use_manual else "face_kiosk",
                                recorded_by_user_id=manager.id,
                                timestamp=timestamp,
                            )
                            db.add(record)
                            db.flush()
                            if use_manual:
                                add_audit_log(
                                    db,
                                    None,
                                    "attendance_manual_entry",
                                    "attendance",
                                    record.id,
                                    manager.id,
                                    {
                                        "user_id": registration.user_id,
                                        "facility_id": registration.facility_id,
                                        "sport_id": registration.sport_id,
                                        "reason": "Face camera not working during demo check-in",
                                    },
                                )
                    day += timedelta(days=1)
            db.commit()
            return len(missing_users), password_to_report
        except Exception:
            db.rollback()
            raise


def reset_demo() -> int:
    if settings.ENVIRONMENT != "development":
        raise ValueError("Demo reset is only permitted in development.")
    account_emails = [account[0] for account in DEMO_ACCOUNTS]
    with SessionLocal() as db:
        try:
            users = db.query(User).filter(User.email.in_(account_emails)).all()
            user_ids = [user.id for user in users]
            letter_paths = []
            if user_ids:
                letter_paths = [
                    row.doctor_letter_path for row in db.query(Registration.doctor_letter_path).filter(
                        Registration.user_id.in_(user_ids)
                    ).all()
                ]
                db.query(Attendance).filter(Attendance.user_id.in_(user_ids)).delete(
                    synchronize_session=False
                )
                db.query(Registration).filter(Registration.user_id.in_(user_ids)).delete(
                    synchronize_session=False
                )
                db.query(RefreshToken).filter(RefreshToken.user_id.in_(user_ids)).delete(
                    synchronize_session=False
                )
                db.query(AuditLog).filter(AuditLog.actor_id.in_(user_ids)).update(
                    {AuditLog.actor_id: None},
                    synchronize_session=False,
                )
                db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
            demo_facility_names = [facility["name"] for facility in DEMO_FACILITIES]
            facilities = db.query(Facility).filter(Facility.name.in_(demo_facility_names)).all()
            for facility in facilities:
                if not db.query(Registration.id).filter(
                    Registration.facility_id == facility.id
                ).first() and not db.query(Attendance.id).filter(
                    Attendance.facility_id == facility.id
                ).first():
                    db.delete(facility)
            db.commit()
            removed_count = len(users)
        except Exception:
            db.rollback()
            raise
    remove_registration_letter_files(letter_paths)
    return removed_count


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    super_admin = commands.add_parser("create-super-admin", help="Create the initial super-admin account.")
    super_admin.add_argument("--email", required=True)
    super_admin.add_argument("--password")
    super_admin.add_argument("--full-name", default="PlayGov Super Admin")

    demo = commands.add_parser("seed-demo", help="Create an idempotent development demonstration dataset.")
    demo.add_argument("--force", action="store_true", help="Allow demo seeding outside development.")

    reset = commands.add_parser("reset-demo", help="Remove only the PlayGov demonstration dataset.")

    purge = commands.add_parser("purge-expired-data", help="Purge medical letters past their retention period.")
    purge.add_argument("--retention-days", type=int, default=180)

    commands.add_parser("generate-fernet-key", help="Print a Fernet encryption key.")
    commands.add_parser("generate-jwt-secret", help="Print a cryptographically random JWT secret.")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "create-super-admin":
            created = create_super_admin(args.email, args.password, args.full_name)
            print("Super-admin created." if created else "Super-admin already exists.")
        elif args.command == "seed-demo":
            if settings.ENVIRONMENT != "development" and not args.force:
                raise ValueError("Demo seeding outside development requires --force.")
            password = os.getenv("DEMO_PASSWORD")
            added, generated = seed_demo(password)
            print(f"Demo data ready; {added} demo account(s) added.")
            if generated:
                print(f"Generated DEMO_PASSWORD (shown once): {generated}")
                print("Store it securely; do not commit it or share it.")
        elif args.command == "reset-demo":
            removed = reset_demo()
            print(f"Removed {removed} demo account(s).")
        elif args.command == "purge-expired-data":
            with SessionLocal() as db:
                count = purge_expired_letters(db, args.retention_days)
            print(f"Purged {count} expired medical letter(s).")
        elif args.command == "generate-fernet-key":
            print(Fernet.generate_key().decode("ascii"))
        elif args.command == "generate-jwt-secret":
            print(secrets.token_urlsafe(48))
        return 0
    except (ValueError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
