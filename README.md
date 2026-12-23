# MediVoice AI – Multilingual Voice-Based Healthcare Assistant

[![Live Application](https://img.shields.io/badge/Live%20Demo-Render-46E3B7?style=for-the-badge&logo=render&logoColor=white)](https://medivoice-frontend-44fk.onrender.com)
[![Backend API](https://img.shields.io/badge/API-Operational-blue?style=for-the-badge&logo=fastapi&logoColor=white)](https://medivoice-assistant-for-healthcare-1.onrender.com)
[![Swagger Docs](https://img.shields.io/badge/API%20Docs-Swagger-85EA2D?style=for-the-badge&logo=swagger&logoColor=black)](https://medivoice-assistant-for-healthcare-1.onrender.com/docs)

> 🌐 **Live Web Application**: [https://medivoice-frontend-44fk.onrender.com](https://medivoice-frontend-44fk.onrender.com)  
> ⚡ **Backend API**: [https://medivoice-assistant-for-healthcare-1.onrender.com](https://medivoice-assistant-for-healthcare-1.onrender.com)  
> 📖 **Interactive API Documentation (Swagger)**: [https://medivoice-assistant-for-healthcare-1.onrender.com/docs](https://medivoice-assistant-for-healthcare-1.onrender.com/docs)

![MediVoice AI Logo](https://images.unsplash.com/photo-1544005127-8cf0d6eb4c4e?w=800&h=400&fit=crop)

## Project Overview

**MediVoice AI** is a full-stack, AI-powered healthcare assistant that enables patients to communicate with an intelligent system using voice or text. Built as a professional AI Engineering portfolio project, it demonstrates practical implementation of modern Generative AI technologies including Large Language Models, Retrieval-Augmented Generation (RAG), Vector Databases, and Model Context Protocol (MCP).

The application supports English and Telugu languages, allows medical report upload and explanation, facilitates doctor searches and appointment booking, and provides a voice-based conversational interface while maintaining strict healthcare security and safety standards.

---

## Problem Statement

Modern healthcare faces several challenges:
- Limited access to medical information for patients
- Language barriers, particularly for non-English speakers
- Difficulty in understanding complex medical reports
- Challenges in finding appropriate healthcare providers
- Time-consuming appointment scheduling processes
- Patients often lack context about their own medical data

MediVoice AI addresses these problems by providing an accessible, multilingual, AI-powered assistant that bridges the gap between patients and healthcare information.

---

## Features

### Core Features

1. **Secure Login & Admin Portal**: Users sign in or register first; Admin credentials (`admin@medivoice.ai` / `Admin@123`) automatically open the **AI Evaluation Dashboard**, while patients access Home, Voice Assistant, Doctors, Reports, and Appointments.
2. **Per-User Persistent Memory (`GET /api/v1/voice/history`)**: Every user's conversation turns, allergies, vitals, and lab results are persisted in SQLite (`PatientSessionState`) and restored automatically across logins.
3. **Voice, Barge-In & Text Interaction**: Captures mic speech via `MediaRecorder` + 16-bit PCM WAV + Web Speech API, with **Web Audio API barge-in** (>300 ms speech interrupts TTS and starts recording).
4. **Multilingual & Tenglish Support**: Full English, Telugu script (`\u0C00–\u0C7F`), and code-mixed Tenglish understanding with dual-language confidence-scored Google STT (`en-US` vs. `te-IN`) + Faster-Whisper offline fallback.
5. **Text-to-Speech**: Neural Edge-TTS (`en-US-JennyNeural`, `te-IN-ShrutiNeural`) with a 5s timeout, sequence guards against overlap, and Web Speech fallback.
6. **Hybrid Medical RAG**: Combines deterministic 128-dim MD5 ChromaDB embeddings with in-memory BM25 (`HybridClinicalSearchEngine`, `top_k = 5`, 1 guideline per chunk) across ACC/AHA, ADA, ATA, WHO, KDIGO, MASLD, medication safety, and emergency toxicology guides.
7. **Medical Report & 15+ Lab Biomarker Interpretation**: Interprets CBC, Lipid Panel, Kidney (`creatinine`, `eGFR`), Liver (`ALT`/`AST`), Thyroid (`TSH`), `HbA1c`, Glucose, Vitamins D/B12, Ferritin, Uric Acid, ESR/CRP, and Blood Pressure.
8. **Conversational Appointment Operations & MCP**: Specialist matching, availability checks, booking, rescheduling/time corrections, cancellation, and double-booking prevention.
9. **n8n Workflow Automation**: Two-way webhooks (`emergency_detected`, `appointment_booked`, `evaluation_completed` outbound + `POST /api/v1/integrations/n8n/webhook` inbound) with an importable template ([n8n_medivoice_workflow.json](backend/integrations/n8n_medivoice_workflow.json)) and live UI panel.
10. **Live 8-Dimension Evaluation & 158-Test CI/CD**: Tracks STT WER, 10 dB/20 dB SNR noise robustness, TTS quality, language consistency, intent recognition, response relevance, P50/P95 & stage latencies (`STT`, `RAG`, `LLM_TTFT`, `TTS`, `BARGE_IN`), and conversation continuity via **Run Live Benchmark** (`POST /api/admin/evaluate/run`) and 158 automated `pytest` cases.

### AI-Powered Features

- **Medical LLM Assistant**: Context-aware responses with safety rules and disclaimers
- **RAG with Citations**: Every knowledge-based answer includes source references and page numbers
- **Emergency Detection**: Recognizes emergency language and escalates appropriately
- **Medical Report Extraction**: Parses test names, values, units, and reference ranges
- **Grounded Responses**: Answers based on retrieved medical knowledge, not hallucinations

### Administrative Features

- **Admin Clinical Console**: Passkey-to-JWT exchange (`POST /api/v1/admin/token`) & RBAC-protected live metrics (`GET /api/v1/admin/metrics`)
- **Live Analytics**: Past appointments ledger, specialty case distribution, linear trend timeline, and consultation response latency
- **Role-Based Access Control**: Patient, Doctor, and Administrator permissions enforced server-side via JWT
- **Persistent Clinical State**: SQLite/PostgreSQL persistence for `PatientSessionState`, `ConsultationLog`, `MedicalReport`, and `Appointment` records

---

## Technology Stack

### Backend
- **Python 3.12+** - Core language
- **FastAPI** - Modern API framework
- **SQLAlchemy** - ORM for database operations
- **Uvicorn** - ASGI server
- **PostgreSQL** - Primary database
- **Alembic** - Database migrations
- **JWT** - Authentication tokens

### LLM & AI
- **OpenAI GPT API** - Primary language model
- **Gemini API** - Alternative LLM provider
- **Faster-Whisper** - Speech-to-text
- **Edge TTS** - Text-to-speech
- **LangChain** - RAG pipeline

### Vector Database & RAG
- **ChromaDB** - Vector storage and similarity search
- **Sentence Transformers** - Embedding generation
- **PDFPlumber** - PDF text extraction

### MCP (Model Context Protocol)
- **FastMCP** - Python MCP SDK
- Custom tools for hospital operations:
  - `search_doctors`
  - `get_hospital_departments`
  - `check_appointment_availability`
  - `book_appointment`
  - `search_medical_documents`
  - `get_patient_history`
  - `summarize_medical_report`
  - `get_appointment_history`

### Frontend
- **React 18** - UI library
- **Vite** - Build tool and dev server
- **TypeScript** - Type-safe development
- **Lucide React** - Icon set
- **Recharts** - Data visualization
- **Material-UI (MUI)** - Component library

### Infrastructure
- **Docker** - Containerization
- **Docker Compose** - Multi-container orchestration
- **Environment Variables** - Configuration management
- **Git & GitHub** - Version control

---

## Architecture

### System Architecture Diagram

```mermaid
graph TD
    subgraph Frontend ["React Frontend"]
        A[Landing Page] --> B[Patient Dashboard]
        B --> C[Voice Assistant]
        B --> D[Report Upload]
        B --> E[Doctor Directory]
        B --> F[Appointment Booking]
        B --> G[Appointment History]
        B --> H[Patient Profile]
    end

    subgraph Backend ["FastAPI Backend"]
        B1[Main App] --> B2[Authentication]
        B2 --> B3[Patient Routes]
        B3 --> B4[Voice Routes]
        B3 --> B5[Reports Routes]
        B3 --> B6[Doctor Routes]
        B3 --> B7[Appointment Routes]
        B3 --> B8[RAG Routes]
        B3 --> B9[MCP Routes]
    end

    subgraph RAG ["Retrieval-Augmented Generation"]
        C1[Faster-Whisper STT] --> C2[Query Embedding]
        C2 --> C3[ChromaDB Vector Store]
        C3 --> C4[Context Retrieval]
        C4 --> C5[LLM Generation]
        C5 --> C6[Response with Citations]
    end

    subgraph MCP ["Model Context Protocol Server"]
        M1[search_doctors] --> M2[get_departments]
        M3[check_availability] --> M4[book_appointment]
        M5[search_documents] --> M6[get_patient_history]
        M7[summarize_report] --> M8[get_appointment_history]
    end

    subgraph Database ["PostgreSQL Database"]
        P1[Users Table] --> P2[Patient Profiles]
        P3[Medical Reports] --> P4[Appointments]
        P5[Doctors Table] --> P6[Departments Table]
    end

    Frontend <--> Backend
    RAG <--> Backend
    MCP <--> Backend
    Database <--> Backend
```

### Data Flow Diagrams

#### Voice Workflow

```mermaid
sequenceDiagram
    participant User
    participant Frontend["React Frontend"]
    participant Backend["FastAPI Backend"]
    participant Whisper["Faster-Whisper"]
    participant LLM["LLM Service"]
    participant TTS["Edge TTS"]
    participant Database["PostgreSQL"]

    User->>Frontend: Clicks Microphone
    Frontend->>Backend: Captures audio stream
    Backend->>Whisper: Converts speech to text
    Whisper-->>Backend: Transcribed text
    Backend->>LLM: Send text with context
    LLM-->>Backend: AI response
    Backend->>TTS: Convert text to speech
    TTS-->>Backend: Audio file
    Frontend->>User: Plays audio response
```

#### RAG Workflow

```mermaid
sequenceDiagram
    participant User
    participant Frontend["React Frontend"]
    participant Backend["FastAPI Backend"]
    participant Embedder["Sentence Transformers"]
    participant Chroma["ChromaDB"]
    participant LLM["OpenAI/Gemini LLM"]
    participant Docs["Medical Documents"]

    User->>Frontend: Types question or uploads document
    Frontend->>Backend: Request processing
    Backend->>Embedder: Generate query embedding
    Embedder-->>Backend: Vector representation
    Backend->>Chroma: Search similar chunks
    Chroma-->>Backend: Relevant documents with metadata
    Backend->>LLM: Send question + grounded context
    LLM-->>Backend: Generated answer with citations
    Backend->>User: Display response with sources
```

#### MCP Tool Workflow

```mermaid
sequenceDiagram
    participant User
    participant Frontend["React Frontend"]
    participant Backend["FastAPI Backend"]
    participant MCP["MCP Server"]
    participant Database["PostgreSQL"]

    User->>Frontend: Searches for doctors
    Frontend->>Backend: API request
    Backend->>MCP: search_doctors tool
    MCP->>Database: Query doctor records
    Database-->>MCP: Doctor information
    MCP-->>Backend: Search results
    Backend->>Frontend: Display doctors
    Frontend->>User: Show doctor list
```

---

## RAG Architecture

### Document Ingestion Pipeline

```mermaid
graph LR
    subgraph Ingestion ["Document Ingestion"]
        A[Upload PDF/TXT] --> B[Validate File Type & Size]
        B --> C[Extract Text]
        C --> D[Clean & Normalize Content]
        D --> E[Split Text into Chunks]
        E --> F[Generate Embeddings]
        F --> G[Store in ChromaDB]
        G --> H[Preserve Metadata & Page Numbers]
    end

    subgraph Quality ["Quality Checks"]
        D --> D1[Remove Special Characters]
        D --> D2[Normalize Whitespace]
        D --> D3[Detect Duplicate Content]
    end
```

### Retrieval Pipeline

```mermaid
graph TD
    subgraph Query ["User Query Processing"]
        A[User Question] --> B[Generate Query Embedding]
    end

    subgraph Retrieval ["Vector Store Retrieval"]
        B --> C[Search ChromaDB]
        C --> D[Rank by Similarity]
        D --> E[Apply Relevance Filtering]
    end

    subgraph Grounding ["Context Construction"]
        E --> F[Top-K Chunks Selection]
        F --> G[Build Grounded Context]
        G --> H[Add Citations]
    end

    subgraph LLM ["LLM Generation"]
        H --> I[Send to LLM with System Prompt]
        I --> J[Generate Grounded Response]
    end
```

---

## Installation

### Prerequisites

- Python 3.12+
- Node.js 18+ (for frontend)
- PostgreSQL 15+
- Docker (optional, for containerized deployment)
- API keys for OpenAI and/or Google Gemini

### Backend Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/ganeshavireddy/medivoice-assistant-for-healthcare.git
   cd medivoice-assistant-for-healthcare
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r backend/requirements.txt
   ```

4. **Set up environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your actual values
   ```

5. **Set up PostgreSQL**
   ```bash
   createdb medivoice_db
   # Or use Docker: docker run -e POSTGRES_DB=medivoice_db -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -p 5432:5432 postgres
   ```

6. **Initialize the database**
   ```bash
   cd backend
   alembic upgrade head
   # Or manually: python -c "from backend.database import create_db_and_tables; import asyncio; asyncio.run(create_db_and_tables())"
   ```

7. **Run the backend server**
   ```bash
   uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
   ```

### Frontend Setup

1. **Install Node.js dependencies**
   ```bash
   cd frontend
   npm install
   ```

2. **Set up API base URL**
   ```bash
   # Create .env file
   VITE_API_BASE_URL=http://localhost:8000
   ```

3. **Run the frontend development server**
   ```bash
   npm run dev
   ```

   The frontend will be available at `http://localhost:5173` (default Vite port).

### Cloud Deployment (Render)

The application is deployed live on Render:

| Service | Environment | URL |
| :--- | :--- | :--- |
| **Frontend Web App** | Render Static Site | [https://medivoice-frontend-44fk.onrender.com](https://medivoice-frontend-44fk.onrender.com) |
| **Backend Web Service** | Render Docker Web Service | [https://medivoice-assistant-for-healthcare-1.onrender.com](https://medivoice-assistant-for-healthcare-1.onrender.com) |
| **Swagger API Docs** | OpenAPI / FastAPI Docs | [https://medivoice-assistant-for-healthcare-1.onrender.com/docs](https://medivoice-assistant-for-healthcare-1.onrender.com/docs) |
| **Health Check** | Status Monitoring | [https://medivoice-assistant-for-healthcare-1.onrender.com/health](https://medivoice-assistant-for-healthcare-1.onrender.com/health) |

### Docker Deployment

1. **Build and run with Docker Compose**
   ```bash
   docker-compose up --build
   ```

2. **Access the application**
   - Frontend: `http://localhost:3000`
   - Backend API: `http://localhost:8000`
   - API Documentation: `http://localhost:8000/docs`

### Docker Configuration

See `docker-compose.yml` for the complete container orchestration configuration including:
- Backend service (FastAPI + Uvicorn)
- Frontend service (Nginx + React)
- PostgreSQL database service
- ChromaDB persistent storage service

---

## API Documentation

### Authentication Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/auth/register` | Register new patient |
| POST | `/api/v1/auth/login` | Login and receive JWT token |
| GET | `/api/v1/auth/me` | Get current user information |

### Patient Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/patients/profile` | Get patient profile |
| PUT | `/api/v1/patients/profile` | Update patient profile |
| POST | `/api/v1/reports/upload` | Upload medical report |

### Doctor Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/doctors` | List doctors (filter by specialization) |
| GET | `/api/v1/doctors/{doctor_id}` | Get doctor details |
| GET | `/api/v1/doctors/departments/` | List hospital departments |

### Appointment Endpoints (JWT Required)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/appointments/` | List authenticated user's appointments (all for admin) |
| POST | `/api/v1/appointments/` | Book new appointment with slot conflict detection |
| DELETE | `/api/v1/appointments/{appointment_id}` | Cancel appointment owned by authenticated user |

### Admin Clinical Console Endpoints (Admin RBAC)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/admin/token` | Exchange admin passkey for an admin-role JWT |
| GET | `/api/v1/admin/metrics` | Live KPIs, case distribution, trend timeline, and appointments ledger |

### Voice Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/voice/transcribe` | Transcribe audio (PyAV + Google SR + Faster-Whisper fallback) |
| POST | `/api/v1/voice/speak` | Synthesize speech via Edge-TTS (5s timeout + Web Speech fallback) |
| POST | `/api/v1/voice/chat` | Process voice conversation with persistent per-user `PatientContext` |

### RAG Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/rag/ingest` | Ingest documents into knowledge base |
| POST | `/api/v1/rag/query` | Query the hybrid (ChromaDB MD5 + BM25) medical knowledge base |
| GET | `/api/v1/rag/sources` | Get available document sources |

### MCP Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/mcp/doctors` | Search doctors by specialization |
| GET | `/api/mcp/departments/` | Get hospital departments |
| GET | `/api/mcp/appointments/availability` | Check appointment availability |
| POST | `/api/mcp/appointments/book` | Book appointment (requires confirmation) |
| POST | `/api/mcp/medical-documents/search` | Search RAG knowledge base |
| POST | `/api/mcp/patient/history` | Get patient history |
| POST | `/api/mcp/reports/summarize` | Summarize medical report |
| GET | `/api/mcp/appointments/history` | Get appointment history |

Full API documentation with request/response schemas is available at `/docs` when the backend is running.

---

## Testing

### Running Tests

```bash
# From the backend directory
cd backend
PYTHONPATH=. pytest -v

# Or run the integration test suite directly
PYTHONPATH=. pytest tests/test_api.py -v
```

GitHub Actions CI (`.github/workflows/ci.yml`) automatically runs `pytest -v` and `npm ci && npm run build` on every push and pull request to `main`.

### Test Coverage

The test suite covers:
- **Authentication**: Registration, login, JWT token validation, password hashing
- **API Endpoints**: All REST endpoints with valid and invalid inputs
- **Voice Transcription**: Faster-Whisper integration tests
- **LLM Integration**: Response generation with various prompts
- **RAG Retrieval**: Vector search, similarity scoring, citation generation
- **MCP Tools**: Doctor search, appointment booking, report summarization
- **Access Control**: Role-based access verification
- **Medical Report Extraction**: Test value parsing and range checking
- **Emergency Escalation**: Emergency keyword detection and response

### Evaluation Metrics

- **RAG**: Recall@K, Precision@K, Context relevance, Faithfulness, Answer relevance
- **Voice**: Word Error Rate (WER), Response latency, Telugu transcription accuracy
- **Performance**: LLM response time, Retrieval latency, MCP tool execution time, Total conversational response time

---

## Security & Safety

### Healthcare Security Principles

MediVoice AI is designed with **privacy-by-default** principles and complies with healthcare data protection regulations:

1. **No Real Patient Data**: All development uses anonymized, synthetic data only
2. **Encryption**: sensitive data encrypted in transit (HTTPS/TLS) and at rest (database encryption)
3. **Password Hashing**: Using PBKDF2/BCrypt with secure salts
4. **Role-Based Access Control**: Patients access only their own records; doctors access authorized records
5. **JWT Authentication**: Short-lived tokens with secure signing
6. **Audit Logging**: All sensitive actions logged without PHI
7. **Session Expiration**: Automatic logout after inactivity

### Mandatory Safety Rules

- ⚠️ **Never independently diagnose diseases**
- ⚠️ **Never prescribe medications or recommend changing treatments**
- ⚠️ **Always provide clear medical disclaimers**
- ⚠️ **If emergency symptoms detected, immediately escalate to emergency services**
- ⚠️ **Never claim the system is clinically validated**
- ⚠️ **When unreliable information, say so rather than inventing**
- ⚠️ **Provide references for medical information when available**
- ⚠️ **Ask clarifying questions when necessary**
- ⚠️ **Recognize when professional medical advice is required**
- ⚠️ **Do not delay emergency escalation for an LLM response**

### Emergency Escalation

When the system detects emergency-related language (chest pain, heart attack, stroke, difficulty breathing, severe bleeding, anaphylaxis, poisoning, unconscious), it provides this exact message:

```
⚠️ EMERGENCY DETECTED: If you are experiencing a medical emergency, 
please call 911 (or your local emergency number) immediately. 
Do not wait for this assistant's response.
```

Then the system immediately directs users to emergency services without providing any further medical advice.

---

## Future Enhancements

### Planned Features

1. **Multilingual Expansion**: Add more Indian languages (Tamil, Hindi, Bengali, etc.)
2. **Medication Reminders**: Automated medication adherence notifications
3. **Integration with Wearables**: Apple Watch, Fitbit, and other health device data
4. **Telehealth Video Calls**: Integrated video consulting with real doctors
5. **Advanced Report Analysis**: AI-powered trend analysis across multiple lab reports
6. **Family/Caregiver Access**: Authorized family members can view patient summaries
7. **Medical Billing Integration**: Insurance claim assistance and billing support
8. **Analytics Dashboard**: Aggregated, anonymized population health insights

### Technical Improvements

- **Fine-tuned Medical LLM**: Domain-specific model fine-tuning for better accuracy
- **Hybrid Search**: Combine vector search with keyword search for improved retrieval
- **Real-time Embeddings**: Update vector store in real-time as new documents are added
- **Confidence Scoring**: LLM confidence indicators for generated responses
- **Audio Quality Enhancement**: Noise cancellation and audio preprocessing
- **Federated Learning**: Privacy-preserving model improvement from user interactions

---

## Project Structure

```
medivoice-ai/
├── backend/
│   ├── app/
│   │   └── main.py              # FastAPI application entry point
│   ├── config.py                # Configuration from environment variables
│   ├── database.py              # Database connection and table creation
│   ├── models/                  # SQLAlchemy models
│   │   ├── user.py
│   │   ├── patient_profile.py
│   │   ├── medical_report.py
│   │   └── appointment.py
│   │   └── doctor.py
│   ├── schemas/                 # Pydantic models for validation
│   │   ├── user.py
│   │   ├── appointment.py
│   │   ├── medical_report.py
│   │   ├── voice.py
│   │   ├── mcp.py
│   │   └── rag.py
│   ├── api/                     # REST API routers
│   │   ├── auth.py
│   │   ├── patients.py
│   │   ├── doctors.py
│   │   ├── appointments.py
│   │   ├── voice.py
│   │   └── reports.py
│   ├── ai/                      # AI services
│   │   ├── llm_service.py       # LLM communication
│   │   └── medical_agent.py     # Agent workflow orchestration
│   ├── rag/                     # Retrieval-Augmented Generation
│   │   ├── ingest.py            # Document ingestion
│   │   ├── embeddings.py        # Embedding generation
│   │   ├── retriever.py         # Vector search
│   │   └── vector_store.py      # ChromaDB interface
│   ├── mcp/                     # Model Context Protocol server
│   │   ├── server.py            # MCP tools implementation
│   │   └── tools.py             # Individual tool definitions
│   ├── security/                # Authentication and authorization
│   └── tests/                   # Pytest test suite
│
├── frontend/
│   ├── src/
│   │   ├── components/          # React components
│   │   ├── pages/               # Page components
│   │   ├── services/            # API services
│   │   ├── hooks/               # Custom React hooks
│   │   ├── context/             # React context providers
│   │   ├── styles/              # CSS/styled-components
│   │   ├── App.tsx              # Root component
│   │   └── main.tsx             # Entry point
│   ├── package.json             # npm dependencies
│   └── vite.config.ts           # Vite configuration
│
├── medical_documents/           # Trusted medical knowledge base documents
├── chroma_db/                   # Vector database persistence
├── .env.example                # Environment variables template
├── Dockerfile                  # Backend Docker configuration
├── frontend.Dockerfile         # Frontend Docker configuration
├── docker-compose.yml          # Multi-container orchestration
└── README.md                   # This file
```

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## Contact & Contributing

**Project Maintainer**: AI Engineering Team

**Contributing**: We welcome contributions! Please read the contributing guidelines and submit pull requests for bug fixes, new features, or improvements.

**Issues**: Report bugs or feature requests at the GitHub Issues page.

**Disclaimer**: MediVoice AI is an informational healthcare assistant only. It does not provide medical diagnoses, prescriptions, or treatment recommendations. Always consult qualified healthcare professionals for medical advice.
