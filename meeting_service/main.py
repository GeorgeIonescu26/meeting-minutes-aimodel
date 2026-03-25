import os
import json
import asyncio
import tempfile
from typing import Optional
from concurrent.futures import ThreadPoolExecutor

from faster_whisper import WhisperModel
from pyannote.audio import Pipeline as DiarizationPipeline
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from openai import OpenAI

from prompts import FUZIONARE_SINGLE, FUZIONARE_MULTI, GENERARE_MINUTA

# --- Config ---
VLLM_URL = os.environ.get("VLLM_URL", "http://vllm-server:8012")
MAX_FILE_MB = int(os.environ.get("MAX_FILE_MB", "500"))
HF_TOKEN = os.environ.get("HF_TOKEN", "")

app = FastAPI(title="Meeting Minutes Service")
executor = ThreadPoolExecutor(max_workers=2)

# --- Load models at startup ---
print("--- Incarcare Whisper large-v3 (1 instanta) ---")
whisper_model = WhisperModel(
    "large-v3", device="cuda", compute_type="float16", download_root="/models"
)
print("--- Whisper incarcat ---")

print("--- Incarcare pyannote speaker-diarization ---")
diarization_pipeline = DiarizationPipeline.from_pretrained(
    "pyannote/speaker-diarization-community-1",
    use_auth_token=HF_TOKEN,
)
diarization_pipeline.to({"device": "cuda"})
print("--- pyannote incarcat ---")

# vLLM client (OpenAI-compatible)
llm_client = OpenAI(base_url=f"{VLLM_URL}/v1", api_key="not-needed")


# --- Whisper transcription with word timestamps ---
def transcribe_sync(file_path: str) -> list[dict]:
    """Transcrie un fisier audio si returneaza segmente cu word timestamps."""
    segments, info = whisper_model.transcribe(
        file_path,
        language="ro",
        beam_size=5,
        vad_filter=False,
        no_speech_threshold=0.1,
        log_prob_threshold=-1.0,
        condition_on_previous_text=False,
        word_timestamps=True,
    )

    words = []
    for segment in segments:
        if segment.words:
            for w in segment.words:
                words.append({
                    "word": w.word.strip(),
                    "start": round(w.start, 2),
                    "end": round(w.end, 2),
                    "probability": round(w.probability, 3),
                })

    return words


def get_plain_text(words: list[dict]) -> str:
    """Extrage textul simplu din lista de cuvinte."""
    return " ".join(w["word"] for w in words)


# --- Diarization ---
def diarize_sync(file_path: str) -> list[dict]:
    """Ruleaza speaker diarization pe un fisier audio."""
    diarization = diarization_pipeline(file_path)
    segments = []
    for turn, _, speaker in diarization.itertracks(yield_label=True):
        segments.append({
            "start": round(turn.start, 2),
            "end": round(turn.end, 2),
            "speaker": speaker,
        })
    return segments


# --- LLM calls ---
def call_llm(prompt: str) -> str:
    """Trimite un prompt la vLLM si returneaza raspunsul."""
    response = llm_client.chat.completions.create(
        model="QuantTrio/Qwen3.5-27B-AWQ",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=16384,
        temperature=0.3,
    )
    return response.choices[0].message.content


def fuse_transcriptions(
    transcriptions: list[str],
    diarization_segments: list[dict],
    participanti: list[str] | None = None,
) -> str:
    """Fuzioneaza transcrierile si atribuie vorbitorii folosind LLM."""
    diarizare_text = json.dumps(diarization_segments, ensure_ascii=False, indent=2)

    participanti_info = ""
    if participanti:
        participanti_info = f"Participanții cunoscuți sunt: {', '.join(participanti)}. Încearcă să atribui numele reale vorbitorilor dacă e posibil."

    if len(transcriptions) == 1:
        prompt = FUZIONARE_SINGLE.format(
            transcriere=transcriptions[0],
            diarizare=diarizare_text,
            participanti_info=participanti_info,
        )
    else:
        transcrieri_text = ""
        for i, t in enumerate(transcriptions):
            transcrieri_text += f"\n--- TRANSCRIERE {i+1} (microfon {i+1}) ---\n{t}\n"

        prompt = FUZIONARE_MULTI.format(
            numar_transcrieri=len(transcriptions),
            transcrieri_text=transcrieri_text,
            diarizare=diarizare_text,
            participanti_info=participanti_info,
        )

    return call_llm(prompt)


def generate_minutes(sedinta_text: str) -> str:
    """Genereaza minuta sedintei din transcrierea definitiva."""
    prompt = GENERARE_MINUTA.format(sedinta=sedinta_text)
    return call_llm(prompt)


# --- Endpoints ---
@app.post("/sedinta/proceseaza")
async def proceseaza_sedinta(
    sedinta_id: str = Form(...),
    files: list[UploadFile] = File(...),
    participanti: Optional[str] = Form(None),
):
    """
    Pipeline complet: primeste fisiere audio, returneaza sedinta + minuta.

    - sedinta_id: identificator unic
    - files: 1 sau mai multe fisiere audio
    - participanti: JSON array optional, ex: '["Ionescu George", "Barbu Vladut"]'
    """
    if not files:
        raise HTTPException(status_code=400, detail="Niciun fisier trimis.")

    # Parse participanti
    participanti_list = None
    if participanti:
        try:
            participanti_list = json.loads(participanti)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Format invalid pentru participanti (trebuie JSON array).")

    # Validate file sizes
    for f in files:
        if f.size and f.size > MAX_FILE_MB * 1024 * 1024:
            raise HTTPException(
                status_code=413,
                detail=f"Fisierul {f.filename} depaseste limita de {MAX_FILE_MB}MB.",
            )

    # Save files to temp
    tmp_paths = []
    try:
        for f in files:
            suffix = os.path.splitext(f.filename or "audio")[1] or ".wav"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(await f.read())
                tmp_paths.append(tmp.name)

        loop = asyncio.get_event_loop()

        # Pas 1: Whisper — transcrie fiecare fisier
        print(f"[{sedinta_id}] Pas 1: Transcriere Whisper ({len(tmp_paths)} fisiere)")
        transcriptions_words = []
        for i, path in enumerate(tmp_paths):
            words = await loop.run_in_executor(executor, transcribe_sync, path)
            transcriptions_words.append(words)
            print(f"  [{sedinta_id}] Fisier {i+1}/{len(tmp_paths)}: {len(words)} cuvinte")

        transcriptions_text = [get_plain_text(w) for w in transcriptions_words]

        # Pas 2: Diarization — pe cel mai lung fisier
        longest_idx = max(range(len(tmp_paths)), key=lambda i: os.path.getsize(tmp_paths[i]))
        print(f"[{sedinta_id}] Pas 2: Diarization pe fisierul {longest_idx+1}")
        diarization_segments = await loop.run_in_executor(
            executor, diarize_sync, tmp_paths[longest_idx]
        )
        speakers = sorted(set(s["speaker"] for s in diarization_segments))
        print(f"  [{sedinta_id}] {len(diarization_segments)} segmente, {len(speakers)} vorbitori: {speakers}")

        # Pas 3: LLM — fuzionare transcrieri + atribuire vorbitori
        print(f"[{sedinta_id}] Pas 3: LLM fuzionare")
        sedinta_text = await loop.run_in_executor(
            executor,
            fuse_transcriptions,
            transcriptions_text,
            diarization_segments,
            participanti_list,
        )
        print(f"  [{sedinta_id}] Sedinta: {len(sedinta_text)} caractere")

        # Pas 4: LLM — generare minuta
        print(f"[{sedinta_id}] Pas 4: LLM generare minuta")
        minuta_text = await loop.run_in_executor(executor, generate_minutes, sedinta_text)
        print(f"  [{sedinta_id}] Minuta: {len(minuta_text)} caractere")

        # Extract date if mentioned
        data = None
        for line in minuta_text.split("\n"):
            line_lower = line.lower().strip()
            if line_lower.startswith("data:") or line_lower.startswith("data "):
                data = line.split(":", 1)[-1].strip() if ":" in line else None
                break

        print(f"[{sedinta_id}] DONE")

        return JSONResponse(content={
            "sedinta": sedinta_text,
            "minuta": minuta_text,
            "data": data,
            "vorbitori": speakers,
        })

    finally:
        # Cleanup temp files
        for path in tmp_paths:
            try:
                os.remove(path)
            except OSError:
                pass


@app.get("/health")
async def health():
    """Status modele."""
    vllm_ok = False
    try:
        models = llm_client.models.list()
        vllm_ok = len(models.data) > 0
    except Exception:
        pass

    return {
        "status": "ok",
        "whisper": "loaded",
        "diarization": "loaded",
        "vllm": "connected" if vllm_ok else "unavailable",
        "max_file_mb": MAX_FILE_MB,
    }
