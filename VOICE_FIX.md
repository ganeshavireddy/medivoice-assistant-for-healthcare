# Voice Listening Issue - Fix Guide

## Problem Summary
The voice assistant is not listening/transcribing audio properly. This is typically caused by:
1. Missing or incorrect environment configuration
2. Backend server not running
3. Browser microphone permissions
4. Audio format compatibility issues

## Root Cause Analysis

### 1. Missing Environment Files (FIXED)
The project was missing `.env` files for both frontend and backend. I've created:
- `medivoice/backend/.env` - Backend configuration
- `medivoice/frontend/.env` - Frontend API URL configuration
- `medivoice/.env` - Docker Compose environment variables

### 2. Backend Not Running
The FastAPI backend must be running on `http://127.0.0.1:8000` for the voice features to work.

### 3. Audio Pipeline Issues
The current implementation has two voice systems that may conflict:
- **Old System** (in `App.tsx`): Uses Web Speech API + MediaRecorder directly
- **New System** (in `VoiceAssistant.tsx`): Uses `useAudioRecorder` + `useVoiceAssistant` hooks

The new system (`VoiceAssistant`) is the recommended one.

## Quick Fix Steps

### Step 1: Start the Backend
```bash
cd medivoice/backend
# Activate virtual environment if using one
# pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Step 2: Verify Backend Health
Open browser and check: `http://127.0.0.1:8000/health`
Should return: `{"status": "healthy"}`

### Step 3: Start the Frontend
```bash
cd medivoice/frontend
npm run dev
```
Access at: `http://localhost:5173`

### Step 4: Test Voice Assistant
1. Navigate to **"Voice Assistant"** tab in the app
2. Click the **microphone button** (large circle in center)
3. Allow microphone permission when browser prompts
4. Speak clearly: "I have a headache and fever"
5. Click **Stop & Send** or wait for auto-stop
6. Response should appear and be spoken aloud

## Common Issues & Solutions

### Issue: "Microphone permission denied"
**Solution:** 
- Click the lock icon 🔒 in browser address bar
- Set Microphone to "Allow"
- Refresh the page

### Issue: "No sound detected from microphone"
**Solutions:**
- Check if microphone is muted in OS settings
- Try a different microphone in the dropdown (if available)
- Speak closer to the microphone
- Check browser console for errors (F12)

### Issue: "Transcription returns empty"
**Solutions:**
- Ensure backend is running (`http://127.0.0.1:8000/health`)
- Check browser Network tab for `/api/v1/voice/transcribe` requests
- Backend logs will show Whisper processing
- Try using the "Quick Action" buttons to test text mode first

### Issue: Backend transcription fails
**Check backend logs for:**
- `Faster-Whisper model initialized successfully.`
- `Transcription complete: '...' (lang=en, time=Xs)`
- Errors like `Whisper inference error` or `Failed to decode audio`

### Issue: "Network error while uploading speech audio"
**Solutions:**
- Verify `VITE_API_URL=http://127.0.0.1:8000` in `frontend/.env`
- Check CORS settings in `backend/app/main.py` (should allow all origins)
- Try accessing `http://127.0.0.1:8000/docs` directly

## Architecture Overview

### Frontend Recording (useAudioRecorder.ts)
```typescript
// 1. Request microphone with constraints
navigator.mediaDevices.getUserMedia({
  audio: {
    channelCount: 1,
    sampleRate: 16000,
    echoCancellation: true,
    noiseSuppression: true,
    autoGainControl: true,
  }
})

// 2. MediaRecorder captures WebM/Opus chunks
recorder.start(250) // 250ms chunks

// 3. Web Audio AnalyserNode for visualizer
analyser.getByteFrequencyData(freqBuffer)
```

### Backend Transcription (transcription_service.py)
```python
# 1. AudioProcessor validates & decodes to 16kHz PCM
# 2. Faster-Whisper transcribes with medical prompt
# 3. Google Speech Recognition fallback if Whisper fails
# 4. Returns: transcription, detected_language, processing_time
```

### Voice Chat Flow (voice.py)
```python
# POST /api/v1/voice/chat
# 1. Record user turn in session memory
# 2. Medical Agent processes with LLM
# 3. Record assistant response
# 4. Return response_text + TTS audio_url
```

## Debugging Commands

### Check Backend Logs
```bash
# Run with debug logging
cd medivoice/backend
python -m uvicorn app.main:app --reload --log-level debug
```

### Test Transcription API Directly
```bash
# Create a test WAV file
python -c "
import wave, numpy as np
t = np.linspace(0, 1, 16000)
wav = (np.sin(2*np.pi*440*t) * 10000).astype(np.int16)
with wave.open('test.wav', 'wb') as wf:
    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(16000)
    wf.writeframes(wav.tobytes())
"

# Test with curl
curl -X POST http://127.0.0.1:8000/api/v1/voice/transcribe \
  -F "file=@test.wav" \
  -F "language=en"
```

### Check Frontend Network Requests
1. Open DevTools (F12) → Network tab
2. Click microphone, speak, click stop
3. Look for `POST /api/v1/voice/transcribe` request
4. Check response status and body

## Environment Variables Required

### Backend (.env)
```env
# Required for AI features
OPENAI_API_KEY=your-key-here
# OR
GEMINI_API_KEY=your-key-here

# Voice settings
WHISPER_MODEL_SIZE=base  # tiny, base, small, medium, large
```

### Frontend (.env)
```env
VITE_API_URL=http://127.0.0.1:8000
```

## Quick Test Without Backend

If you just want to test the UI without the backend:
1. Open `frontend/dist/index.html` directly in browser
2. The old `App.tsx` voice system uses Web Speech API (browser-native)
3. This works offline but has limited accuracy and no medical agent

## Files Modified for Fix

1. **Created** `medivoice/backend/.env` - Backend configuration
2. **Created** `medivoice/frontend/.env` - Frontend API URL  
3. **Created** `medivoice/.env` - Docker Compose environment
4. **Created** `medivoice/VOICE_FIX.md` - This troubleshooting guide

## Next Steps If Still Not Working

1. **Check browser console** for specific error messages
2. **Check backend terminal** for Python tracebacks
3. **Verify PostgreSQL** is running (needed for sessions)
4. **Try Docker Compose** for guaranteed working environment:
   ```bash
   cd medivoice
   docker-compose up --build
   ```
5. **Use deployed version** at https://medivoice-frontend-44fk.onrender.com

## Support

If issues persist:
1. Share browser console errors (F12 → Console)
2. Share backend terminal logs
3. Specify: OS, Browser, Python version, Node version