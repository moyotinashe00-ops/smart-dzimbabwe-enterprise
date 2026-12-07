import os
import re
import json
from decimal import Decimal, InvalidOperation
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

import importlib
from pydantic import BaseModel
try:
    from google import genai
    from google.genai import types
except ImportError:  # AI features degrade to the keyword fallbacks below
    genai = None
    types = None

# 1. Initialize Gemini Client
gemini_api_key = os.environ.get("GEMINI_API_KEY", "").strip()
gemini_client = None
if gemini_api_key and genai is not None:
    try:
        gemini_client = genai.Client(api_key=gemini_api_key)
    except Exception:
        gemini_client = None


def get_gemini_client():
    global gemini_client
    if gemini_client is not None:
        return gemini_client
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key and genai is not None:
        try:
            gemini_client = genai.Client(api_key=api_key)
        except Exception:
            gemini_client = None
    return gemini_client


# Backward-compatibility alias for Groq client callers if any remain
def get_groq_client():
    return None


# 2. Initialize the lightweight Hugging Face embedding model
embedding_model = None
try:
    _st_module = importlib.import_module("sentence_transformers")
    _SentenceTransformer = getattr(_st_module, "SentenceTransformer", None)
    if _SentenceTransformer:
        embedding_model = _SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
except Exception:
    embedding_model = None

np = None
try:
    np = importlib.import_module("numpy")
except Exception:
    np = None

cosine_similarity = None
try:
    _sklearn_pairwise = importlib.import_module("sklearn.metrics.pairwise")
    cosine_similarity = getattr(_sklearn_pairwise, "cosine_similarity", None)
except Exception:
    cosine_similarity = None


# Define strict JSON structures using Pydantic
class StorefrontSchema(BaseModel):
    name: str
    description: str
    price_usd: float
    category: str


class ModerationSchema(BaseModel):
    is_safe: bool
    is_spam: bool
    sentiment: str
    reasoning: str


def _call_gemini_with_fallback(client, contents, response_schema, preferred_model="gemini-3.6-flash", temperature=0.1):
    """Helper that invokes Gemini with specified schema, falling back to 3.6 if 2.5 is unavailable."""
    target_model = os.environ.get("GEMINI_MODEL", preferred_model).strip() or preferred_model
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=response_schema,
        temperature=temperature,
    )
    try:
        return client.models.generate_content(
            model=target_model,
            contents=contents,
            config=config,
        )
    except Exception as exc:
        err = str(exc).lower()
        if target_model != "gemini-3.6-flash" and ("404" in err or "not available" in err or "not_found" in err):
            return client.models.generate_content(
                model="gemini-3.6-flash",
                contents=contents,
                config=config,
            )
        raise


class VoiceOnboardingAI:
    """Handles the full audio-to-storefront pipeline using Gemini Multimodal."""

    @staticmethod
    def process_operator_audio(audio_file_path: str) -> dict:
        """
        Gemini ingests raw Shona/Ndebele audio, translates it, and extracts 
        structured JSON in one shot, replacing the Whisper -> LLM two-step process.
        """
        client = gemini_client or get_gemini_client()
        if not client:
            raise ValueError("GEMINI_API_KEY is not configured or invalid.")

        # Upload the audio file to Google's generative AI storage
        audio_file = client.files.upload(file=audio_file_path)

        prompt = """
        You are an AI assistant helping rural Zimbabwean tourism operators build digital storefronts.
        Listen to this audio file (which may be spoken in Shona, Ndebele, or English).
        Translate the intent and extract the details into the requested JSON schema:
        - name: Infer a good business name if not explicitly stated.
        - description: Write a polished, professional 2-sentence description of the service/craft in English.
        - price_usd: Extract the numeric price. If none, output 0.
        - category: Classify strictly as 'Homestay', 'Guide', 'Artisan', or 'Cultural Experience'.
        """

        # Generate the structured storefront profile
        response = client.models.generate_content(
            model="gemini-3.6-flash",
            contents=[audio_file, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=StorefrontSchema,
                temperature=0.1,
            ),
        )

        storefront_data = json.loads(response.text)

        # Vectorize the description for the Devolution Demand Routing Engine
        if embedding_model:
            embedding = embedding_model.encode([storefront_data["description"]])[0]
            storefront_data["vector_embedding"] = embedding.tolist()
        else:
            storefront_data["vector_embedding"] = _fallback_vectorize(storefront_data["description"])

        return storefront_data


class AIModerationEngine:
    """Zero-shot classification for guest reviews to protect rural operators."""

    @staticmethod
    def analyze_guest_review(review_text: str) -> dict:
        if not review_text or not review_text.strip():
            return {
                "is_safe": True,
                "is_spam": False,
                "sentiment": "neutral",
                "reasoning": "Empty review text passed default checks.",
            }

        client = gemini_client or get_gemini_client()
        if client:
            try:
                prompt = f"""
                You are the automated safety and quality moderator for Smart Dzimbahwe.
                Analyze the following guest review and evaluate it according to the schema.
                - is_safe: false if it contains hate speech, profanity, or obvious scams.
                - is_spam: true if it's promoting unrelated products, crypto, or telegram links.
                - sentiment: must be exactly "positive", "neutral", or "negative".
                - reasoning: 1 short sentence explaining your classification.

                Guest Review: "{review_text}"
                """

                response = client.models.generate_content(
                    model="gemini-3.6-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=ModerationSchema,
                        temperature=0.0,
                    ),
                )
                return json.loads(response.text)

            except Exception:
                pass

        # Maintain the existing rule-based offline fallback here
        lowered = review_text.lower()
        spam_indicators = [
            "crypto", "bitcoin", "investment", "whatsapp me", "telegram", 
            "viagra", "casino", "free money", "loan", "forex", "bonus"
        ]
        toxic_indicators = ["scam", "fraud", "hate", "stole", "thief", "cheat"]

        is_spam = any(k in lowered for k in spam_indicators)
        has_toxic = any(k in lowered for k in toxic_indicators)
        is_safe = not (is_spam or has_toxic)

        positives = [
            "amazing", "great", "excellent", "love", "wonderful", "authentic", 
            "best", "delicious", "magical", "beautiful", "friendly", "hospitality"
        ]
        negatives = ["terrible", "horrible", "bad", "worst", "dirty", "poor", "rude"]

        pos_count = sum(1 for w in positives if w in lowered)
        neg_count = sum(1 for w in negatives if w in lowered)

        sentiment = "positive" if pos_count > neg_count else ("negative" if neg_count > pos_count else "neutral")
        reasoning = (
            "Safety and authenticity guardrail checks passed."
            if is_safe
            else "Flagged by safety filter for review."
        )

        return {
            "is_safe": is_safe,
            "is_spam": is_spam,
            "sentiment": sentiment,
            "reasoning": reasoning,
        }


SERVICE_KEYWORDS = {
    "homestay": ["homestay", "stay", "guesthouse", "lodging", "sleep", "room", "bed", "cottage", "musha", "kamuri"],
    "guide": ["guide", "tour", "hike", "walk", "safari", "trail", "marara", "mutauri", "nhoroondo", "uhambo"],
    "artisan": ["craft", "carving", "basket", "pottery", "artisan", "sculpture", "art", "kuveza", "chivezwa"],
    "experience": ["dance", "ceremony", "culture", "cultural", "music", "cooking", "food", "sadza", "ngoma", "mutambo"],
}

CONGESTED_HUBS = {"victoria falls", "harare"}

HIGHLIGHT_PHRASES = [
    "breakfast included",
    "lunch included",
    "dinner included",
    "walking distance",
    "pick-up",
    "pickup",
    "transport",
    "half day",
    "full day",
    "all day",
    "family friendly",
    "child friendly",
    "wheelchair",
    "group discount",
    "take-home",
    "certificate",
    "photos included",
    "storytelling",
    "traditional",
    "authentic",
    "community",
    "handmade",
    "organic",
    "sunset",
    "sunrise",
    "wildlife",
    "bird watching",
    "river",
    "lake",
    "waterfall",
    "mountain",
    "ruins",
    "monument",
    "heritage",
    "village",
]

SERVICE_IMAGES = {
    "homestay": "https://images.unsplash.com/photo-1566073771259-6a8506099945?auto=format&fit=crop&w=900&q=75",
    "guide": "https://images.unsplash.com/photo-1516426122078-c23e76319801?auto=format&fit=crop&w=900&q=75",
    "artisan": "https://images.unsplash.com/photo-1513364776144-60967b0f800f?auto=format&fit=crop&w=900&q=75",
    "experience": "https://images.unsplash.com/photo-1504432842672-1a79f78e4084?auto=format&fit=crop&w=900&q=75",
    "other": "https://images.unsplash.com/photo-1670259317136-ef2f10074c21?auto=format&fit=crop&w=900&q=75",
}


def _extract_price(text: str) -> Decimal:
    match = re.search(r"(?:\$|usd)\s?(\d+(?:\.\d{1,2})?)", text, re.IGNORECASE)
    if not match:
        match = re.search(r"(\d+(?:\.\d{1,2})?)\s?(?:usd|dollars?)", text, re.IGNORECASE)
    if match:
        try:
            return Decimal(match.group(1))
        except InvalidOperation:
            pass
    return Decimal("15.00")


def _detect_service_type(text: str) -> str:
    lowered = text.lower()
    scores = {
        service_type: sum(1 for kw in keywords if kw in lowered)
        for service_type, keywords in SERVICE_KEYWORDS.items()
    }
    best_type, best_score = max(scores.items(), key=lambda x: x[1])
    if best_score > 0:
        return best_type
    return "other"


LEAD_INS = re.compile(
    r"^(?:hi|hello|mhoro|sawubona)?[,! ]*(?:my name is [^,.]+[,.]\s*)?"
    r"(?:i|we)\s+(?:run|offer|have|host|do|make|provide|sell|organise|organize|lead)\s+(?:a|an|the)?\s*",
    re.IGNORECASE,
)


def _build_title(text: str, service_type: str) -> str:
    first_sentence = re.split(r"[.!?]", text.strip())[0].strip()
    first_sentence = LEAD_INS.sub("", first_sentence).strip()
    first_sentence = re.split(r",|\s[-–—]\s|\$\d", first_sentence)[0].strip()
    if first_sentence and len(first_sentence) <= 80:
        title = first_sentence
    else:
        title = dict(
            [
                ("homestay", "Community Homestay & Cultural Lodging"),
                ("guide", "Local Heritage & Nature Guided Tour"),
                ("artisan", "Handmade Craft & Sculpture Workshop"),
                ("experience", "Authentic Cultural & Village Experience"),
                ("other", "Local Community Tourism Service"),
            ]
        ).get(service_type, "Local Tourism Service")
    return title[0].upper() + title[1:] if title else title


def _extract_highlights(text: str) -> str:
    lowered = text.lower()
    found = []
    for phrase in HIGHLIGHT_PHRASES:
        if phrase in lowered and len(found) < 5:
            found.append(phrase.title())
    if len(found) < 2:
        for word in ["included", "guided", "private", "local", "cultural", "traditional"]:
            if word in lowered and word.title() not in found:
                found.append(f"Authentic {word.title()}")
    return ", ".join(found) if found else "Local Host, Authentic Experience"


def _fallback_vectorize(text: str, dim: int = 384) -> list:
    import hashlib
    vec = []
    for i in range(dim):
        h = hashlib.sha256(f"{text}_{i}".encode("utf-8")).hexdigest()
        val = (int(h[:6], 16) / 0xFFFFFF) * 2.0 - 1.0
        vec.append(round(val, 4))
    norm = sum(x * x for x in vec) ** 0.5 or 1.0
    return [round(x / norm, 4) for x in vec]


class StorefrontGenerator:
    @staticmethod
    def generate_profile(raw_transcript: str) -> dict:
        raw_text = raw_transcript.strip()
        service_type = _detect_service_type(raw_text)
        price = _extract_price(raw_text)
        title = _build_title(raw_text, service_type)
        highlights = _extract_highlights(raw_text)
        image_url = SERVICE_IMAGES.get(service_type, SERVICE_IMAGES["other"])

        client = get_gemini_client()
        if client:
            try:
                prompt = f"""
                You are an AI assistant helping rural Zimbabwean tourism operators build digital storefronts.
                Extract structured details from this raw voice note / transcript into the schema:
                - name: A concise, engaging title (under 60 chars)
                - description: A polished, warm 2-3 sentence description in English
                - price_usd: The numeric price, or {float(price)}
                - category: Classify strictly as 'Homestay', 'Guide', 'Artisan' (handcrafted items, sculptures, carvings, pottery, weaving), or 'Cultural Experience' (music, dance, rituals, food). If it involves making or selling handmade crafts or carvings, classify as 'Artisan'.

                Raw Transcript: "{raw_text}"
                """
                response = _call_gemini_with_fallback(
                    client=client,
                    contents=prompt,
                    response_schema=StorefrontSchema,
                    preferred_model="gemini-3.6-flash",
                    temperature=0.1,
                )
                data = json.loads(response.text)
                cat_lower = data.get("category", "").lower()
                matched_type = service_type
                if "artisan" in cat_lower or "craft" in cat_lower or "carv" in cat_lower:
                    matched_type = "artisan"
                elif "homestay" in cat_lower or "lodge" in cat_lower:
                    matched_type = "homestay"
                elif "guide" in cat_lower or "tour" in cat_lower or "safari" in cat_lower:
                    matched_type = "guide"
                elif "experience" in cat_lower or "cultural" in cat_lower:
                    matched_type = "artisan" if service_type == "artisan" else "experience"
                else:
                    for st in ("artisan", "homestay", "guide", "experience"):
                        if st in cat_lower:
                            matched_type = st
                            break

                parsed_price = price
                try:
                    p_val = data.get("price_usd")
                    if p_val is not None:
                        parsed_price = Decimal(str(p_val))
                except Exception:
                    pass

                return {
                    "service_type": matched_type,
                    "title": data.get("name", title),
                    "description": data.get("description", raw_text),
                    "highlights": highlights,
                    "image_url": SERVICE_IMAGES.get(matched_type, image_url),
                    "price": parsed_price,
                    "currency": "USD",
                }
            except Exception:
                pass

        return {
            "service_type": service_type,
            "title": title,
            "description": raw_text,
            "highlights": highlights,
            "image_url": image_url,
            "price": price,
            "currency": "USD",
        }


class VoiceTranscriptSchema(BaseModel):
    language: str
    transcript: str
    english: str


VOICE_LANGS = {"sn": "Shona", "nd": "Ndebele", "en": "English"}


def _gemini_models():
    preferred = os.environ.get("GEMINI_MODEL", "").strip()
    out = [m for m in (preferred, "gemini-2.5-flash", "gemini-2.0-flash") if m]
    return list(dict.fromkeys(out))


def transcribe_audio(file_obj, filename: str = "voice_note.webm", language: str = None, mime_type: str = None) -> dict:
    """
    Turn a host's voice note into text with Gemini's audio understanding.

    Returns {"status": "success", "text": <English>, "original": <as spoken>, "language": "sn|nd|en"}
    or {"status": "fallback", "text": "", "error": "..."} when Gemini isn't configured or fails —
    the caller then keeps the recording and asks the host to type or uses the browser transcript.
    """
    client = get_gemini_client()
    if not client or types is None:
        return {"status": "fallback", "text": "", "error": "Voice transcription isn't configured (GEMINI_API_KEY)."}
    content = file_obj.read() if hasattr(file_obj, "read") else file_obj
    if not content or len(content) < 800:
        return {"status": "fallback", "text": "", "error": "The recording was too short or empty."}
    ext = os.path.splitext(filename)[1].lower()
    mime = mime_type or {".webm": "audio/webm", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".mp3": "audio/mpeg",
                         ".m4a": "audio/mp4", ".mp4": "audio/mp4", ".wav": "audio/wav", ".aac": "audio/aac"}.get(ext, "audio/webm")
    mime = mime.split(";")[0]
    hint = VOICE_LANGS.get(language or "", "Shona, Ndebele or English")
    prompt = (
        "This is a voice note from a community tourism host in Zimbabwe describing what they offer guests. "
        f"They are probably speaking {hint}, possibly mixing languages. "
        "Return JSON with: language (sn, nd or en — the main language spoken), "
        "transcript (exactly what was said, in the original language), "
        "english (a faithful English translation; same as transcript if they spoke English). "
        "Keep prices, place names and numbers exactly. Do not add anything that wasn't said."
    )
    last_err = ""
    for model in _gemini_models():
        try:
            response = client.models.generate_content(
                model=model,
                contents=[types.Part.from_bytes(data=content, mime_type=mime), prompt],
                config=types.GenerateContentConfig(response_mime_type="application/json",
                                                   response_schema=VoiceTranscriptSchema, temperature=0.0),
            )
            data = json.loads(response.text or "{}")
            english = (data.get("english") or data.get("transcript") or "").strip()
            if english:
                lang = data.get("language", language or "en")
                return {"status": "success", "text": english, "original": (data.get("transcript") or "").strip(),
                        "language": lang if lang in VOICE_LANGS else (language or "en")}
            last_err = "Nothing intelligible was heard in the recording."
        except Exception as exc:
            last_err = str(exc)
            if "404" in last_err or "not found" in last_err.lower():
                continue
            break
    return {"status": "fallback", "text": "", "error": last_err[:300]}


class DemandRouter:
    def __init__(self, alpha=0.6, beta=0.4):
        self.alpha = alpha
        self.beta = beta

    def vectorize_text(self, text: str) -> list:
        if embedding_model:
            try:
                vector = embedding_model.encode([text])[0]
                return vector.tolist()
            except Exception:
                pass
        return _fallback_vectorize(text, dim=384)

    def rank_operators(self, search_query: str, active_operators: list) -> list:
        intent_vector = self.vectorize_text(search_query)
        ranked_results = []

        for op in active_operators:
            op_emb = op.embedding or self.vectorize_text(op.description or op.full_name)

            if cosine_similarity and np:
                try:
                    semantic_score = float(cosine_similarity(
                        [np.array(intent_vector)],
                        [np.array(op_emb)]
                    )[0][0])
                except Exception:
                    semantic_score = 0.5
            else:
                dot = sum(a * b for a, b in zip(intent_vector, op_emb))
                semantic_score = max(0.0, min(1.0, (dot + 1.0) / 2.0))

            devolution = getattr(op, "devolution_boost", 1.0) or 1.0
            final_score = (self.alpha * semantic_score) + (self.beta * devolution)

            ranked_results.append({
                "operator_id": op.id,
                "name": getattr(op, "full_name", op.name if hasattr(op, "name") else "Operator"),
                "description": getattr(op, "description", ""),
                "province": getattr(op, "province", op.location if hasattr(op, "location") else ""),
                "match_score": round(final_score, 4),
            })

        return sorted(ranked_results, key=lambda x: x["match_score"], reverse=True)


def generate_storefront_from_text(raw_text: str) -> dict:
    return StorefrontGenerator.generate_profile(raw_text)


def vectorize_text(text: str) -> list:
    router = DemandRouter()
    return router.vectorize_text(text)


def get_demand_routing(storefront_queryset, days=30):
    since = timezone.now() - timedelta(days=days)
    ranked = (
        storefront_queryset.filter(is_active=True)
        .annotate(
            recent_bookings=Count(
                "bookings", filter=Q(bookings__created_at__gte=since)
            )
        )
        .order_by("recent_bookings")
    )

    results = []
    for storefront in ranked:
        location = storefront.operator.location.strip().lower()
        is_hub = any(hub in location for hub in CONGESTED_HUBS)
        devolution = getattr(storefront.operator, "devolution_boost", 1.0)

        if is_hub and storefront.recent_bookings > 2:
            action = "promote_elsewhere"
            reason = (
                f"{storefront.operator.location} is a saturated destination hub ({storefront.recent_bookings} recent bookings). "
                f"Platform balancing recommends directing inbound travelers to decentralized heritage circuits."
            )
        else:
            action = "recommend"
            reason = (
                f"High inclusion priority (Devolution boost: {devolution}x). "
                f"Only {storefront.recent_bookings} bookings in {storefront.operator.location}. Proactively prioritized in marketplace search."
            )

        results.append(
            {
                "storefront_id": storefront.id,
                "title": storefront.title,
                "location": storefront.operator.location,
                "recent_bookings": storefront.recent_bookings,
                "action": action,
                "reason": reason,
            }
        )
    return results
