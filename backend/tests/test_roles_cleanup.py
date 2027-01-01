from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.db import Base
from app.models.facility import Facility
from app.models.user import User


def test_multiple_complex_managers_can_share_facility():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        facility = Facility(name="Shared Complex", address="Ahmedabad")
        db.add(facility)
        db.flush()
        m1 = User(
            email="m1@example.com",
            hashed_password="hash",
            role="complex_manager",
            facility_id=facility.id,
        )
        m2 = User(
            email="m2@example.com",
            hashed_password="hash",
            role="complex_manager",
            facility_id=facility.id,
        )
        db.add_all([m1, m2])
        db.commit()

        managers = db.query(User).filter(
            User.facility_id == facility.id,
            User.role == "complex_manager",
        ).all()
        assert len(managers) == 2

        # Verify legacy admin -> complex_manager update keeps facility_id
        db.execute(
            text("UPDATE users SET role = 'admin' WHERE email = 'm1@example.com'")
        )
        db.execute(
            text("UPDATE users SET role = 'complex_manager' WHERE role = 'admin'")
        )
        db.commit()
        db.refresh(m1)
        assert m1.role == "complex_manager"
        assert m1.facility_id == facility.id
