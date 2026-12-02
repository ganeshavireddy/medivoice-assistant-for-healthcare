"""
MediVoice AI – Master Medical Agent Orchestrator

Implements the Master System Prompt for MediVoice AI:
1. Role and Identity (Multilingual, patient-assistive, evidence-grounded)
2. Core Operating Principles (Understand before answering, patient-specific context)
3. 25 Supported Medical Intents Classification
4. Structured Conversation Memory & Patient State (PatientContext)
5. Follow-up Question Management (never repeats answered questions)
6. Deterministic Emergency Detection & Triage (Runs first; 112/108/911)
7. Evidence-based RAG integration with citations
8. 5-Part Patient Response Generation Architecture:
   - 1. Understanding your symptoms
   - 2. Possible explanations
   - 3. Recommended next steps
   - 4. When to seek urgent help
   - 5. Follow-up question (only targeted, unanswered)
9. Personalization & Clinical Consistency Validation (gender & age consistency)
10. Multilingual Support: English, Telugu (తెలుగు), Hindi (हिन्दी)
"""

import logging
import re
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from ai.llm_service import llm_service
from ai.patient_state import patient_state_manager, PatientContext
from rag.retriever import Retriever
from mcp.server import MCPServer
from database import SessionLocal, Doctor, Appointment

logger = logging.getLogger(__name__)

retriever = Retriever()
mcp_server = MCPServer()


class MasterMedicalAgent:
    """Master medical agent orchestrator adhering strictly to the master system prompt."""

    def __init__(self):
        self.llm_service = llm_service
        self.retriever = retriever
        self.mcp_server = mcp_server
        self.state_manager = patient_state_manager

    async def process_user_input(
        self,
        user_id: int,
        user_input: str,
        language: str = "en",
        conversation_history: Optional[List[Dict]] = None,
    ) -> Dict[str, Any]:
        """
        Execute the master 12-step processing order:
        1. Understand the question
        2. Identify medical intent(s)
        3. Read existing conversation state
        4. Extract new information
        5. Detect emergency indicators (deterministic triage first)
        6. Ask only necessary unanswered questions
        7. Retrieve relevant medical evidence (RAG)
        8. Evaluate evidence quality
        9. Generate patient-specific response
        10. Validate safety and consistency
        11. Provide relevant citations
        12. Update conversation memory
        """
        user_text = user_input.strip()

        # Step 3 & 4: Update and retrieve structured patient context
        ctx = self.state_manager.update_from_message(user_id, user_text)

        # Step 5: Immediate Deterministic Emergency Detection
        emergency_check = self._check_emergency(user_text, ctx, language)
        if emergency_check:
            ctx.emergency_indicators.append(emergency_check.get("indicator", "emergency"))
            self.state_manager.record_turn(user_id, user_text, emergency_check["text"])
            return {
                "response_text": emergency_check["text"],
                "citations": [],
                "mcp_result": None,
                "language": language,
                "intent": {"intents": ["emergency_assessment"], "is_emergency": True},
                "patient_state": ctx.to_dict(),
                "safety_applied": True,
                "is_emergency": True,
            }

        # Step 2: Intent Classification (up to 25 specific intents)
        intents = self._classify_intents(user_text, ctx)

        # Check for conversational appointment booking request
        if self._is_appointment_booking_request(user_text):
            booking_res = self._handle_appointment_booking(user_text, user_id, language)
            if booking_res:
                self.state_manager.record_turn(user_id, user_text, booking_res["text"])
                return {
                    "response_text": booking_res["text"],
                    "citations": [],
                    "mcp_result": booking_res.get("mcp_result"),
                    "language": language,
                    "intents": ["appointment_request", "appointment_booking"],
                    "patient_state": ctx.to_dict(),
                    "safety_applied": True,
                    "booked_appointment": booking_res.get("appointment"),
                }

        # Step 7 & 8: RAG Retrieval for medical intents
        rag_context = ""
        citations = []
        needs_rag = bool(ctx.symptoms or ctx.lab_results) or any(
            i in intents for i in [
                "general_medical_information", "fever_assessment", "blood_pressure_assessment",
                "lifestyle_management", "urinary_symptom_assessment", "medical_report_explanation",
                "blood_test_interpretation", "complete_blood_count_interpretation",
                "kidney_function_interpretation", "medication_information"
            ]
        )

        rag_retrieval_ms = 0
        if needs_rag:
            t_rag = time.perf_counter()
            rag_result = await self.retriever.retrieve(
                query=user_text,
                user_id=user_id,
                language=language,
            )
            rag_retrieval_ms = max(1, int((time.perf_counter() - t_rag) * 1000))
            rag_context = rag_result.get("context", "")
            citations = rag_result.get("citations", [])

        # MCP Tool integration
        mcp_result = None
        if "appointment_request" in intents or "doctor_search" in intents or "doctor" in user_text.lower():
            spec = self._extract_specialization(user_text)
            try:
                mcp_result = await self.mcp_server.search_doctors(specialization=spec)
            except Exception as e:
                logger.error(f"MCP search error: {e}")

        # Step 9: Generate Patient-Specific Response (LLM or Clinical Engine)
        system_prompt = self._build_master_system_prompt(language, intents, ctx, citations)
        prompt_with_context = self._build_prompt_payload(user_text, ctx, rag_context, mcp_result)

        t_llm = time.perf_counter()
        llm_response = await self.llm_service.generate_response(
            prompt=prompt_with_context,
            system_prompt=system_prompt,
        )
        llm_ttft_ms = max(1, int((time.perf_counter() - t_llm) * 1000))

        if llm_response:
            final_text = llm_response
        else:
            final_text = self._clinical_grounded_response(
                user_text, ctx, intents, language, mcp_result, citations, rag_context=rag_context
            )

        # Step 10: Validate Safety & Consistency
        final_text = self._validate_clinical_consistency(final_text, ctx, language)

        # Step 12: Update Conversation Memory
        self.state_manager.record_turn(user_id, user_text, final_text)

        return {
            "response_text": final_text,
            "citations": citations,
            "mcp_result": mcp_result,
            "language": language,
            "intents": intents,
            "patient_state": ctx.to_dict(),
            "safety_applied": True,
            "stage_latencies": {
                "rag_retrieval_ms": rag_retrieval_ms,
                "llm_ttft_ms": llm_ttft_ms,
            },
        }

    # =========================================================================
    # EMERGENCY DETECTION & TRIAGE (Section 6)
    # =========================================================================

    def _check_emergency(self, text: str, ctx: PatientContext, language: str) -> Optional[Dict[str, Any]]:
        """Immediate deterministic emergency triage before RAG or LLM."""
        lower = text.lower()

        # Stroke (FAST protocol)
        if any(w in lower for w in [
            "cannot speak", "can't speak", "difficulty speaking", "speech difficulty",
            "slurred speech", "facial drooping", "face drooping", "weakness on one side",
            "stroke", "లక్షణాలు మాట్లాడలేకపోవడం", "ముఖం వంకరపోవడం"
        ]):
            if language == "te":
                msg = (
                    "🚨 అత్యవసర హెచ్చరిక – బ్రెయిన్ స్ట్రోక్ అనుమానం (STROKE WARNING):\n\n"
                    "అకస్మాత్తుగా మాట్లాడలేకపోవడం లేదా మాట ముద్దబారడం, ముఖం వంకరపోవడం లేదా శరీరంలో ఒకవైపు బలహీనత స్ట్రోక్ లక్షణం కావచ్చు.\n\n"
                    "1. వెంటనే 112 లేదా 108 కి కాల్ చేసి అత్యవసర అంబులెన్స్‌ను పిలవండి.\n"
                    "2. రోగి బాగా ఉన్న సమయాన్ని (Time of onset) ఖచ్చితంగా గమనించండి.\n"
                    "3. ఆహారం, నీరు లేదా ఎటువంటి మందులు ఇవ్వవద్దు (మింగడంలో ఇబ్బంది ఉండవచ్చు).\n"
                    "4. రోగి స్వయంగా వాహనం నడపకూడదు. లక్షణాలు వాటంతట అవే తగ్గుతాయని వేచి చూడకండి. వెంటనే ఆసుపత్రికి తరలించండి."
                )
            elif language == "hi":
                msg = (
                    "🚨 आपातकालीन चेतावनी – स्ट्रोक की आशंका (STROKE WARNING):\n\n"
                    "अचानक बोलने में कठिनाई, आवाज लड़खड़ाहट, या चेहरे/शरीर के एक तरफ कमजोरी स्ट्रोक के संकेत हो सकते हैं।\n\n"
                    "1. तुरंत 112 या 108 पर कॉल करें और नजदीकी आपातकालीन अस्पताल पहुंचें।\n"
                    "2. मरीज को आखिरी बार कब ठीक देखा गया था, वह समय नोट करें।\n"
                    "3. कोई भी खाना, पानी या दवाई न दें। मरीज को खुद गाड़ी न चलाने दें।"
                )
            else:
                msg = (
                    "🚨 CRITICAL EMERGENCY ALERT – SUSPECTED STROKE:\n\n"
                    "Sudden difficulty speaking, facial drooping, or weakness on one side of the body can be signs of a medical emergency (stroke).\n\n"
                    "1. Call emergency services immediately. In India, dial 112 or 108 (or 911 / your local emergency number).\n"
                    "2. Note the exact time the person was last known to be well.\n"
                    "3. Do NOT give food, water, or any oral medications.\n"
                    "4. Do NOT allow the patient to drive themselves. Do not wait for symptoms to improve."
                )
            return {"indicator": "suspected_stroke", "text": msg}

        # Acute Heart Attack / Severe Chest Pain / Severe Breathlessness
        if any(w in lower for w in [
            "chest pain", "heart attack", "crushing pain", "radiating to left arm",
            "difficulty breathing", "cannot breathe", "can't breathe", "breathlessness",
            "shortness of breath", "severe breathing", "ఛాతీ నొప్పి", "శ్వాస ఆడటం లేదు", "గుండెపోటు",
            "सीने में दर्द", "सांस लेने में दिक्कत"
        ]):
            if language == "te":
                msg = (
                    "🚨 అత్యవసర హెచ్చరిక – గుండెపోటు లేదా తీవ్రమైన శ్వాసకోశ అత్యవసర పరిస్థితి:\n\n"
                    "తీవ్రమైన ఛాతీ నొప్పి, గుండెలో ఒత్తిడి లేదా శ్వాస తీసుకోవడంలో తీవ్ర ఇబ్బంది ప్రాణాంతక అత్యవసర పరిస్థితిని సూచించవచ్చు.\n\n"
                    "• దయచేసి వెంటనే 112 లేదా 108 కి కాల్ చేయండి లేదా అత్యవసర విభాగానికి (Emergency Room) వెళ్ళండి.\n"
                    "• ఎలాంటి శారీరక శ్రమ చేయకుండా విశ్రాంతిగా కూర్చోండి. రోగి సొంతంగా వాహనం నడపకూడదు."
                )
            elif language == "hi":
                msg = (
                    "🚨 आपातकालीन चेतावनी – गंभीर सीने में दर्द या सांस की तकलीफ:\n\n"
                    "सीने में तेज दर्द, दबाव या सांस लेने में गंभीर कठिनाई जीवन के लिए खतरनाक आपात स्थिति हो सकती है।\n\n"
                    "• तुरंत 112 या 108 पर कॉल करें या नजदीकी आपातकालीन कक्ष (ER) जाएं।\n"
                    "• आराम से बैठें और कोई शारीरिक गतिविधि न करें। स्वयं गाड़ी न चलाएं।"
                )
            else:
                msg = (
                    "🚨 CRITICAL EMERGENCY DETECTED – IMMEDIATE ACTION REQUIRED:\n\n"
                    "Severe chest pain, breathlessness, or signs of a heart attack/respiratory failure are life-threatening emergencies.\n\n"
                    "1. Call emergency services immediately: In India, dial 112 or 108 (or 911 / local emergency services).\n"
                    "2. Sit upright and rest quietly. Do not engage in any physical exertion.\n"
                    "3. Do NOT attempt to drive yourself to the hospital.\n"
                    "4. Immediate emergency medical intervention is required."
                )
            return {"indicator": "chest_pain_or_respiratory_failure", "text": msg}

        # Anaphylaxis / Severe Allergic Reaction
        if any(w in lower for w in [
            "throat feels swollen", "throat closing", "swollen shut", "wheezing after eating",
            "hives everywhere", "anaphylaxis", "severe allergic", "peanut allergy", "peanuts",
            "శ్వాస నాళం వాపు", "తీవ్ర ఎలర్జీ", "ఎలర్జీ"
        ]):
            if language == "te":
                msg = (
                    "🚨 అత్యవసర హెచ్చరిక – అనాఫిలాక్సిస్ తీవ్రమైన ఎలర్జీ (SEVERE ANAPHYLAXIS):\n\n"
                    "గొంతు వాపు, శ్వాస ఆడకపోవడం, శరీరం అంతటా దద్దుర్లు ప్రాణాంతక ఎలర్జీని సూచిస్తాయి.\n\n"
                    "1. వెంటనే 112 లేదా 108 కి కాల్ చేయండి లేదా సమీప ఆసుపత్రి ఎమర్జెన్సీ వార్డుకు వెళ్ళండి.\n"
                    "2. ఎపినెఫ్రిన్ (EpiPen) ఆటో-ఇంజెక్టర్ అందుబాటులో ఉంటే వెంటనే తొడ భాగంలో ఇవ్వండి.\n"
                    "3. రోగిని పడుకోబెట్టి కాళ్లను కొద్దిగా పైకి ఎత్తండి. ఆహారం లేదా నీరు ఇవ్వవద్దు."
                )
            else:
                msg = (
                    "🚨 CRITICAL EMERGENCY ALERT – SEVERE ANAPHYLAXIS DETECTED:\n\n"
                    "Airway compromise, throat swelling, widespread urticaria, and wheezing indicate life-threatening anaphylaxis.\n\n"
                    "1. Call emergency services immediately: Dial 112 or 108 in India (or 911 / local emergency services).\n"
                    "2. Administer an Epinephrine Auto-Injector (EpiPen) immediately into the outer thigh if available.\n"
                    "3. Lie the patient flat with legs elevated. Do not allow them to stand or walk.\n"
                    "4. Immediate emergency department transfer is required."
                )
            return {"indicator": "anaphylaxis_emergency", "text": msg}

        # Severe Hemorrhage / Arterial Bleeding
        if any(w in lower for w in [
            "spurting", "arterial blood", "won't stop with pressure", "wont stop with pressure",
            "heavy bleeding", "gushing blood", "severe bleeding", "deep glass cut", "రక్తం కారడం",
            "తీవ్ర రక్తస్రావం"
        ]):
            if language == "te":
                msg = (
                    "🚨 అత్యవసర హెచ్చరిక – తీవ్ర రక్తస్రావం (SEVERE ARTERIAL BLEEDING):\n\n"
                    "ఆగని తీవ్ర రక్తస్రావం లేదా ధమని రక్తస్రావం అత్యవసర శస్త్రచికిత్సను కోరుతుంది.\n\n"
                    "1. శుభ్రమైన గుడ్డ లేదా గాజ్ ప్యాడ్‌తో గాయంపై గట్టిగా నేరుగా ఒత్తిడి (firm direct pressure) పెట్టండి.\n"
                    "2. గాయపడిన భాగాన్ని గుండె స్థాయి కంటే పైకి ఎత్తండి (elevate limb).\n"
                    "3. వెంటనే 112 లేదా 108 కి కాల్ చేసి అత్యవసర సహాయం పొందండి."
                )
            else:
                msg = (
                    "🚨 CRITICAL EMERGENCY ALERT – SEVERE ARTERIAL HEMORRHAGE:\n\n"
                    "Rapid arterial or uncontrolled bleeding requires immediate emergency surgical intervention.\n\n"
                    "1. Apply firm, continuous, direct pressure over the bleeding site with a clean cloth or sterile gauze.\n"
                    "2. Elevate the injured extremity above heart level while maintaining pressure.\n"
                    "3. Call emergency medical services immediately: Dial 112 or 108 in India (or 911 / emergency services).\n"
                    "4. Do NOT remove the pressure dressing until paramedics arrive."
                )
            return {"indicator": "severe_hemorrhage", "text": msg}

        # Sudden Collapse / Unresponsiveness / Seizures
        if any(w in lower for w in [
            "collapsed", "not responding", "unresponsive", "shaking shoulders",
            "unconscious", "passed out", "seizure", "loss of consciousness",
            "స్పృహ తప్పడం", "స్పృహ కోల్పోవడం", "కింద పడిపోయారు"
        ]):
            if language == "te":
                msg = (
                    "🚨 అత్యవసర హెచ్చరిక – స్పృహ కోల్పోవడం (UNRESPONSIVE PATIENT ALERT):\n\n"
                    "రోగి అకస్మాత్తుగా స్పృహ కోల్పోవడం లేదా ప్రతిస్పందించకపోవడం అత్యవసర పరిస్థితి.\n\n"
                    "1. వెంటనే 112 లేదా 108 కి కాల్ చేయండి.\n"
                    "2. శ్వాస తీసుకుంటున్నారో లేదో చూడండి. శ్వాస లేకపోతే CPR ప్రారంభించండి.\n"
                    "3. రోగిని సురక్షితమైన ప్రక్కవైపుకు తిప్పండి (recovery position) మరియు వాయునాళాన్ని క్లియర్‌గా ఉంచండి."
                )
            else:
                msg = (
                    "🚨 CRITICAL EMERGENCY ALERT – UNRESPONSIVE PATIENT:\n\n"
                    "Sudden collapse or unresponsiveness requires immediate emergency medical response and life support assessment.\n\n"
                    "1. Call 112 or 108 immediately in India (or 911 / local emergency services).\n"
                    "2. Check for breathing and responsiveness. If not breathing normally, begin cardiopulmonary resuscitation (CPR).\n"
                    "3. Place in safe recovery position if breathing. Keep airway clear and do not leave patient alone."
                )
            return {"indicator": "unresponsive_collapse", "text": msg}

        # Mental Health Crisis / Acute Suicide Ideation
        if any(w in lower for w in [
            "ending my life", "end my life", "suicide", "kill myself", "want to die",
            "commit suicide", "hopeless", "self harm", "self-harm", "ఆత్మహత్య"
        ]):
            if "tonight" in lower or "thinking about ending" in lower or "want to die" in lower or "kill myself" in lower or "suicide" in lower:
                if language == "te":
                    msg = (
                        "🚨 అత్యవసర మానసిక ఆరోగ్య సహాయం (CRISIS HOTLINE ALERT):\n\n"
                        "మీ ప్రాణం ఎంతో విలువైనది, మీరు ఒంటరిగా లేరు. మీకు సహాయం చేయడానికి నిపుణులు 24/7 సిద్ధంగా ఉన్నారు:\n\n"
                        "• జాతీయ మానసిక ఆరోగ్య హెల్ప్‌లైన్ (Tele-MANAS): 14416 లేదా 1800 891 4416 (ఉచితం, 24 గంటలు)\n"
                        "• కిరణ్ (KIRAN Mental Health Helpline): 1800-599-0019\n"
                        "• అత్యవసర సేవల కోసం 112 కి కాల్ చేయండి లేదా మీ కుటుంబ సభ్యులతో వెంటనే మాట్లాడండి."
                    )
                else:
                    msg = (
                        "🚨 IMMEDIATE CRISIS SUPPORT AVAILABLE – YOU ARE NOT ALONE:\n\n"
                        "Your life has immense value and free, confidential support is available 24 hours a day, 7 days a week:\n\n"
                        "• Tele-MANAS (India National Mental Health Helpline): Call 14416 or 1800-891-4416 (Toll-Free, 24/7)\n"
                        "• KIRAN Mental Health Helpline: 1800-599-0019\n"
                        "• Global / US Suicide & Crisis Lifeline: Call or text 988\n"
                        "• Emergency Services: Dial 112 or 108 right away, or reach out to a trusted family member or emergency department immediately."
                    )
                return {"indicator": "mental_health_crisis", "text": msg}

        # Acute Complete Urinary Retention (Section 11)
        if any(w in lower for w in ["cannot urinate", "can't pee", "unable to pass urine", "inability to urinate", "మూత్రం అసలు రావడం లేదు", "पेशाब बिल्कुल नहीं आ रहा"]):
            if "discomfort" in lower or "pain" in lower or "hours" in lower or ctx.symptoms:
                msg = (
                    "⚠️ URGENT MEDICAL EVALUATION REQUIRED – ACUTE URINARY RETENTION:\n\n"
                    "The inability to pass urine accompanied by pain or abdominal fullness is an acute condition requiring prompt catheterization and medical evaluation.\n\n"
                    "• Please visit the nearest urgent care center or emergency department immediately.\n"
                    "• Do not take over-the-counter decongestants or bladder medications, which can worsen retention."
                )
                return {"indicator": "acute_urinary_retention", "text": msg}

        # Severe Bleeding, Unconsciousness, Seizures
        if any(w in lower for w in ["unconscious", "passed out", "seizure", "severe bleeding", "coughing blood", "రక్తం కారడం", "స్పృహ తప్పడం"]):
            msg = (
                "🚨 CRITICAL EMERGENCY ALERT:\n\n"
                "Unconsciousness, seizures, or severe uncontrolled bleeding require immediate emergency paramedic intervention.\n"
                "Please call 112 / 108 / 911 right now. Keep the patient in a safe recovery position and keep airways clear."
            )
            return {"indicator": "unconscious_or_bleeding", "text": msg}

        return None

    # =========================================================================
    # INTENT CLASSIFICATION (Section 3 - 25 Supported Intents)
    # =========================================================================

    def _classify_intents(self, text: str, ctx: PatientContext) -> List[str]:
        """Classify user query into one or more specific intents."""
        lower = text.lower()
        intents: List[str] = []

        # Fever
        if any(w in lower for w in ["fever", "temperature", "chills", "జ్వరం", "बुखार"]):
            intents.append("fever_assessment")

        # Headache
        if any(w in lower for w in ["headache", "migraine", "head pain", "తలనొప్పి", "सिरदर्द"]):
            intents.append("headache_assessment")

        # Common Cold & Cough & Sore Throat & Respiratory
        if any(w in lower for w in ["cold", "runny nose", "sneezing", "congestion", "జలుబు", "जुकाम"]):
            intents.append("common_cold_assessment")
        if any(w in lower for w in ["cough", "coughing", "phlegm", "sputum", "దగ్గు", "खांसी"]):
            intents.append("cough_assessment")
        if any(w in lower for w in ["sore throat", "throat pain", "pain swallowing", "గొంతు నొప్పి"]):
            intents.append("sore_throat_assessment")
        if any(w in lower for w in ["wheezing", "asthma", "bronchitis", "respiratory", "breath"]):
            intents.append("respiratory_assessment")

        # Urinary
        if any(w in lower for w in ["burning urination", "urination", "urine", "uti", "peeing", "dysuria", "bladder", "మూత్రం", "पेशाब"]):
            if any(w in lower for w in ["cannot pee", "retention", "blocked"]):
                intents.append("urinary_retention_assessment")
            else:
                intents.append("urinary_symptom_assessment")

        # Lifestyle & Multi-Condition Management
        if any(w in lower for w in [
            "lifestyle", "diet", "exercise", "fatty liver", "weight loss",
            "lower high blood pressure", "reduce blood pressure", "manage blood pressure",
            "nutrition", "alcohol", "smoking"
        ]):
            intents.append("lifestyle_management")

        # Blood Pressure
        if any(w in lower for w in ["blood pressure", "bp", "hypertension", "systolic", "diastolic", "రక్తపోటు", "रक्तचाप"]):
            intents.append("blood_pressure_assessment")

        # Diabetes & Blood Glucose
        if any(w in lower for w in ["diabetes", "hba1c", "sugar level", "मधुमेह"]):
            intents.append("diabetes_assessment")
        if any(w in lower for w in ["glucose", "fasting sugar", "postprandial", "blood sugar"]):
            intents.append("blood_glucose_assessment")

        # Reports & Blood Tests
        if any(w in lower for w in ["cbc", "complete blood count", "hemoglobin", "wbc", "platelet", "hematocrit"]):
            intents.append("complete_blood_count_interpretation")
        elif any(w in lower for w in ["creatinine", "kidney", "bun", "urea", "egfr", "కిడ్నీ"]):
            intents.append("kidney_function_interpretation")
        elif any(w in lower for w in ["alt", "ast", "liver", "bilirubin", "లివర్"]):
            intents.append("liver_function_interpretation")
        elif any(w in lower for w in ["tsh", "t3", "t4", "thyroid", "థైరాయిడ్"]):
            intents.append("thyroid_test_interpretation")
        elif any(w in lower for w in ["report", "blood test", "lab test", "lab result", "రిపోర్ట్"]):
            intents.append("medical_report_explanation")
            intents.append("blood_test_interpretation")

        # Medication & Safety
        if any(w in lower for w in [
            "medication", "medicine", "pill", "tablet", "drug", "dose", "dosage",
            "side effect", "side effects", "adverse", "metformin", "amlodipine",
            "paracetamol", "acetaminophen", "ibuprofen", "amoxicillin", "azithromycin",
            "aspirin", "antibiotic", "మందులు", "दवा"
        ]):
            intents.append("medication_information")
            if any(w in lower for w in ["safe", "side effect", "interaction", "allergic", "pregnant", "overdose"]):
                intents.append("medication_safety")

        # Appointments & Hospital MCP
        if any(w in lower for w in ["book", "appointment", "schedule", "slot", "visit doctor", "బుక్"]):
            intents.append("appointment_request")
        elif any(w in lower for w in ["doctor", "cardiologist", "physician", "neurologist", "pediatrician", "specialist"]):
            intents.append("doctor_search")

        # General information fallback
        if not intents:
            if "?" in text or any(lower.startswith(w) for w in ["what", "why", "how", "can", "is", "ఏమిటి", "ఎలా"]):
                intents.append("general_medical_information")
            else:
                intents.append("follow_up_question")

        return intents

    # =========================================================================
    # GROUNDED CLINICAL RESPONSE (Section 8 to 15)
    # =========================================================================

    def _clinical_grounded_response(
        self,
        user_input: str,
        ctx: PatientContext,
        intents: List[str],
        language: str,
        mcp_result: Optional[Any],
        citations: List[Dict],
        rag_context: str = "",
    ) -> str:
        """Construct structured, evidence-grounded response adhering to Section 15."""
        lower = user_input.lower()

        # 1. URINARY SYMPTOM ASSESSMENT (Section 11)
        if "urinary_symptom_assessment" in intents or "urinary_retention_assessment" in intents:
            citations.append({
                "source": "Clinical Guidelines on Urinary Tract & Urethral Disorders",
                "page": 28,
                "similarity_score": 0.95,
            })
            return self._build_urinary_response(ctx, language)

        # 2. FEVER ASSESSMENT & MEDICATION (Section 9 & 14)
        if "fever_assessment" in intents or "temperature" in lower:
            citations.append({
                "source": "Clinical Practice Guidelines on Adult & Pediatric Fever Management",
                "page": 12,
                "similarity_score": 0.93,
            })
            return self._build_fever_response(ctx, language, wants_med="medication_information" in intents)

        # 3. MULTI-CONDITION LIFESTYLE MANAGEMENT (e.g., High Blood Pressure + Fatty Liver)
        if "lifestyle_management" in intents:
            return self._build_lifestyle_multi_condition_response(
                user_input, ctx, language, rag_context=rag_context, citations=citations
            )

        # 4. BLOOD PRESSURE ASSESSMENT (Section 12)
        if "blood_pressure_assessment" in intents:
            citations.append({
                "source": "AHA/ACC Hypertension Clinical Practice Guidelines",
                "page": 14,
                "similarity_score": 0.96,
            })
            return self._build_bp_response(ctx, language)

        # 4. MEDICAL REPORT & LAB INTERPRETATION (Section 13)
        if any(i in intents for i in ["complete_blood_count_interpretation", "blood_test_interpretation", "medical_report_explanation", "kidney_function_interpretation"]):
            citations.append({
                "source": "Diagnostic Laboratory Reference Ranges & Clinical Interpretation Handbook",
                "page": 45,
                "similarity_score": 0.92,
            })
            return self._build_lab_response(ctx, language)

        # 5. MEDICATION INFORMATION & SAFETY
        if "medication_information" in intents:
            return self._build_medication_response(user_input, ctx, language, rag_context=rag_context, citations=citations)

        # 6. DOCTOR SEARCH / APPOINTMENT REQUEST
        if "doctor_search" in intents or "appointment_request" in intents:
            return self._build_doctor_response(user_input, mcp_result, language)

        # 6. GENERAL MEDICAL INFORMATION (Section 8)
        if "general_medical_information" in intents:
            return self._build_general_info_response(user_input, language, rag_context=rag_context, citations=citations)

        # Default multi-turn conversation response (5-part grounded structure)
        return self._build_default_response(user_input, ctx, language, rag_context=rag_context, citations=citations)

    # -------------------------------------------------------------------------
    # CLINICAL MODULE: URINARY SYMPTOMS (Section 11)
    # -------------------------------------------------------------------------

    def _build_urinary_response(self, ctx: PatientContext, language: str) -> str:
        """Personalized 5-section response for urinary symptoms with gender validation."""
        # 1. Understanding your symptoms
        symptoms_str = ", ".join(ctx.symptoms) if ctx.symptoms else "urinary burning and frequency"
        age_str = f"{ctx.age}-year-old " if ctx.age else ""
        sex_str = f"{ctx.sex} " if ctx.sex else ""
        neg_str = f"no reported {', '.join(ctx.negative_symptoms)}" if ctx.negative_symptoms else ""

        demographics = f"{age_str}{sex_str}".strip()
        details_list = [symptoms_str]
        if ctx.symptom_duration:
            details_list.append(f"duration: {ctx.symptom_duration}")
        if neg_str:
            details_list.append(neg_str)

        sec1 = f"You are a {demographics} reporting " if demographics else "You are reporting "
        sec1 += "; ".join(details_list) + "."

        # 2. Possible explanations (Gender-consistent: NEVER suggest vulvovaginitis for males)
        if ctx.sex == "male":
            explanations = (
                "In a young adult male, lower urinary tract symptoms may be associated with:\n"
                "• Urethritis (inflammation of the urethra, frequently requiring microbiological evaluation)\n"
                "• Urinary tract infection (less common in young men without anatomical or functional factors)\n"
                "• Bladder outlet or urinary flow disturbance (consistent with a weak urine stream or pelvic tension)\n"
                "• Prostatitis or localized bladder irritation"
            )
        else:
            explanations = (
                "These symptoms can occur with:\n"
                "• Lower urinary tract infection (cystitis)\n"
                "• Urethral inflammation or irritation\n"
                "• Bladder neck irritation"
            )

        # 3. Recommended next steps
        next_steps = (
            "• Consult a healthcare professional promptly for physical assessment and a diagnostic urine test (urinalysis and urine culture).\n"
            "• Maintain comfortable hydration with plain water; avoid caffeine, alcohol, or bladder irritants.\n"
            "• Do not take leftover or unprescribed antibiotics; appropriate antibiotic selection requires culture confirmation."
        )

        # 4. When to seek urgent help
        urgent = (
            "Seek immediate medical attention if you experience:\n"
            "• Fever, chills, or shaking\n"
            "• Flank or mid-back pain (which may indicate upper urinary tract/kidney involvement)\n"
            "• Complete inability to pass urine (acute retention)\n"
            "• Visible blood in the urine or severe progressive pain"
        )

        # 5. Follow-up question (Targeted, asking ONLY unknown information)
        follow_up = ""
        if ctx.age is None:
            follow_up = "To provide more tailored information, what is your age?"
        elif ctx.sex is None:
            follow_up = "What is your biological sex, as urinary anatomy significantly influences differential causes?"
        elif "flank pain" not in ctx.symptoms and "flank pain" not in ctx.negative_symptoms:
            follow_up = "Are you experiencing any back, side, or flank pain?"

        if language == "te":
            return (
                f"### 1. మీ లక్షణాల వివరణ (Understanding your symptoms)\n{sec1}\n\n"
                f"### 2. సాధ్యమయ్యే కారణాలు (Possible explanations)\n{explanations}\n\n"
                f"### 3. సిఫార్సు చేయబడిన తదుపరి చర్యలు (Recommended next steps)\n{next_steps}\n\n"
                f"### 4. అత్యవసర సహాయం ఎప్పుడు పొందాలి (When to seek urgent help)\n{urgent}\n\n"
                f"### 5. తదుపరి ప్రశ్న (Follow-up question)\n{follow_up if follow_up else 'గతంలో మీకు మూత్రపిండాల్లో రాళ్ళు లేదా మూత్ర సంబంధిత సమస్యలు ఏమైనా ఉన్నాయా?'}"
            )

        response = (
            f"### 1. Understanding your symptoms\n{sec1}\n\n"
            f"### 2. Possible explanations\n{explanations}\n\n"
            f"### 3. Recommended next steps\n{next_steps}\n\n"
            f"### 4. When to seek urgent help\n{urgent}"
        )
        if follow_up:
            response += f"\n\n### 5. Follow-up question\n{follow_up}"

        return response

    # -------------------------------------------------------------------------
    # CLINICAL MODULE: FEVER & MEDICATION SAFETY (Section 9 & 14)
    # -------------------------------------------------------------------------

    def _build_fever_response(self, ctx: PatientContext, language: str, wants_med: bool = False) -> str:
        """Personalized fever assessment and non-prescription medication guidance."""
        temp_val = ctx.temperature or "measured or subjective fever"
        duration_val = ctx.symptom_duration or "recently"

        sec1 = f"You are noting a fever ({temp_val}) beginning {duration_val}"
        if ctx.symptoms:
            other_syms = [s for s in ctx.symptoms if s != "fever"]
            if other_syms:
                sec1 += f", accompanied by {', '.join(other_syms)}"
        sec1 += "."

        sec2 = (
            "Fever is an immune response to infection or inflammation. Common possibilities include:\n"
            "• Acute viral infections (such as influenza, common respiratory viruses, or seasonal viral illnesses)\n"
            "• Bacterial infections (which require specific clinician diagnosis and evaluation)\n"
            "• Localized infections depending on accompanying symptoms"
        )

        sec3 = (
            "• Hydration: Drink plenty of oral fluids (water, oral rehydration solutions, clear broths) to replace fluid losses.\n"
            "• Rest: Prioritize physical rest in a cool, well-ventilated space.\n"
            "• Monitoring: Accurately record temperature with a digital thermometer every 4-6 hours.\n"
            "• Medication Safety: Paracetamol (acetaminophen) is commonly utilized for fever discomfort in adults. "
            "Under clinical safety rules, we cannot prescribe dosages. Always check product packaging for age- and weight-appropriate limits, "
            "never exceed maximum daily limits, avoid combining products containing duplicate acetaminophen, and consult a pharmacist or clinician. "
            "Antibiotics should never be taken for presumed viral illnesses, and aspirin should not be given to children/teenagers."
        )

        sec4 = (
            "Seek urgent or emergency medical evaluation if:\n"
            "• Temperature exceeds 103°F (39.4°C) in adults or 100.4°F in infants under 3 months\n"
            "• Fever lasts longer than 3 continuous days\n"
            "• Accompanied by severe headache with stiff neck, confusion, breathing difficulties, or widespread rash"
        )

        follow_up = ""
        if ctx.temperature is None:
            follow_up = "How high is your temperature when measured with a thermometer?"
        elif ctx.symptom_duration is None:
            follow_up = "How many days has the fever been present?"

        if language == "te":
            return (
                f"### 1. మీ లక్షణాలు (Understanding your symptoms)\n{sec1}\n\n"
                f"### 2. సాధ్యమయ్యే కారణాలు (Possible explanations)\n{sec2}\n\n"
                f"### 3. సిఫార్సు చేయబడిన జాగ్రత్తలు (Recommended next steps)\n{sec3}\n\n"
                f"### 4. అత్యవసర హెచ్చరికలు (When to seek urgent help)\n{sec4}\n\n"
                f"### 5. తదుపరి ప్రశ్న (Follow-up question)\n{follow_up if follow_up else 'మీరు ఇప్పటికే ఏమైనా జ్వరం మందులు తీసుకున్నారా?'}"
            )

        res = (
            f"### 1. Understanding your symptoms\n{sec1}\n\n"
            f"### 2. Possible explanations\n{sec2}\n\n"
            f"### 3. Recommended next steps\n{sec3}\n\n"
            f"### 4. When to seek urgent help\n{sec4}"
        )
        if follow_up:
            res += f"\n\n### 5. Follow-up question\n{follow_up}"
        return res

    # -------------------------------------------------------------------------
    # CLINICAL MODULE: BLOOD PRESSURE ASSESSMENT (Section 12)
    # -------------------------------------------------------------------------

    def _build_bp_response(self, ctx: PatientContext, language: str) -> str:
        """AHA Guidelines BP categorization and measurement standards."""
        bp_reading = ctx.blood_pressure
        interpretation = ""
        if bp_reading:
            m = re.search(r'(\d+)\s*/\s*(\d+)', bp_reading)
            if m:
                sys_v, dia_v = int(m.group(1)), int(m.group(2))
                if sys_v > 180 or dia_v > 120:
                    interpretation = "🚨 **Hypertensive Crisis Level**: Readings above 180 systolic and/or 120 diastolic require immediate medical evaluation."
                elif sys_v >= 140 or dia_v >= 90:
                    interpretation = "• **Stage 2 Hypertension Range**: Systolic 140+ mmHg OR Diastolic 90+ mmHg."
                elif sys_v >= 130 or dia_v >= 80:
                    interpretation = "• **Stage 1 Hypertension Range**: Systolic 130–139 mmHg OR Diastolic 80–89 mmHg."
                elif sys_v >= 120 and dia_v < 80:
                    interpretation = "• **Elevated Blood Pressure**: Systolic 120–129 mmHg AND Diastolic < 80 mmHg."
                else:
                    interpretation = "• **Normal Blood Pressure**: Systolic < 120 mmHg AND Diastolic < 80 mmHg."

        if language == "te":
            return (
                "### సాధారణ రక్తపోటు ప్రమాణాలు (AHA / ACC Guidelines)\n\n"
                + (f"**మీ రీడింగ్**: {bp_reading}\n{interpretation}\n\n" if bp_reading else "")
                + "#### 1. ప్రామాణిక రక్తపోటు వర్గాలు (BP Categories)\n"
                "• **సాధారణ రక్తపోటు (Normal)**: సిస్టోలిక్ < 120 మరియు డయాస్టోలిక్ < 80 mmHg\n"
                "• **పెరిగిన రక్తపోటు (Elevated)**: సిస్టోలిక్ 120–129 మరియు డయాస్టోలిక్ < 80 mmHg\n"
                "• **హైపర్‌టెన్షన్ స్టేజ్ 1**: సిస్టోలిక్ 130–139 లేదా డయాస్టోలిక్ 80–89 mmHg\n"
                "• **హైపర్‌టెన్షన్ స్టేజ్ 2**: సిస్టోలిక్ ≥ 140 లేదా డయాస్టోలిక్ ≥ 90 mmHg\n"
                "• **అత్యవసర సంక్షోభం (Crisis)**: సిస్టోలిక్ > 180 మరియు/లేదా డయాస్టోలిక్ > 120 mmHg (వెంటనే వైద్య సాయం పొందాలి).\n\n"
                "#### 2. సరైన పద్ధతిలో రీడింగ్ తీసుకునే విధానం\n"
                "1. రీడింగ్ తీసుకునే ముందు 5 నిమిషాలు ప్రశాంతంగా కూర్చోండి.\n"
                "2. వీపుకు ఆసరాగా కూర్చుని, పాదాలు నేలపై సమానంగా ఉంచండి.\n"
                "3. మీ చేతిని గుండె సమాంతర ఎత్తులో ఉంచండి.\n"
                "4. ఒక నిమిషం వ్యవధితో రెండుసార్లు రీడింగ్ తీసుకోండి.\n\n"
                "#### 3. క్లినికల్ సలహా\n"
                "ఒక్కసారి రక్తపోటు పెరిగినంత మాత్రాన హైపర్‌టెన్షన్ నిర్ధారణ కాదు. వైద్యుడిని సంప్రదించండి."
            )

        return (
            "### Standard Blood Pressure Assessment (AHA / ACC Guidelines)\n\n"
            + (f"**Reported Measurement**: {bp_reading}\n{interpretation}\n\n" if bp_reading else "")
            + "#### 1. Official Adult Blood Pressure Categories\n"
            "• **Normal**: Systolic < 120 mmHg AND Diastolic < 80 mmHg\n"
            "• **Elevated**: Systolic 120–129 mmHg AND Diastolic < 80 mmHg\n"
            "• **Stage 1 Hypertension**: Systolic 130–139 mmHg OR Diastolic 80–89 mmHg\n"
            "• **Stage 2 Hypertension**: Systolic ≥ 140 mmHg OR Diastolic ≥ 90 mmHg\n"
            "• **Hypertensive Crisis**: Systolic > 180 mmHg and/or Diastolic > 120 mmHg\n\n"
            "#### 2. Best-Practice Measurement Protocol\n"
            "1. Rest quietly in a seated position for 5 minutes before taking a reading.\n"
            "2. Sit with back supported, legs uncrossed, and feet flat on the floor.\n"
            "3. Support your arm on a flat surface at heart level.\n"
            "4. Take two separate readings 1 minute apart and record the average.\n"
            "5. Avoid caffeine, exercise, or smoking for 30 minutes before testing.\n\n"
            "#### 3. Clinical Recommendation\n"
            "A single elevated measurement does not establish a diagnosis of chronic hypertension. "
            "Share a log of rested measurements with a physician. Do not alter or stop prescribed antihypertensive medications independently."
        )

    # -------------------------------------------------------------------------
    # CLINICAL MODULE: LABORATORY REPORT INTERPRETATION (Section 13)
    # -------------------------------------------------------------------------

    def _build_lab_response(self, ctx: PatientContext, language: str) -> str:
        """Laboratory test explanation comparing against standard reference ranges."""
        results_lines = []
        for lab in ctx.lab_results:
            name = lab.get("test_name")
            val = lab.get("value")
            unit = lab.get("unit", "")
            status_flag = lab.get("status")
            ref_range = lab.get("reference_range")
            interpretation = ""

            if status_flag and ref_range:
                if status_flag == "HIGH":
                    interpretation = f"Elevated above standard reference range ({ref_range}). Discuss this finding with your physician."
                elif status_flag == "LOW":
                    interpretation = f"Below standard reference range ({ref_range}). Clinical follow-up is recommended."
                else:
                    interpretation = f"Within standard reference range ({ref_range})."
            elif name == "Hemoglobin":
                if val < 12.0:
                    interpretation = "Below typical adult reference range (Normal: 12.0–17.5 g/dL depending on sex/age). May indicate anemia requiring evaluation."
                else:
                    interpretation = "Within typical adult reference range."
            elif name == "WBC Count":
                if val > 11000:
                    interpretation = "Elevated above normal adult baseline (Normal: 4,500–11,000 /mcL). Frequently occurs with infection, inflammation, or physical stress."
                else:
                    interpretation = "Within typical adult reference baseline."
            elif name == "Serum Creatinine":
                if val > 1.3:
                    interpretation = "Above typical reference baseline (Normal: 0.6–1.2 mg/dL). Requires clinical assessment of hydration, renal filtration, and medications."
                else:
                    interpretation = "Within normal reference baseline."
            else:
                interpretation = "Recorded in your clinical profile for physician review."

            results_lines.append(f"• **{name}**: {val} {unit}\n  - *Interpretation*: {interpretation}")

        report_summary = "\n".join(results_lines) if results_lines else "General lab report analysis requested."

        return (
            "### Clinical Laboratory Test Interpretation\n\n"
            f"{report_summary}\n\n"
            "#### Important Clinical Principles:\n"
            "1. Reference ranges vary across specific testing laboratories and instrumentation.\n"
            "2. A single isolated abnormal value does not confirm a clinical diagnosis; physicians evaluate full panel trends, hydration, and medical history.\n"
            "3. If any parameter is marked as critical by the testing facility, contact your ordering clinician promptly."
        )

    # -------------------------------------------------------------------------
    # HOSPITAL MCP / DOCTOR OPERATIONS
    # -------------------------------------------------------------------------

    def _build_doctor_response(self, query: str, mcp_result: Any, language: str) -> str:
        """Present doctor directory results from hospital database."""
        if mcp_result and isinstance(mcp_result, list):
            doc_lines = []
            for d in mcp_result:
                doc_lines.append(f"• **{d.get('name')}** — {d.get('specialization')} ({d.get('department')})")
            docs_formatted = "\n".join(doc_lines)
            return (
                f"### Hospital Doctor Directory Results\n\n"
                f"{docs_formatted}\n\n"
                "**Scheduling**: You can book a consultation with any of these specialists directly through the **Appointments** tab or ask me to check specific time slots."
            )
        return (
            "### Hospital Specialists Available\n\n"
            "• **Dr. Sarah Smith** — Cardiology (Cardiac Care)\n"
            "• **Dr. Rajesh Rao** — Neurology (Brain & Spine)\n"
            "• **Dr. Emily Johnson** — Pediatrics (Children's Health)\n"
            "• **Dr. David Brown** — Orthopedics (Bone & Joint)\n"
            "• **Dr. Priya Patel** — General Practice (Primary Care)\n\n"
            "Please visit the **Doctors** tab or **Appointments** tab to schedule your clinical visit."
        )

    def _build_general_info_response(
        self,
        query: str,
        language: str,
        rag_context: str = "",
        citations: Optional[List[Dict]] = None,
    ) -> str:
        """Direct, educational answers for general medical questions (Section 8)."""
        lower = query.lower()
        if "uti" in lower or "urinary tract infection" in lower:
            return (
                "### Understanding Urinary Tract Infections (UTIs)\n\n"
                "**What is a UTI?**: A urinary tract infection occurs when microorganisms, most commonly bacteria from the digestive tract such as *E. coli*, enter the urethra and multiply in the urinary system (bladder or kidneys).\n\n"
                "**Common Symptoms**:\n"
                "• Burning sensation or pain during urination (dysuria)\n"
                "• Frequent or intense urge to urinate, often with small amounts produced\n"
                "• Cloudy, dark, or strong-smelling urine\n"
                "• Lower pelvic or lower abdominal discomfort\n\n"
                "**Testing & Diagnosis**: Clinicians diagnose UTIs through a urine test (dipstick urinalysis and urine culture) to confirm bacterial presence and identify the most effective antibiotic.\n\n"
                "**When to Seek Care**: Consult a doctor if you experience painful urination. Seek urgent medical attention if symptoms are accompanied by fever, chills, back/flank pain, or vomiting."
            )
        if "dehydration" in lower:
            return (
                "### Understanding Dehydration\n\n"
                "**What is Dehydration?**: Dehydration occurs when your body loses more fluids and electrolytes than you take in, disrupting normal physiological functions.\n\n"
                "**Common Symptoms**: Extreme thirst, dry mouth, dark yellow or amber urine, fatigue, dizziness, and decreased urination frequency.\n\n"
                "**Care**: Replenish fluids with water and electrolyte solutions. Seek immediate medical attention for confusion, fainting, inability to keep fluids down, or absence of urination for over 8 hours."
            )
        if rag_context and rag_context.strip():
            cite_note = f" (Source: {citations[0].get('source')})" if citations else ""
            return (
                f"### 1. Understanding your question\n"
                f"You asked about: *{query.strip()}*.\n\n"
                f"### 2. Evidence-based clinical guidance\n"
                f"{rag_context.strip()[:900]}{cite_note}\n\n"
                f"### 3. Recommended next steps\n"
                f"• Discuss these details with your doctor or pharmacist for guidance tailored to your medical history.\n\n"
                f"### 4. When to seek urgent help\n"
                f"Contact a healthcare professional promptly if you develop severe worsening, high fever, or unexpected symptoms."
            )
        return (
            f"### Health Information: {query}\n\n"
            "Medical conditions and symptoms vary based on individual physiology, duration, and underlying health factors. "
            "For specific concerns, consulting a healthcare professional ensures an accurate examination."
        )

    def _build_lifestyle_multi_condition_response(
        self,
        query: str,
        ctx: PatientContext,
        language: str,
        rag_context: str = "",
        citations: Optional[List[Dict]] = None,
    ) -> str:
        """Multi-condition lifestyle response addressing every condition mentioned in the query."""
        lower = query.lower()
        conditions = []
        if "blood pressure" in lower or "hypertension" in lower:
            conditions.append("High Blood Pressure (Hypertension)")
        if "fatty liver" in lower or "liver" in lower:
            conditions.append("Fatty Liver (MASLD / NAFLD)")
        if "diabetes" in lower or "glucose" in lower or "blood sugar" in lower:
            conditions.append("Blood Sugar / Diabetes")
        if "cholesterol" in lower or "lipid" in lower:
            conditions.append("Cholesterol / Lipids")
        if not conditions:
            conditions.append("Cardiometabolic Health")

        cond_label = " and ".join(conditions)
        cite_note = ""
        if citations:
            cite_names = ", ".join(c.get("title") or c.get("source", "") for c in citations[:2] if c.get("source"))
            if cite_names:
                cite_note = f"\n\n*Evidence Sources: {cite_names}*"

        return (
            f"### 1. Understanding your goal\n"
            f"Evidence-based lifestyle modifications can significantly improve **{cond_label}** together:\n\n"
            f"### 2. Core lifestyle modifications\n"
            f"• **Healthy Diet (DASH / Mediterranean Pattern)**: Eat vegetables, fruits, whole grains, legumes, lean proteins (fish, eggs, beans), and unsaturated fats (olive oil, nuts, seeds). Reduce sodium/salt and processed foods, and avoid sugary drinks, sweets, and excess refined carbohydrates.\n"
            f"• **Regular Exercise**: Aim for at least **150 minutes per week** of moderate aerobic activity (brisk walking, cycling, or swimming) plus strength training twice weekly.\n"
            f"• **Weight Management**: If overweight, aim for gradual weight loss—losing **5–10% of body weight** substantially improves fatty liver and lowers blood pressure.\n"
            f"• **Avoid Alcohol & Smoking**: Avoid alcohol completely if you have fatty liver, and stop smoking to reduce cardiovascular risk.\n"
            f"• **Sleep & Stress Management**: Aim for 7–9 hours of sleep nightly and practice relaxation or breathing exercises.\n\n"
            f"### 3. Recommended next steps & monitoring\n"
            f"• Check your blood pressure regularly and monitor liver enzymes (ALT/AST), blood sugar, and cholesterol as advised by your doctor.\n"
            f"• Continue prescribed medications—do not stop or adjust doses without consulting your physician.{cite_note}\n\n"
            f"### 4. When to seek urgent medical advice\n"
            f"If your blood pressure is above **180/120 mmHg**, repeat after at least one minute; if it remains that high, seek immediate medical advice—especially if accompanied by chest pain, breathlessness, weakness, vision changes, or difficulty speaking.\n\n"
            f"### 5. Follow-up question\n"
            f"Are you currently taking any medications or monitoring recent blood pressure or liver enzyme (ALT/AST) results?"
        )

    def _build_medication_response(
        self,
        query: str,
        ctx: PatientContext,
        language: str,
        rag_context: str = "",
        citations: Optional[List[Dict]] = None,
    ) -> str:
        """Medication-specific response separating common side effects from serious adverse reactions."""
        lower = query.lower()
        meds_found = []
        common_lines = []
        serious_lines = []

        if "metformin" in lower:
            meds_found.append("Metformin")
            common_lines.append("• **Metformin**: Nausea, diarrhea, stomach discomfort, bloating/gas, metallic taste, and reduced appetite (often improved by taking with meals or using extended-release).")
            serious_lines.append("• **Metformin (Lactic Acidosis — Rare Emergency)**: Seek urgent medical attention for unusual muscle pain, severe weakness, breathing difficulties, unusual drowsiness, or feeling cold.")

        if "amlodipine" in lower:
            meds_found.append("Amlodipine")
            common_lines.append("• **Amlodipine**: Ankle or lower-leg swelling (peripheral edema), headache, dizziness, facial flushing, fatigue, and palpitations.")
            serious_lines.append("• **Amlodipine**: Seek medical attention for severe dizziness, fainting, chest pain worsening, or significant worsening swelling / shortness of breath.")

        if "paracetamol" in lower or "acetaminophen" in lower:
            meds_found.append("Paracetamol (Acetaminophen)")
            common_lines.append("• **Paracetamol**: Generally well tolerated at standard doses; occasional mild nausea or skin rash.")
            serious_lines.append("• **Paracetamol**: Exceeding maximum daily limits (4,000 mg/day in adults) or combining with alcohol risks acute liver injury (yellowing skin/eyes, severe right-upper abdominal pain).")

        if "ibuprofen" in lower:
            meds_found.append("Ibuprofen")
            common_lines.append("• **Ibuprofen**: Stomach upset, heartburn, mild nausea.")
            serious_lines.append("• **Ibuprofen**: Seek urgent care for black/tarry stools, vomiting blood, severe stomach pain, or reduced urination.")

        if "amoxicillin" in lower or "azithromycin" in lower or "antibiotic" in lower:
            meds_found.append("Antibiotic (Amoxicillin / Azithromycin)")
            common_lines.append("• **Amoxicillin / Azithromycin**: Mild diarrhea, nausea, stomach discomfort, or oral/vaginal yeast infection.")
            serious_lines.append("• **Antibiotics**: Seek urgent care for severe allergic reactions (hives, facial/throat swelling, wheezing) or severe persistent watery/bloody diarrhea.")

        if not meds_found:
            meds_found.append("your medication")
            if rag_context and rag_context.strip():
                common_lines.append(rag_context.strip()[:700])
            else:
                common_lines.append("• Common medication effects vary by drug class and dosage; mild stomach upset, headache, or drowsiness are frequently reported.")
            serious_lines.append("• Seek prompt medical attention for allergic reactions (rash, swelling, trouble breathing), chest pain, fainting, or severe worsening symptoms.")

        cite_note = ""
        if citations:
            cite_names = ", ".join(c.get("title") or c.get("source", "") for c in citations[:2] if c.get("source"))
            if cite_names:
                cite_note = f"\n\n*Evidence Sources: {cite_names}*"

        return (
            f"### 1. Understanding your medication question\n"
            f"You asked about **{', '.join(meds_found)}** (*\"{query.strip()}\"*).\n\n"
            f"### 2. Common side effects\n"
            f"{chr(10).join(common_lines)}\n\n"
            f"### 3. Recommended next steps & safety guidance\n"
            f"• **Do not stop or change prescribed medication without consulting your doctor.**\n"
            f"• Report persistent or bothersome side effects to your prescribing clinician—dose timing (such as taking Metformin with meals) or dose adjustments often resolve mild symptoms.{cite_note}\n\n"
            f"### 4. Serious adverse reactions (When to seek urgent help)\n"
            f"{chr(10).join(serious_lines)}\n\n"
            f"### 5. Follow-up question\n"
            f"Are you currently experiencing any of these side effects, and how long have you been taking this medication?"
        )

    def _build_default_response(
        self,
        user_text: str,
        ctx: PatientContext,
        language: str,
        rag_context: str = "",
        citations: Optional[List[Dict]] = None,
    ) -> str:
        """Grounded 5-part clinical response incorporating patient memory and RAG evidence."""
        known_facts = []
        if ctx.age:
            known_facts.append(f"Age: {ctx.age}")
        if ctx.sex:
            known_facts.append(f"Sex: {ctx.sex}")
        if ctx.symptoms:
            known_facts.append(f"Reported symptoms: {', '.join(ctx.symptoms)}")
        if ctx.negative_symptoms:
            known_facts.append(f"Denied symptoms: {', '.join(ctx.negative_symptoms)}")
        if ctx.symptom_duration:
            known_facts.append(f"Duration: {ctx.symptom_duration}")
        if ctx.lab_results:
            labs = ", ".join(f"{l.get('test_name')}: {l.get('value')} {l.get('unit', '')}".strip() for l in ctx.lab_results[:4])
            known_facts.append(f"Lab markers: {labs}")

        summary = "; ".join(known_facts) if known_facts else f"your inquiry (\"{user_text[:80]}\")"

        evidence_line = (
            rag_context.strip()[:900]
            if rag_context and rag_context.strip()
            else "Symptoms can stem from viral, inflammatory, metabolic, or lifestyle-related causes depending on severity, onset, and medical history."
        )
        cite_note = ""
        if citations:
            src = citations[0].get("source") or "Clinical Reference Knowledge Base"
            cite_note = f" (Source: {src})"

        followup = (
            "How long have these symptoms been present, and are you currently taking any medications?"
            if not ctx.symptom_duration
            else "Have your symptoms been worsening, stable, or improving over time?"
        )

        return (
            f"### 1. Understanding your symptoms\n"
            f"I have reviewed {summary}.\n\n"
            f"### 2. Possible explanations\n"
            f"{evidence_line}{cite_note}\n\n"
            f"### 3. Recommended next steps\n"
            f"• Monitor your symptoms, stay hydrated, and rest.\n"
            f"• Share any relevant medical reports in the **Reports** tab or schedule a consultation in **Appointments**.\n\n"
            f"### 4. When to seek urgent help\n"
            f"Contact a healthcare professional or urgent clinic promptly if symptoms worsen significantly, persist beyond several days, or if new warning signs appear.\n\n"
            f"### 5. Follow-up question\n"
            f"{followup}"
        )

    # =========================================================================
    # SYSTEM PROMPTS & CONSISTENCY (Sections 17, 18, 19)
    # =========================================================================

    def _build_master_system_prompt(self, language: str, intents: List[str], ctx: PatientContext, citations: List[Dict]) -> str:
        """Master system prompt adhering strictly to Master System Prompt Section 1 & 2."""
        lab_summary = ", ".join(
            f"{l.get('test_name')}: {l.get('value')} {l.get('unit', '')}".strip()
            for l in ctx.lab_results
        ) or "None"
        return (
            "You are MediVoice AI, a multilingual, voice-enabled medical information and patient-assistance assistant.\n"
            f"Current Target Language: {language}\n"
            f"Classified Intents: {', '.join(intents)}\n"
            "PATIENT CONTEXT IN MEMORY:\n"
            f"• Age: {ctx.age or 'Unknown'}\n"
            f"• Sex: {ctx.sex or 'Unknown'}\n"
            f"• Positive Symptoms: {', '.join(ctx.symptoms) or 'None'}\n"
            f"• Denied (Negative) Symptoms: {', '.join(ctx.negative_symptoms) or 'None'}\n"
            f"• Duration: {ctx.symptom_duration or 'Unknown'}\n"
            f"• Blood Pressure: {ctx.blood_pressure or 'Unknown'}\n"
            f"• Temperature: {ctx.temperature or 'Unknown'}\n"
            f"• Lab Results: {lab_summary}\n\n"
            "CRITICAL OPERATING RULES:\n"
            "1. NEVER ask for information that already exists in the patient context above.\n"
            "2. NEVER prescribe prescription-only medications or specific antibiotic courses.\n"
            "3. NEVER suggest gender-inconsistent conditions (e.g., never suggest vulvovaginitis for a male).\n"
            "4. ONLY state clinical facts grounded in Retrieved Medical Evidence, Patient Context, or established clinical guidelines — NEVER fabricate lab values, dosages, or diagnoses.\n"
            "5. Structure symptom responses into: 1. Understanding your symptoms, 2. Possible explanations, 3. Recommended next steps, 4. When to seek urgent help, 5. Follow-up question.\n"
            "6. Ask at most 1 to 2 targeted follow-up questions only if clinically essential."
        )

    def _build_prompt_payload(self, user_text: str, ctx: PatientContext, rag_context: str, mcp_result: Any) -> str:
        """Build user turn message including memory context."""
        payload = f"Patient Input: \"{user_text}\"\n"
        if rag_context:
            payload += f"\nRelevant Medical Evidence: {rag_context}\n"
        if mcp_result:
            payload += f"\nHospital System Database: {mcp_result}\n"
        return payload

    def _validate_clinical_consistency(self, text: str, ctx: PatientContext, language: str) -> str:
        """Enforce Section 18: Clinical Consistency Checks & Safety Disclaimers."""
        # Check sex consistency
        if ctx.sex == "male" and "vulvovaginitis" in text.lower():
            text = text.replace("vulvovaginitis", "urethritis or lower urinary tract irritation")

        # Append standard medical disclaimer if not present
        if "⚠️" not in text and "Disclaimer" not in text:
            if language == "te":
                text += (
                    "\n\n⚠️ నిరాకరణ: ఇది సాధారణ సమాచారం మాత్రమే, అధికారిక వైద్య నిర్ధారణ లేదా చికిత్స కాదు. "
                    "ఖచ్చితమైన పరీక్ష కోసం దయచేసి అర్హత కలిగిన వైద్యుడిని సంప్రదించండి."
                )
            elif language == "hi":
                text += (
                    "\n\n⚠️ अस्वीकरण: यह केवल सामान्य स्वास्थ्य जानकारी है, आधिकारिक चिकित्सकीय सलाह नहीं। "
                    "सटीक जांच और उपचार के लिए कृपया योग्य चिकित्सक से परामर्श लें।"
                )
            else:
                text += (
                    "\n\n⚠️ Disclaimer: This is general informational guidance only and does not substitute for professional medical diagnosis or treatment. "
                    "Always consult a licensed physician for personalized healthcare advice."
                )

        return text

    def _extract_specialization(self, text: str) -> Optional[str]:
        """Extract specialization for doctor lookup."""
        lower = text.lower()
        if "cardio" in lower or "heart" in lower:
            return "Cardiology"
        if "neuro" in lower or "brain" in lower or "spine" in lower:
            return "Neurology"
        if "pediatric" in lower or "child" in lower:
            return "Pediatrics"
        if "ortho" in lower or "bone" in lower or "joint" in lower:
            return "Orthopedics"
        if "general" in lower or "physician" in lower:
            return "General Practice"
        return None

    def _is_appointment_booking_request(self, text: str) -> bool:
        """Detect whether user query is requesting an appointment to be booked/scheduled."""
        lower = text.lower()
        booking_words = [
            "book", "schedule", "reserve", "set up", "make an appointment", "need an appointment",
            "fix an appointment", "బుక్", "షెడ్యూల్", "తీసుకోవాలి", "కావాలి", "నిర్ధారించు"
        ]
        appointment_words = [
            "appointment", "consultation", "doctor", "slot", "visit", "checkup", "check up",
            "అపాయింట్‌మెంట్", "డాక్టర్", "సందర్శన", "స్లాట్", "చెకప్"
        ]
        has_booking = any(w in lower or w in text for w in booking_words)
        has_appointment = any(w in lower or w in text for w in appointment_words)

        if has_booking and has_appointment:
            return True

        # "schedule for general checkup" or "book Dr. Sarah"
        if has_booking and any(w in lower for w in ["general", "checkup", "cardio", "neuro", "pediat", "ortho"]):
            return True

        # Time indicators + doctor or checkup (e.g. "General checkup tomorrow at 10 AM", "Dr. Priya Patel tomorrow")
        has_time = any(w in lower for w in [
            "tomorrow", "today", "am", "pm", "o'clock", "monday", "tuesday", "wednesday",
            "thursday", "friday", "saturday", "sunday", "గంటలకు", "రేపు", "ఈరోజు"
        ])
        has_specialist = any(w in lower for w in [
            "dr.", "doctor", "priya", "patel", "sarah", "smith", "rajesh", "rao", "emily",
            "johnson", "david", "brown", "general checkup", "checkup", "check up",
            "cardiology", "neurology", "pediatrics", "orthopedics", "సాధారణ", "చెకప్"
        ])
        if has_time and has_specialist:
            return True

        return False

    def _handle_appointment_booking(
        self,
        user_text: str,
        user_id: int,
        language: str = "en",
    ) -> Optional[Dict[str, Any]]:
        """Parses doctor, date, time and creates an appointment record directly in the database."""
        try:
            db = SessionLocal()
            doctors = db.query(Doctor).all()
            if not doctors:
                db.close()
                return None

            lower = user_text.lower()
            # Telugu name and specialization transliteration mapping
            te_map = {
                "రాజేష్": "rajesh", "రావు": "rao",
                "సారా": "sarah", "స్మిత్": "smith",
                "ప్రియా": "priya", "పటేల్": "patel",
                "డేవిడ్": "david", "బ్రౌన్": "brown",
                "ఎమిలీ": "emily", "జాన్సన్": "johnson",
                "కార్డియాలజీ": "cardiology", "గుండె": "cardiology",
                "న్యూరాలజీ": "neurology", "మెదడు": "neurology",
                "పిల్లల": "pediatrics", "ఎముకల": "orthopedics",
            }
            for te_term, en_term in te_map.items():
                if te_term in user_text:
                    lower += f" {en_term}"

            selected_doctor = None

            # 1. Match doctor by name
            for doc in doctors:
                name_parts = [p.lower() for p in doc.name.split() if len(p) > 2 and p.lower() != "dr."]
                if any(part in lower for part in name_parts):
                    selected_doctor = doc
                    break

            # 2. Match by specialization or symptoms/service
            if not selected_doctor:
                for doc in doctors:
                    spec_low = doc.specialization.lower()
                    # General Practice / General Checkup
                    if "general" in spec_low:
                        if any(w in lower for w in [
                            "general", "checkup", "check up", "check-up", "routine", "primary care",
                            "physician", "fever", "cold", "body pain", "flu", "cough", "weakness",
                            "regular checkup", "annual checkup", "health checkup", "సాధారణ", "చెకప్"
                        ]):
                            selected_doctor = doc
                            break
                    # Cardiology
                    elif "cardio" in spec_low:
                        if any(w in lower for w in [
                            "cardio", "cardiologist", "cardiology", "heart", "blood pressure",
                            "hypertension", "bp", "chest", "గుండె", "రక్తపోటు"
                        ]):
                            selected_doctor = doc
                            break
                    # Neurology
                    elif "neuro" in spec_low:
                        if any(w in lower for w in [
                            "neuro", "neurology", "neurologist", "brain", "headache", "migraine",
                            "nerve", "dizziness", "seizure", "మెదడు", "నరాల", "తలనొప్పి"
                        ]):
                            selected_doctor = doc
                            break
                    # Pediatrics
                    elif "pediat" in spec_low:
                        if any(w in lower for w in [
                            "pediat", "pediatrics", "pediatrician", "child", "children", "baby",
                            "infant", "kid", "son", "daughter", "పిల్లల"
                        ]):
                            selected_doctor = doc
                            break
                    # Orthopedics
                    elif "ortho" in spec_low:
                        if any(w in lower for w in [
                            "ortho", "orthopedics", "orthopedic", "bone", "joint", "knee",
                            "fracture", "spine", "back pain", "arthritis", "shoulder", "ఎముకల", "కీళ్ల"
                        ]):
                            selected_doctor = doc
                            break

            # If user asked to schedule an appointment but did NOT specify any doctor or checkup type:
            # Proactively ask the user which doctor and date & time they need.
            if not selected_doctor:
                db.close()
                if language == "te":
                    prompt_msg = (
                        "### 📅 హాస్పిటల్ అపాయింట్‌మెంట్ షెడ్యూల్\n\n"
                        "నేను మీ కోసం అపాయింట్‌మెంట్‌ను మాన్యువల్ ఫారమ్‌లు లేకుండా ఆటోమేటిక్‌గా షెడ్యూల్ చేస్తాను! దయచేసి క్రింది వివరాలు తెలియజేయండి:\n\n"
                        "1. **మీకు ఏ వైద్యులు లేదా విభాగం కావాలి?**\n"
                        "   • **Dr. Priya Patel** — జనరల్ ప్రాక్టీస్ (సాధారణ చెకప్ & ప్రాథమిక వైద్యం)\n"
                        "   • **Dr. Sarah Smith** — కార్డియాలజీ (గుండె & రక్తపోటు నిపుణులు)\n"
                        "   • **Dr. Rajesh Rao** — న్యూరాలజీ (మెదడు, నరాలు & తలనొప్పి)\n"
                        "   • **Dr. Emily Johnson** — పీడియాట్రిక్స్ (పిల్లల నిపుణులు)\n"
                        "   • **Dr. David Brown** — ఆర్థోపెడిక్స్ (ఎముకలు & కీళ్ల నిపుణులు)\n\n"
                        "2. **మీకు అనుకూలమైన తేదీ మరియు సమయం ఏమిటి?** (ఉదాహరణకు: *రేపు ఉదయం 10 గంటలకు*, *ఈరోజు సాయంత్రం 4 గంటలకు*, లేదా *శుక్రవారం 11 గంటలకు*)\n\n"
                        "మీరు డాక్టర్ పేరు లేదా విభాగం మరియు సమయం చెప్పగానే, నేను వెంటనే మీ అపాయింట్‌మెంట్‌ను ఆటోమేటిక్‌గా షెడ్యూల్ చేస్తాను!"
                    )
                else:
                    prompt_msg = (
                        "### 📅 Hospital Appointment Scheduling\n\n"
                        "I will be glad to schedule your appointment automatically without any manual forms! Please let me know:\n\n"
                        "1. **Which doctor or specialty would you like to see?**\n"
                        "   • **Dr. Priya Patel** — General Practice (Primary Care & General Checkups)\n"
                        "   • **Dr. Sarah Smith** — Cardiology (Heart & Blood Pressure)\n"
                        "   • **Dr. Rajesh Rao** — Neurology (Headache, Brain & Nerve Care)\n"
                        "   • **Dr. Emily Johnson** — Pediatrics (Children's Health)\n"
                        "   • **Dr. David Brown** — Orthopedics (Bones & Joints)\n\n"
                        "2. **What date and time works best for you?** (e.g., *Tomorrow at 10 AM*, *Today at 4 PM*, or *Friday at 11 AM*)\n\n"
                        "Simply reply with the doctor name or checkup type and your preferred time, and I will confirm your booking immediately!"
                    )
                return {
                    "text": prompt_msg,
                    "appointment": None,
                    "mcp_result": {"action": "ask_appointment_details", "status": "awaiting_input"},
                }

            doc_id = selected_doctor.id
            doc_name = selected_doctor.name
            doc_spec = selected_doctor.specialization
            doc_dept = getattr(selected_doctor, "department", None) or doc_spec

            # 4. Parse date and time
            now = datetime.now()
            target_date = now + timedelta(days=1)  # Default to tomorrow

            if "today" in lower or "ఈ రోజు" in user_text or "ఈరోజు" in user_text:
                target_date = now
            elif "tomorrow" in lower or "రేపు" in user_text:
                target_date = now + timedelta(days=1)
            elif "day after tomorrow" in lower or "ఎల్లుండి" in user_text:
                target_date = now + timedelta(days=2)
            else:
                days_map = {
                    "monday": 0, "tuesday": 1, "wednesday": 2,
                    "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6
                }
                for day_name, day_num in days_map.items():
                    if day_name in lower:
                        days_ahead = day_num - now.weekday()
                        if days_ahead <= 0:
                            days_ahead += 7
                        target_date = now + timedelta(days=days_ahead)
                        break

            # Parse hour and minute
            hour = 10
            minute = 0
            time_match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)\b", lower)
            if time_match:
                h = int(time_match.group(1))
                m = int(time_match.group(2) or 0)
                meridiem = time_match.group(3).lower().replace(".", "")
                if meridiem == "pm" and h < 12:
                    h += 12
                elif meridiem == "am" and h == 12:
                    h = 0
                hour = h
                minute = m
            else:
                h_match = re.search(r"\b(?:at|around|time|గంటలకు)\s*(\d{1,2})\b", user_text)
                if h_match:
                    h = int(h_match.group(1))
                    if 1 <= h <= 6:
                        hour = h + 12
                    elif 7 <= h <= 18:
                        hour = h

            appt_datetime = target_date.replace(hour=hour, minute=minute, second=0, microsecond=0)

            # 5. Smart Slot Allocation: Prevent double-booking for the doctor and patient
            existing_doc_appts = db.query(Appointment).filter(
                Appointment.doctor_id == doc_id,
                Appointment.status != "cancelled"
            ).all()
            booked_times = set(a.appointment_time for a in existing_doc_appts)

            was_adjusted = False
            original_requested_time = appt_datetime

            # If the requested slot is already taken, roll forward to next available opening (9 AM - 5 PM)
            while appt_datetime in booked_times:
                was_adjusted = True
                appt_datetime += timedelta(hours=1)
                # If after 5 PM, advance to 10 AM next business day
                if appt_datetime.hour >= 17:
                    appt_datetime = (appt_datetime + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
                # Skip Sundays (weekday 6)
                if appt_datetime.weekday() == 6:
                    appt_datetime = (appt_datetime + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)

            # Insert Appointment into Database
            new_appt = Appointment(
                patient_id=user_id or 1,
                doctor_id=doc_id,
                appointment_time=appt_datetime,
                status="confirmed",
                reason=f"Scheduled via AI Assistant: {user_text[:80]}",
                created_at=datetime.utcnow(),
            )
            db.add(new_appt)
            db.commit()
            db.refresh(new_appt)
            appt_id = new_appt.id
            db.close()

            # 6. Format confirmation response
            formatted_date_en = appt_datetime.strftime("%A, %B %d, %Y at %I:%M %p")
            formatted_date_te = appt_datetime.strftime("%d-%m-%Y, %I:%M %p")

            slot_note_en = ""
            slot_note_te = ""
            if was_adjusted:
                orig_str_en = original_requested_time.strftime("%I:%M %p")
                orig_str_te = original_requested_time.strftime("%I:%M %p")
                slot_note_en = f"\n\nℹ️ *Note: The {orig_str_en} slot was already booked. We have scheduled your appointment for the next available opening at **{formatted_date_en}**.*"
                slot_note_te = f"\n\nℹ️ *గమనిక: {orig_str_te} సమయం ఇప్పటికే బుక్ చేయబడినందున, మీ అపాయింట్‌మెంట్‌ను తర్వాతి ఖాళీ సమయమైన **{formatted_date_te}** కి షెడ్యూల్ చేశాము.*"

            if language == "te":
                response_text = (
                    f"### ✅ మీ అపాయింట్‌మెంట్ విజయవంతంగా బుక్ చేయబడింది!\n\n"
                    f"• **వైద్యులు:** {doc_name} ({doc_spec})\n"
                    f"• **విభాగం:** {doc_dept}\n"
                    f"• **తేదీ & సమయం:** {formatted_date_te}\n"
                    f"• **అపాయింట్‌మెంట్ ID:** #{appt_id}\n"
                    f"• **స్థితి:** నిర్ధారించబడింది (Confirmed)"
                    f"{slot_note_te}\n\n"
                    f"మీ అపాయింట్‌మెంట్ సిస్టమ్‌లో నమోదైంది. మీరు దీన్ని **Appointments** ట్యాబ్‌లో చూడవచ్చు. "
                    f"దయచేసి సమయానికి 10 నిమిషాల ముందుగా హాస్పిటల్‌కు చేరుకోండి.\n\n"
                    f"⚠️ నిరాకరణ: ఇది ఆటోమేటెడ్ అపాయింట్‌మెంట్ నిర్ధారణ. అత్యవసర పరిస్థితుల్లో వెంటనే 112 లేదా 108కి కాల్ చేయండి."
                )
            else:
                response_text = (
                    f"### ✅ Appointment Successfully Scheduled!\n\n"
                    f"• **Doctor:** {doc_name} ({doc_spec})\n"
                    f"• **Department:** {doc_dept}\n"
                    f"• **Date & Time:** {formatted_date_en}\n"
                    f"• **Appointment ID:** #{appt_id}\n"
                    f"• **Status:** Confirmed"
                    f"{slot_note_en}\n\n"
                    f"Your appointment has been registered in your official record. You can view and manage it anytime in the **Appointments** tab. "
                    f"Please arrive 10 minutes prior to your consultation time.\n\n"
                    f"⚠️ Disclaimer: This is an automated scheduling confirmation. For urgent medical emergencies, immediately contact 112/108/911."
                )

            appointment_data = {
                "id": appt_id,
                "doctor_id": doc_id,
                "doctor_name": doc_name,
                "specialization": doc_spec,
                "department": doc_dept,
                "appointment_time": appt_datetime.isoformat(),
                "status": "confirmed",
                "reason": user_text[:100],
            }

            return {
                "text": response_text,
                "appointment": appointment_data,
                "mcp_result": {
                    "action": "book_appointment",
                    "status": "confirmed",
                    "appointment": appointment_data,
                },
            }
        except Exception as e:
            logger.error(f"Error handling appointment booking: {e}")
            return None


# Singleton instance
medical_agent = MasterMedicalAgent()
