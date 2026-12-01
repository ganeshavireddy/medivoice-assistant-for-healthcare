"""
MediVoice AI - Appointment API Endpoints

Handles appointment booking, cancellation, and history with JWT authentication.
"""

from datetime import datetime
from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import Appointment, Doctor, get_db
from schemas import AppointmentCreate, AppointmentResponse
from config import API_V1_PREFIX
from security import get_current_user

router = APIRouter(prefix=f"{API_V1_PREFIX}/appointments", tags=["Appointments"])


@router.get("/", response_model=list[AppointmentResponse])
async def get_appointments(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get appointments for the authenticated user (or all for admin)."""
    query = db.query(Appointment)
    if current_user.get("role") != "admin":
        query = query.filter(Appointment.patient_id == current_user["id"])
    return query.all()


@router.post("/", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
async def book_appointment(
    appointment_data: AppointmentCreate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Book a new appointment for the authenticated patient."""
    doctor = db.query(Doctor).filter(Doctor.id == appointment_data.doctor_id).first()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found",
        )

    app_time = appointment_data.appointment_time
    if isinstance(app_time, str):
        try:
            app_time = datetime.fromisoformat(app_time)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid appointment_time format",
            )

    conflicting = db.query(Appointment).filter(
        Appointment.doctor_id == appointment_data.doctor_id,
        Appointment.appointment_time == app_time,
        Appointment.status != "cancelled",
    ).first()

    if conflicting:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appointment slot already booked",
        )

    new_appointment = Appointment(
        patient_id=current_user["id"],
        doctor_id=appointment_data.doctor_id,
        appointment_time=app_time,
        status="pending",
        reason=appointment_data.reason,
        created_at=datetime.utcnow(),
    )

    db.add(new_appointment)
    db.commit()
    db.refresh(new_appointment)
    return new_appointment


@router.delete("/{appointment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_appointment(
    appointment_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancel an appointment owned by the authenticated user (or admin)."""
    appointment = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found",
        )

    if current_user.get("role") != "admin" and appointment.patient_id != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to cancel this appointment",
        )

    db.delete(appointment)
    db.commit()
