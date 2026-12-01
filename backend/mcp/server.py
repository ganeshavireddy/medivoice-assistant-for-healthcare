"""
MediVoice AI - MCP Server Module

Implements tools for hospital operations and medical document retrieval
backed by the SQLAlchemy database and Hybrid RAG retriever.
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from fastapi import FastAPI, HTTPException

from database import SessionLocal, Doctor, Department, Appointment, MedicalReport

logger = logging.getLogger(__name__)

mcp_app = FastAPI(title="MediVoice MCP Server")


@mcp_app.get("/doctors", response_model=List[Dict])
async def search_doctors(specialization: str = None):
    """Search doctors by specialization from the database."""
    try:
        with SessionLocal() as db:
            query = db.query(Doctor).filter(Doctor.is_active == True)
            if specialization:
                query = query.filter(Doctor.specialization.ilike(f"%{specialization}%"))
            doctors = query.all()
            return [
                {
                    "id": d.id,
                    "name": d.name,
                    "specialization": d.specialization,
                    "department": d.department,
                    "crm_number": d.crm_number,
                }
                for d in doctors
            ]
    except Exception as e:
        logger.error(f"Error searching doctors: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_app.get("/departments", response_model=List[Dict])
async def get_hospital_departments():
    """Return available hospital departments from the database."""
    try:
        with SessionLocal() as db:
            departments = db.query(Department).all()
            return [
                {"id": dep.id, "name": dep.name, "description": dep.description}
                for dep in departments
            ]
    except Exception as e:
        logger.error(f"Error getting departments: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_app.get("/appointments/availability", response_model=List[Dict])
async def check_appointment_availability(doctor_id: int = None, date: str = None):
    """Check available 1-hour appointment slots against booked DB appointments."""
    try:
        target_date = date or (datetime.utcnow() + timedelta(days=1)).strftime("%Y-%m-%d")
        candidate_hours = ["09:00", "10:00", "11:00", "14:00", "15:00", "16:00"]

        with SessionLocal() as db:
            doc_query = db.query(Doctor).filter(Doctor.is_active == True)
            if doctor_id:
                doc_query = doc_query.filter(Doctor.id == doctor_id)
            doctors = doc_query.all()

            booked = db.query(Appointment).filter(Appointment.status != "cancelled").all()
            booked_keys = {
                (a.doctor_id, a.appointment_time.strftime("%Y-%m-%d %H:%M"))
                for a in booked
                if a.appointment_time
            }

        available_slots: List[Dict[str, Any]] = []
        slot_id = 1
        for doc in doctors:
            for hhmm in candidate_hours:
                if (doc.id, f"{target_date} {hhmm}") not in booked_keys:
                    available_slots.append({
                        "id": slot_id,
                        "doctor_id": doc.id,
                        "doctor_name": doc.name,
                        "date": target_date,
                        "time": hhmm,
                        "available": True,
                    })
                    slot_id += 1
        return available_slots
    except Exception as e:
        logger.error(f"Error checking appointment availability: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_app.post("/appointments/book", response_model=Dict)
async def book_appointment(appointment_data: Dict):
    """Book appointment in the database after explicit user confirmation."""
    try:
        doctor_id = appointment_data.get("doctor_id")
        appointment_time_raw = appointment_data.get("appointment_time")
        patient_id = int(appointment_data.get("patient_id") or 1)
        reason = appointment_data.get("reason") or "MCP Scheduled Consultation"

        try:
            app_time = datetime.fromisoformat(str(appointment_time_raw).replace(" ", "T"))
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid appointment_time format")

        with SessionLocal() as db:
            doctor = db.query(Doctor).filter(Doctor.id == doctor_id).first()
            if not doctor:
                raise HTTPException(status_code=404, detail="Doctor not found")

            conflict = db.query(Appointment).filter(
                Appointment.doctor_id == doctor_id,
                Appointment.appointment_time == app_time,
                Appointment.status != "cancelled",
            ).first()
            if conflict:
                raise HTTPException(status_code=400, detail="Appointment slot not available")

            new_app = Appointment(
                patient_id=patient_id,
                doctor_id=doctor_id,
                appointment_time=app_time,
                status="pending",
                reason=reason,
                created_at=datetime.utcnow(),
            )
            db.add(new_app)
            db.commit()
            db.refresh(new_app)

            return {
                "success": True,
                "message": f"Appointment booked with {doctor.name} at {app_time.isoformat()}",
                "appointment_id": new_app.id,
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error booking appointment: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@mcp_app.post("/medical-documents/search", response_model=Dict)
async def search_medical_documents(query: str):
    """Search the Hybrid RAG medical knowledge base."""
    from rag.retriever import Retriever
    res = await Retriever().retrieve(query=query, top_k=3)
    return {
        "results": res.get("citations", []),
        "context": res.get("context", ""),
        "query": query,
    }


@mcp_app.post("/patient/history", response_model=Dict)
async def get_patient_history(patient_id: int):
    """Retrieve patient's appointment and report history from the database."""
    with SessionLocal() as db:
        appointments = db.query(Appointment).filter(Appointment.patient_id == patient_id).all()
        reports = db.query(MedicalReport).filter(MedicalReport.patient_id == patient_id).all()
        return {
            "patient_id": patient_id,
            "appointment_history": [
                {
                    "id": a.id,
                    "doctor_id": a.doctor_id,
                    "appointment_time": a.appointment_time.isoformat() if a.appointment_time else None,
                    "status": a.status,
                    "reason": a.reason,
                }
                for a in appointments
            ],
            "report_history": [
                {
                    "id": r.id,
                    "filename": r.filename,
                    "upload_date": r.upload_date.isoformat() if r.upload_date else None,
                    "status": r.status,
                }
                for r in reports
            ],
            "medical_summary": f"{len(appointments)} appointment(s) and {len(reports)} report(s) on file.",
        }


@mcp_app.post("/reports/summarize", response_model=Dict)
async def summarize_medical_report(report_id: str):
    """Summarize an uploaded medical report from the database."""
    with SessionLocal() as db:
        report = db.query(MedicalReport).filter(MedicalReport.id == report_id).first()
        if not report:
            raise HTTPException(status_code=404, detail="Medical report not found")
        extracted = json.loads(report.extracted_data) if report.extracted_data else []
        return {
            "report_id": report_id,
            "filename": report.filename,
            "summary": f"Extracted {len(extracted)} clinical marker(s) from {report.filename}.",
            "extracted_data": extracted,
        }


@mcp_app.get("/appointments/history", response_model=List[Dict])
async def get_appointment_history(patient_id: int = 1):
    """Retrieve previous appointments from the database."""
    with SessionLocal() as db:
        appointments = db.query(Appointment).filter(Appointment.patient_id == patient_id).all()
        return [
            {
                "id": a.id,
                "doctor_id": a.doctor_id,
                "date": a.appointment_time.strftime("%Y-%m-%d") if a.appointment_time else None,
                "status": a.status,
                "reason": a.reason,
            }
            for a in appointments
        ]


class MCPServer:
    """Class wrapper for MCP tools used by the AI Agent."""

    async def search_doctors(self, specialization: str = None, **kwargs):
        return await search_doctors(specialization=specialization)

    async def get_hospital_departments(self, **kwargs):
        return await get_hospital_departments()

    async def check_appointment_availability(self, doctor_id: int = None, date: str = None, **kwargs):
        return await check_appointment_availability(doctor_id=doctor_id, date=date)

    async def book_appointment(self, **kwargs):
        return await book_appointment(kwargs)

    async def search_medical_documents(self, query: str = "", **kwargs):
        return await search_medical_documents(query=query)

    async def get_patient_history(self, patient_id: int = 1, **kwargs):
        return await get_patient_history(patient_id=patient_id)

    async def summarize_medical_report(self, report_id: str = "", **kwargs):
        return await summarize_medical_report(report_id=report_id)

    async def get_appointment_history(self, patient_id: int = 1, **kwargs):
        return await get_appointment_history(patient_id=patient_id)
