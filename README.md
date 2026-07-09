# Medical AI Screening + Doctor Consultation Platform

React + FastAPI + SQLite platform for AI-assisted medical image screening, AI Q&A, and real doctor consultation.

## Architecture

- `frontend/`: React + Vite dashboard
- `backend/`: FastAPI API
- `backend/database.py`: SQLAlchemy SQLite models
- `backend/auth.py`: JWT login/signup
- `backend/services/`: modality classifier, disease routing, VLM, AI chat, doctor consultation
- `models/Classification-model/`: ONNX modality classifier
- `models/{CT-scan,ECG,MRI,Skin,X-ray}/`: disease model folders

## Backend Setup

```powershell
cd D:\Medical_Project
venv\Scripts\activate
pip install -r requirements.txt
```

## Frontend Setup

```powershell
cd D:\Medical_Project\frontend
npm install
```

## .env Setup

Create or update `D:\Medical_Project\.env`:

```env
JWT_SECRET=change_this_secret
VLM_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
MODALITY_CONFIDENCE_THRESHOLD=0.75
```

The Gemini API key is used only by the FastAPI backend. It is never sent to the React frontend.

## Gemini Setup

1. Go to Google AI Studio.
2. Create a Gemini API key.
3. Add it to `D:\Medical_Project\.env`:

```env
VLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

4. Restart the backend after changing `.env`.

## Run Backend

```powershell
cd D:\Medical_Project
venv\Scripts\activate
cd backend
uvicorn main:app --reload
```

Health:

```text
http://localhost:8000/health
```

## Run Frontend

```powershell
cd D:\Medical_Project\frontend
npm run dev
```

Open:

```text
http://localhost:5173
```

## Create Accounts

Patient:

1. Open the frontend.
2. Choose Signup.
3. Select role `Patient`.
4. Upload images and ask AI/doctor questions.

Doctor:

1. Open the frontend.
2. Choose Signup.
3. Select role `Doctor`.
4. Add specialization/license details if available.
5. Login to view pending consultation requests.

## Test Prediction

1. Login as a patient.
2. On `Start Your Screening`, answer `Do you have medical images or reports?`.
3. Choose `Yes, Upload Image/Report`.
4. Upload an image.
5. Optionally enter symptoms and report text.
6. Click Analyze.
7. If modality confidence is below threshold, choose the verified modality and analyze again.

## Initial Symptom Screening

If the patient does not have images or reports:

1. Login as a patient.
2. On `Start Your Screening`, choose `No, Describe Symptoms`.
3. Enter symptoms/query, optional age, gender, and duration.
4. Submit to Gemini 2.5 Flash pre-screening.

The endpoint is:

```text
POST /pre-screening-query
```

Request:

```json
{
  "query": "I have chest pain and breathing difficulty",
  "age": "35",
  "gender": "male",
  "duration": "2 days"
}
```

Supported scope:

- X-ray related diseases/problems
- MRI related diseases/problems
- CT scan related diseases/problems
- ECG related diseases/problems
- Skin cancer or suspicious skin lesion concerns

Out-of-scope examples such as abdominal pain, dental pain, eye problems, pregnancy, kidney/liver/ENT/mental health concerns return:

```text
This concern is outside the supported scope of VaidyaVision. Please consult a licensed doctor for proper evaluation.
```

## Test Modality Classifier

```powershell
cd D:\Medical_Project
venv\Scripts\activate
python backend/test_modality_classifier.py --image path\to\image.jpg
```

## Full Pipeline

1. Patient logs in.
2. Patient first answers whether they have images/reports.
3. If no images/reports, Gemini pre-screening suggests whether a supported test may be relevant.
4. If images/reports are available, patient uploads image.
5. Backend runs ONNX modality classifier:
   - `ct`
   - `ecg`
   - `mri`
   - `other`
   - `skin`
   - `xray`
6. `other` stops with unsupported-image message.
7. Low confidence asks for manual verification.
8. Supported modality routes to disease model folder.
9. Disease services prefer ONNX; if unavailable or unmapped, fallback mode is returned:
   `Model fallback mode: disease model inference not configured.`
10. Evidence JSON is created.
11. Medical explanation generation uses Gemini 2.5 Flash.
12. If Gemini fails, the backend returns a safe template response with:
   `Gemini response unavailable. Showing basic AI screening explanation.`
13. Case is saved to SQLite.
14. Patient can ask Gemini-powered AI follow-up questions using the case evidence and previous explanation.
15. Patient can request real doctor review.
16. Doctor logs in, opens pending cases, reviews image/context/model output, writes a reply, and can close the case.
17. Patient sees doctor replies in case history.

## Agent Progress Tracker

During image analysis, VaidyaVision shows an `AI Agent Pipeline Progress` card. It tracks:

1. Upload Agent
2. Preprocessing Agent
3. Modality Classification Agent
4. Model Router Agent
5. Disease Detection Agent
6. Evidence Fusion Agent
7. Medical VLM Agent
8. Result Generation Agent

The frontend shows optimistic live progress while `/predict` is running, then replaces it with backend `agent_progress` from the final response. This helps patients understand how the image moves from upload to preprocessing, modality classifier, routed disease model, evidence fusion, Gemini VLM explanation, and final saved result.

## Main API

- `POST /auth/signup`
- `POST /auth/login`
- `GET /auth/me`
- `POST /predict`
- `POST /pre-screening-query`
- `POST /ai-chat`
- `POST /doctor/request`
- `POST /doctor/accept`
- `POST /doctor/chat/send`
- `GET /doctor/chat/{consultation_id}`
- `GET /doctor/pending-consultations`
- `GET /patient/consultations`
- `POST /doctor/close`
- `GET /doctor/pending-cases`
- `GET /doctor/case/{case_id}`
- `POST /doctor/reply`
- `GET /patient/cases`
- `GET /patient/case/{case_id}`
- `GET /health`

JWT is stored in `localStorage` for demo use. Doctor endpoints require doctor role. Patient endpoints require patient role.

## Real Doctor Chat Workflow

Doctor consultation is now a human-only chat thread.

Rules:

- One active consultation per patient and case.
- Repeated `Ask Real Doctor` messages for the same open case do not create duplicate pending requests.
- Additional patient messages are appended to the existing thread.
- Doctor dashboard shows unique pending consultation threads.
- Any available doctor can accept a pending consultation.
- After acceptance, patient and doctor can continue chatting in one timeline.
- Doctor replies are stored exactly as written and do not use Gemini.
- Closed consultations are read-only for patients.
- Patient and doctor both use the same `consultation_id`.
- Messages are stored in the shared `doctor_chat_messages` table.
- The React `DoctorChat` component fetches `/doctor/chat/{consultation_id}` and polls every 3 seconds.
- Sending a message uses `POST /doctor/chat/send` and immediately refreshes the same shared thread.

Flow:

1. Patient opens a case detail.
2. Patient uses the `Real Doctor Chat` section.
3. Backend creates or reuses the active consultation thread.
4. Doctor opens pending consultations and clicks `Accept & Review`.
5. Doctor and patient exchange messages through the same `DoctorChat` component.
6. Patient messages appear on the doctor side after polling.
7. Doctor messages appear on the patient side after polling.
8. Doctor closes the consultation with `/doctor/close`.

## Test Gemini Responses

1. Restart backend:

```powershell
cd D:\Medical_Project
venv\Scripts\activate
cd backend
uvicorn main:app --reload
```

2. Login as a patient in the frontend.
3. Run an image analysis to test `/predict`.
4. Open the saved case and ask a follow-up question to test `/ai-chat`.

Real doctor replies do not use Gemini. They are stored exactly as the doctor writes them.

## Medical Disclaimer

This tool is for AI-assisted screening only and not a final diagnosis. Consult a licensed doctor.
