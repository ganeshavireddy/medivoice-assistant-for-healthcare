"""
MediVoice AI - Voice API Endpoints

Handles speech-to-text, text-to-speech, and voice conversation flow with Edge-TTS and Whisper.
"""

from fastapi import APIRouter, UploadFile, File, Form, WebSocket, BackgroundTasks, Response, HTTPException, Query, Depends
from fastapi.responses import FileResponse, StreamingResponse
from schemas import TranscribeRequest, TranscribeResponse, SpeakRequest, SpeakResponse, VoiceChatRequest, VoiceChatResponse
from config import settings, API_V1_PREFIX
from ai.medical_agent import medical_agent
from security import get_optional_user
from database import SessionLocal, ConsultationLog, StageLatencyLog
import hashlib
import os
import time
import uuid
import tempfile
import asyncio
import re
import io
import logging
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

router = APIRouter(prefix=f"{API_V1_PREFIX}/voice", tags=["Voice"])

# Directory for storing generated audio clips
AUDIO_CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "audio_cache")
os.makedirs(AUDIO_CACHE_DIR, exist_ok=True)

# Lazy-loaded whisper model
_whisper_model = None


def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        try:
            from faster_whisper import WhisperModel
            # 'tiny' or 'base' are fast on CPU
            _whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
        except Exception as e:
            logger.warning(f"WhisperModel initialization failed: {e}")
            _whisper_model = False
    return _whisper_model if _whisper_model is not False else None


def clean_text_for_speech(text: str) -> str:
    """Clean markdown, bullets, emojis, and symbols so TTS sounds natural and clear."""
    if not text:
        return ""
    
    # Remove markdown headers like '### 1. Understanding your symptoms'
    cleaned = re.sub(r"#{1,6}\s*(\d+\.?\s*)?", r"\1", text)
    # Remove markdown bold/italic
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"\*([^*]+)\*", r"\1", cleaned)
    # Remove bullet markers
    cleaned = re.sub(r"^[•\-\*]\s*", "", cleaned, flags=re.MULTILINE)
    # Remove emojis and special status icons
    cleaned = re.sub(r"[🚨⚠️ℹ️•—–✓🩺❤️]", " ", cleaned)
    # Remove URLs
    cleaned = re.sub(r"http\S+", "", cleaned)
    # Replace multiple newlines or spaces with single punctuation/space
    cleaned = re.sub(r"\n+", ". ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def get_voice_for_language(language: str) -> str:
    """Select the best Edge-TTS voice based on language code."""
    lang_lower = (language or "en").lower()
    if "te" in lang_lower:
        return "te-IN-ShrutiNeural"
    elif "hi" in lang_lower:
        return "hi-IN-SwaraNeural"
    else:
        return "en-US-JennyNeural"


async def generate_audio_bytes(text: str, language: str = "en") -> bytes:
    """Generate MP3 audio bytes using edge_tts."""
    import edge_tts
    
    clean_text = clean_text_for_speech(text)
    if not clean_text:
        clean_text = "I have received your request."
    
    # Cap text length for voice synthesis while keeping at least a meaningful sentence
    if len(clean_text) > 750:
        truncated = clean_text[:750]
        last_period = truncated.rfind(".")
        if last_period > 200:
            clean_text = truncated[: last_period + 1]
        else:
            clean_text = truncated.rsplit(" ", 1)[0] + "."
        
    voice = get_voice_for_language(language)
    communicate = edge_tts.Communicate(clean_text, voice)

    async def _collect_tts() -> bytes:
        audio_stream = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_stream.write(chunk["data"])
        audio_stream.seek(0)
        return audio_stream.read()

    return await asyncio.wait_for(_collect_tts(), timeout=5.0)


def decode_audio_to_pcm(content: bytes) -> bytes:
    """
    Decodes any audio container (WebM, OGG, WAV, MP4, AAC) into standard
    16kHz 16-bit Mono PCM bytes using PyAV.
    """
    try:
        import av
        inp = io.BytesIO(content)
        container = av.open(inp)
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        pcm_chunks = []
        for frame in container.decode(audio=0):
            resampled_frames = resampler.resample(frame)
            for r_frame in resampled_frames:
                pcm_chunks.append(r_frame.to_ndarray().tobytes())
        return b"".join(pcm_chunks)
    except Exception as e:
        logger.warning(f"Audio decoding notice: {e}")
        return b""


def _pcm_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw 16-bit mono PCM bytes in a standard RIFF/WAV container."""
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _transcribe_with_whisper(audio_bytes: bytes, language: str = "en") -> str:
    """Offline fallback transcription using Faster-Whisper."""
    model = get_whisper_model()
    if not model or not audio_bytes:
        return ""
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name
        lang_code = "te" if (language or "").lower().startswith("te") else (
            "hi" if (language or "").lower().startswith("hi") else "en"
        )
        segments, _info = model.transcribe(tmp_path, language=lang_code, beam_size=3, vad_filter=True)
        text = " ".join(seg.text.strip() for seg in segments if seg.text).strip()
        if not text:
            segments_no_vad, _ = model.transcribe(tmp_path, language=lang_code, beam_size=3, vad_filter=False)
            text = " ".join(seg.text.strip() for seg in segments_no_vad if seg.text).strip()
        return text
    except Exception as e:
        logger.debug(f"Whisper transcription notice: {e}")
        return ""
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except Exception:
                pass


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe_audio(
    file: UploadFile = File(...),
    language: str = Form("en"),
):
    """
    Transcribes spoken audio into text. Supports WAV, WebM, OGG, MP4, AAC
    via PyAV/PCM decoding, Google Speech Recognition, and Faster-Whisper offline fallback.
    """
    t_stt = time.perf_counter()
    content = await file.read()
    transcription = ""
    lang_code = (language or "en").lower()
    detected_lang = "te" if lang_code.startswith("te") else ("hi" if lang_code.startswith("hi") else "en")

    lang_locale_map = {"en": "en-US", "te": "te-IN", "hi": "hi-IN"}
    primary_lang = lang_locale_map.get(detected_lang, "en-US")
    secondary_lang = "en-US" if detected_lang != "en" else "te-IN"

    # 1. Decode to 16kHz mono PCM if possible (handles WebM, OGG, MP4, WAV)
    pcm_bytes = decode_audio_to_pcm(content)
    peak_amp = 0
    if pcm_bytes:
        try:
            import struct
            n_s = len(pcm_bytes) // 2
            if n_s > 0:
                samples = struct.unpack(f"<{n_s}h", pcm_bytes[: n_s * 2])
                peak_amp = max((abs(s) for s in samples), default=0)
                # Normalize quiet mic recordings (keep silence/floor untouched)
                if 80 < peak_amp < 12000:
                    gain = min(20.0, 22000.0 / peak_amp)
                    norm_samples = [max(-32768, min(32767, int(s * gain))) for s in samples]
                    pcm_bytes = struct.pack(f"<{n_s}h", *norm_samples)
        except Exception as norm_err:
            logger.debug(f"PCM normalization notice: {norm_err}")

    logger.info(f"STT input: bytes={len(content)}, pcm_bytes={len(pcm_bytes)}, peak_amp={peak_amp}, lang={detected_lang}")

    def _google_stt_with_conf(rec, audio_obj, loc: str):
        try:
            raw = rec.recognize_google(audio_obj, language=loc, show_all=True)
            if isinstance(raw, dict) and raw.get("alternative"):
                best = raw["alternative"][0]
                return (best.get("transcript", "").strip(), float(best.get("confidence", 0.75)))
        except Exception as err:
            logger.debug(f"Google STT ({loc}) notice: {err}")
        return ("", 0.0)

    if pcm_bytes:
        try:
            import speech_recognition as sr
            r = sr.Recognizer()
            audio_data = sr.AudioData(pcm_bytes, 16000, 2)
            t1, c1 = _google_stt_with_conf(r, audio_data, primary_lang)
            transcription = t1
            # If primary is English and confidence is moderate/low (e.g. user spoke Telugu while EN toggle is active),
            # also check Telugu (te-IN) and pick the higher-confidence transcript.
            if not transcription or (primary_lang == "en-US" and c1 < 0.88):
                t2, c2 = _google_stt_with_conf(r, audio_data, secondary_lang)
                if t2 and (not transcription or c2 > c1 + 0.02):
                    transcription = t2
                    detected_lang = "en" if secondary_lang == "en-US" else "te"
        except Exception as e:
            logger.debug(f"PCM transcription error: {e}")

    # 2. Fallback: Try reading raw file directly via sr.AudioFile (works for standard WAV/AIFF/FLAC)
    if not transcription and content:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(content)
                tmp_path = tmp.name
            import speech_recognition as sr
            r = sr.Recognizer()
            with sr.AudioFile(tmp_path) as source:
                audio_data = r.record(source)
                try:
                    transcription = r.recognize_google(audio_data, language=primary_lang)
                except Exception:
                    transcription = r.recognize_google(audio_data, language=secondary_lang)
                    detected_lang = "en" if secondary_lang == "en-US" else "te"
        except Exception as e:
            logger.debug(f"Temporary file AudioFile transcription notice: {e}")
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass

    # 3. Offline Fallback: Faster-Whisper (works even if Google Speech API is unreachable)
    # Guard against Whisper hallucinating subtitles on silent/pure-noise clips (Case 99)
    if not transcription and content:
        if pcm_bytes and peak_amp < 120:
            transcription = ""
        else:
            whisper_input = _pcm_to_wav_bytes(pcm_bytes, 16000) if pcm_bytes else content
            transcription = _transcribe_with_whisper(whisper_input, detected_lang)

    hallucination_phrases = {
        "thank you for watching", "thanks for watching", "subscribe", "thank you.", "you", "bye.", "mbc news",
    }
    if transcription and transcription.strip().lower().rstrip("!.") in hallucination_phrases:
        transcription = ""

    stt_latency_ms = max(1, int((time.perf_counter() - t_stt) * 1000))
    try:
        with SessionLocal() as db:
            db.add(StageLatencyLog(stage="stt", latency_ms=stt_latency_ms))
            db.commit()
    except Exception:
        pass

    logger.info(f"Transcribed audio: '{transcription}' (lang={detected_lang}, stt_ms={stt_latency_ms})")
    return {"transcription": transcription, "language": detected_lang, "stt_latency_ms": stt_latency_ms}


@router.post("/speak")
async def speak_text(request: dict):
    """
    Generate speech using Edge-TTS.
    Accepts JSON with 'text' and optional 'language'.
    Returns cached audio file URL and direct playback metadata.
    """
    text = request.get("text", "")
    language = request.get("language", "en")
    
    t_tts = time.perf_counter()
    try:
        audio_bytes = await generate_audio_bytes(text, language)
        tts_synthesis_ms = max(1, int((time.perf_counter() - t_tts) * 1000))
        try:
            with SessionLocal() as db:
                db.add(StageLatencyLog(stage="tts", latency_ms=tts_synthesis_ms))
                db.commit()
        except Exception:
            pass
        filename = f"speech_{uuid.uuid4().hex[:12]}.mp3"
        filepath = os.path.join(AUDIO_CACHE_DIR, filename)

        with open(filepath, "wb") as f:
            f.write(audio_bytes)

        return {
            "message": "Speech generated successfully",
            "audio_url": f"{API_V1_PREFIX}/voice/audio/{filename}",
            "text": text,
            "language": language,
            "bytes_length": len(audio_bytes),
            "tts_synthesis_ms": tts_synthesis_ms,
        }
    except Exception as e:
        logger.error(f"TTS generation error: {e}")
        return {
            "message": f"TTS generation error: {str(e)}",
            "audio_url": None,
            "text": text,
            "language": language,
        }


@router.get("/stream_speech")
@router.post("/stream_speech")
async def stream_speech(
    text: str = Query(..., description="Text to speak"),
    language: str = Query("en", description="Language code (en or te)")
):
    """
    Stream MP3 audio directly for instant HTML5 <audio> playback.
    """
    try:
        audio_bytes = await generate_audio_bytes(text, language)
        return Response(content=audio_bytes, media_type="audio/mpeg")
    except Exception as e:
        logger.error(f"Stream speech error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/audio/{filename}")
async def get_audio_file(filename: str):
    """Serve cached audio file."""
    filepath = os.path.join(AUDIO_CACHE_DIR, filename)
    if os.path.exists(filepath):
        return FileResponse(filepath, media_type="audio/mpeg")
    raise HTTPException(status_code=404, detail="Audio file not found")


@router.get("/history")
async def get_voice_history(
    session_id: Optional[str] = Query(default=None),
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Return persisted conversation turns and patient context for the logged-in user."""
    if current_user and current_user.get("id"):
        user_id = int(current_user["id"])
    elif session_id:
        user_id = 100000 + (int(hashlib.md5(str(session_id).encode("utf-8")).hexdigest()[:8], 16) % 900000)
    else:
        user_id = 1

    ctx = medical_agent.state_manager.get_context(user_id)
    return {
        "user_id": user_id,
        "turns": list(ctx.turns),
        "patient_state": ctx.to_dict(),
    }


@router.post("/chat")
async def voice_chat(
    request: dict,
    background_tasks: BackgroundTasks,
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_user),
):
    """Process voice conversation with Master Medical Agent (isolated per user/session)."""
    user_message = request.get("message", "")
    language = request.get("language", "en")

    if current_user and current_user.get("id"):
        user_id = int(current_user["id"])
    elif request.get("session_id"):
        sid = str(request["session_id"])
        user_id = 100000 + (int(hashlib.md5(sid.encode("utf-8")).hexdigest()[:8], 16) % 900000)
    else:
        user_id = int(request.get("user_id", 1))

    started = time.perf_counter()
    try:
        result = await medical_agent.process_user_input(
            user_id=user_id,
            user_input=user_message,
            language=language,
        )
        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
        try:
            intents = result.get("intents") or (result.get("intent") or {}).get("intents") or []
            specialty = "Emergency" if result.get("is_emergency") else (
                intents[0].replace("_", " ").title() if intents else "General Practice"
            )
            with SessionLocal() as db:
                db.add(ConsultationLog(
                    patient_id=user_id,
                    specialty=specialty[:100],
                    is_emergency=bool(result.get("is_emergency", False)),
                    response_time_ms=elapsed_ms,
                ))
                stage_lat = result.get("stage_latencies") or {}
                if stage_lat.get("rag_retrieval_ms"):
                    db.add(StageLatencyLog(stage="rag", latency_ms=int(stage_lat["rag_retrieval_ms"])))
                if stage_lat.get("llm_ttft_ms"):
                    db.add(StageLatencyLog(stage="llm_ttft", latency_ms=int(stage_lat["llm_ttft_ms"])))
                db.commit()
        except Exception:
            pass

        return {
            "response_text": result.get("response_text", f"Processed: {user_message}"),
            "language": language,
            "requires_tts": True,
            "citations": result.get("citations", []),
            "mcp_result": result.get("mcp_result"),
            "patient_state": result.get("patient_state"),
            "is_emergency": result.get("is_emergency", False),
            "booked_appointment": result.get("booked_appointment"),
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {
            "response_text": "I apologize, but I am having trouble processing that medical request. Please consult a licensed physician or emergency services if urgent.",
            "language": language,
            "requires_tts": True,
            "error": str(e),
        }
