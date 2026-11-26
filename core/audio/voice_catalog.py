"""Curated Edge neural voice catalog for the studio."""
from __future__ import annotations

from typing import Dict, List

# id, display name, locale, language, gender, style
VOICE_CATALOG: List[Dict[str, str]] = [
    {"id": "en-US-AndrewNeural", "name": "Andrew", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Conversational", "provider": "Edge"},
    {"id": "en-US-AvaNeural", "name": "Ava", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "en-US-EmmaNeural", "name": "Emma", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Warm", "provider": "Edge"},
    {"id": "en-US-BrianNeural", "name": "Brian", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Conversational", "provider": "Edge"},
    {"id": "en-US-JennyNeural", "name": "Jenny", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Friendly", "provider": "Edge"},
    {"id": "en-US-AriaNeural", "name": "Aria", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Expressive", "provider": "Edge"},
    {"id": "en-US-GuyNeural", "name": "Guy", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Energetic", "provider": "Edge"},
    {"id": "en-US-ChristopherNeural", "name": "Christopher", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "en-GB-SoniaNeural", "name": "Sonia", "locale": "en-GB", "language": "English (UK)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "en-GB-RyanNeural", "name": "Ryan", "locale": "en-GB", "language": "English (UK)", "gender": "Male", "style": "Conversational", "provider": "Edge"},
    {"id": "en-AU-NatashaNeural", "name": "Natasha", "locale": "en-AU", "language": "English (AU)", "gender": "Female", "style": "Friendly", "provider": "Edge"},
    {"id": "en-AU-WilliamMultilingualNeural", "name": "William", "locale": "en-AU", "language": "English (AU)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "en-IN-NeerjaNeural", "name": "Neerja", "locale": "en-IN", "language": "English (India)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "en-IN-PrabhatNeural", "name": "Prabhat", "locale": "en-IN", "language": "English (India)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "hi-IN-SwaraNeural", "name": "Swara", "locale": "hi-IN", "language": "Hindi", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "hi-IN-MadhurNeural", "name": "Madhur", "locale": "hi-IN", "language": "Hindi", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "es-ES-ElviraNeural", "name": "Elvira", "locale": "es-ES", "language": "Spanish (Spain)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "es-ES-AlvaroNeural", "name": "Álvaro", "locale": "es-ES", "language": "Spanish (Spain)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "es-MX-DaliaNeural", "name": "Dalia", "locale": "es-MX", "language": "Spanish (Mexico)", "gender": "Female", "style": "Friendly", "provider": "Edge"},
    {"id": "fr-FR-DeniseNeural", "name": "Denise", "locale": "fr-FR", "language": "French", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "fr-FR-HenriNeural", "name": "Henri", "locale": "fr-FR", "language": "French", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "de-DE-KatjaNeural", "name": "Katja", "locale": "de-DE", "language": "German", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "de-DE-ConradNeural", "name": "Conrad", "locale": "de-DE", "language": "German", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "it-IT-ElsaNeural", "name": "Elsa", "locale": "it-IT", "language": "Italian", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "it-IT-DiegoNeural", "name": "Diego", "locale": "it-IT", "language": "Italian", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "pt-BR-FranciscaNeural", "name": "Francisca", "locale": "pt-BR", "language": "Portuguese (Brazil)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "pt-BR-AntonioNeural", "name": "Antônio", "locale": "pt-BR", "language": "Portuguese (Brazil)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "ja-JP-NanamiNeural", "name": "Nanami", "locale": "ja-JP", "language": "Japanese", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "ja-JP-KeitaNeural", "name": "Keita", "locale": "ja-JP", "language": "Japanese", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "ko-KR-SunHiNeural", "name": "Sun-Hi", "locale": "ko-KR", "language": "Korean", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "ko-KR-InJoonNeural", "name": "In-Joon", "locale": "ko-KR", "language": "Korean", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "zh-CN-XiaoxiaoNeural", "name": "Xiaoxiao", "locale": "zh-CN", "language": "Chinese (Mandarin)", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "zh-CN-YunxiNeural", "name": "Yunxi", "locale": "zh-CN", "language": "Chinese (Mandarin)", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "ru-RU-SvetlanaNeural", "name": "Svetlana", "locale": "ru-RU", "language": "Russian", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "ru-RU-DmitryNeural", "name": "Dmitry", "locale": "ru-RU", "language": "Russian", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "ar-SA-ZariyahNeural", "name": "Zariyah", "locale": "ar-SA", "language": "Arabic", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "ar-SA-HamedNeural", "name": "Hamed", "locale": "ar-SA", "language": "Arabic", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "tr-TR-EmelNeural", "name": "Emel", "locale": "tr-TR", "language": "Turkish", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "tr-TR-AhmetNeural", "name": "Ahmet", "locale": "tr-TR", "language": "Turkish", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "id-ID-GadisNeural", "name": "Gadis", "locale": "id-ID", "language": "Indonesian", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "id-ID-ArdiNeural", "name": "Ardi", "locale": "id-ID", "language": "Indonesian", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "vi-VN-HoaiMyNeural", "name": "Hoai My", "locale": "vi-VN", "language": "Vietnamese", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "vi-VN-NamMinhNeural", "name": "Nam Minh", "locale": "vi-VN", "language": "Vietnamese", "gender": "Male", "style": "Narrative", "provider": "Edge"},
    {"id": "th-TH-PremwadeeNeural", "name": "Premwadee", "locale": "th-TH", "language": "Thai", "gender": "Female", "style": "Natural", "provider": "Edge"},
    {"id": "th-TH-NiwatNeural", "name": "Niwat", "locale": "th-TH", "language": "Thai", "gender": "Male", "style": "Narrative", "provider": "Edge"},
]

KOKORO_VOICES: List[Dict[str, str]] = [
    {"id": "af_heart", "name": "Heart (Kokoro)", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Warm", "provider": "Kokoro"},
    {"id": "af_bella", "name": "Bella (Kokoro)", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Expressive", "provider": "Kokoro"},
    {"id": "af_nicole", "name": "Nicole (Kokoro)", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Soft", "provider": "Kokoro"},
    {"id": "am_michael", "name": "Michael (Kokoro)", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Narrative", "provider": "Kokoro"},
    {"id": "am_puck", "name": "Puck (Kokoro)", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Playful", "provider": "Kokoro"},
    {"id": "bf_emma", "name": "Emma (Kokoro)", "locale": "en-GB", "language": "English (UK)", "gender": "Female", "style": "Natural", "provider": "Kokoro"},
    {"id": "bm_george", "name": "George (Kokoro)", "locale": "en-GB", "language": "English (UK)", "gender": "Male", "style": "Documentary", "provider": "Kokoro"},
    {"id": "jf_alpha", "name": "Alpha (Kokoro)", "locale": "ja-JP", "language": "Japanese", "gender": "Female", "style": "Natural", "provider": "Kokoro"},
    {"id": "jm_kumo", "name": "Kumo (Kokoro)", "locale": "ja-JP", "language": "Japanese", "gender": "Male", "style": "Narrative", "provider": "Kokoro"},
    {"id": "zf_xiaobei", "name": "Xiaobei (Kokoro)", "locale": "zh-CN", "language": "Chinese (Mandarin)", "gender": "Female", "style": "Natural", "provider": "Kokoro"},
    {"id": "zm_yunxi", "name": "Yunxi (Kokoro)", "locale": "zh-CN", "language": "Chinese (Mandarin)", "gender": "Male", "style": "Narrative", "provider": "Kokoro"},
    {"id": "ff_siwis", "name": "Siwis (Kokoro)", "locale": "fr-FR", "language": "French", "gender": "Female", "style": "Natural", "provider": "Kokoro"},
    {"id": "hf_alpha", "name": "Alpha (Kokoro Hindi)", "locale": "hi-IN", "language": "Hindi", "gender": "Female", "style": "Natural", "provider": "Kokoro"},
    {"id": "hm_omega", "name": "Omega (Kokoro Hindi)", "locale": "hi-IN", "language": "Hindi", "gender": "Male", "style": "Narrative", "provider": "Kokoro"},
    {"id": "if_sara", "name": "Sara (Kokoro)", "locale": "it-IT", "language": "Italian", "gender": "Female", "style": "Natural", "provider": "Kokoro"},
    {"id": "im_nicola", "name": "Nicola (Kokoro)", "locale": "it-IT", "language": "Italian", "gender": "Male", "style": "Narrative", "provider": "Kokoro"},
    {"id": "pf_dora", "name": "Dora (Kokoro)", "locale": "pt-BR", "language": "Portuguese (Brazil)", "gender": "Female", "style": "Natural", "provider": "Kokoro"},
    {"id": "pm_alex", "name": "Alex (Kokoro)", "locale": "pt-BR", "language": "Portuguese (Brazil)", "gender": "Male", "style": "Narrative", "provider": "Kokoro"},
    {"id": "ef_dora", "name": "Dora (Kokoro ES)", "locale": "es-ES", "language": "Spanish (Spain)", "gender": "Female", "style": "Natural", "provider": "Kokoro"},
    {"id": "em_alex", "name": "Alex (Kokoro ES)", "locale": "es-ES", "language": "Spanish (Spain)", "gender": "Male", "style": "Narrative", "provider": "Kokoro"},
]

MELO_VOICES: List[Dict[str, str]] = [
    {"id": "EN-US", "name": "Melo US", "locale": "en-US", "language": "English (US)", "gender": "Female", "style": "Natural", "provider": "MeloTTS"},
    {"id": "EN-BR", "name": "Melo British", "locale": "en-GB", "language": "English (UK)", "gender": "Female", "style": "Natural", "provider": "MeloTTS"},
    {"id": "EN-AU", "name": "Melo Australian", "locale": "en-AU", "language": "English (AU)", "gender": "Female", "style": "Natural", "provider": "MeloTTS"},
    {"id": "ES", "name": "Melo Spanish", "locale": "es-ES", "language": "Spanish (Spain)", "gender": "Female", "style": "Natural", "provider": "MeloTTS"},
    {"id": "FR", "name": "Melo French", "locale": "fr-FR", "language": "French", "gender": "Female", "style": "Natural", "provider": "MeloTTS"},
    {"id": "ZH", "name": "Melo Chinese", "locale": "zh-CN", "language": "Chinese (Mandarin)", "gender": "Female", "style": "Natural", "provider": "MeloTTS"},
    {"id": "JP", "name": "Melo Japanese", "locale": "ja-JP", "language": "Japanese", "gender": "Female", "style": "Natural", "provider": "MeloTTS"},
    {"id": "KR", "name": "Melo Korean", "locale": "ko-KR", "language": "Korean", "gender": "Female", "style": "Natural", "provider": "MeloTTS"},
]

QWEN_VOICES: List[Dict[str, str]] = [
    {"id": "Aiden", "name": "Aiden (Qwen)", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Clear", "provider": "Qwen3"},
    {"id": "Ryan", "name": "Ryan (Qwen)", "locale": "en-US", "language": "English (US)", "gender": "Male", "style": "Warm", "provider": "Qwen3"},
    {"id": "Vivien", "name": "Vivien (Qwen)", "locale": "zh-CN", "language": "Chinese (Mandarin)", "gender": "Female", "style": "Bright", "provider": "Qwen3"},
    {"id": "Soji", "name": "Soji (Qwen)", "locale": "ja-JP", "language": "Japanese", "gender": "Male", "style": "Calm", "provider": "Qwen3"},
    {"id": "Dylan", "name": "Dylan (Qwen)", "locale": "ko-KR", "language": "Korean", "gender": "Male", "style": "Articulate", "provider": "Qwen3"},
]

LOCAL_VOICE_CATALOG: List[Dict[str, str]] = KOKORO_VOICES + MELO_VOICES + QWEN_VOICES

LANGUAGE_CHOICES = ["All languages"] + sorted(
    {item["language"] for item in VOICE_CATALOG + LOCAL_VOICE_CATALOG},
    key=lambda value: value.lower(),
)

LANGUAGE_CODES = {
    "English (US)": "en", "English (UK)": "en", "English (AU)": "en",
    "English (India)": "en", "Hindi": "hi", "Spanish (Spain)": "es",
    "Spanish (Mexico)": "es", "French": "fr", "German": "de",
    "Italian": "it", "Portuguese (Brazil)": "pt", "Japanese": "ja",
    "Korean": "ko", "Chinese (Mandarin)": "zh", "Russian": "ru",
    "Arabic": "ar", "Turkish": "tr", "Indonesian": "id",
    "Vietnamese": "vi", "Thai": "th",
}


def language_code(label: str) -> str:
    return LANGUAGE_CODES.get(label, "en")


def language_name(code: str) -> str:
    for label, value in LANGUAGE_CODES.items():
        if value == code:
            return label
    return "English (US)"


def voice_for_language(label: str, catalog=None):
    choices = catalog or (VOICE_CATALOG + LOCAL_VOICE_CATALOG)
    return next(
        (voice for voice in choices if voice.get("language") == label), None)

_SAMPLES = {
    "English (US)": "Hello. This is a short natural voice test for the recap.",
    "English (UK)": "Hello. This is a short natural voice test for the recap.",
    "English (AU)": "Hello. This is a short natural voice test for the recap.",
    "English (India)": "Hello. This is a short natural voice test for the recap.",
    "Hindi": "नमस्ते। यह एक छोटा आवाज़ परीक्षण है।",
    "Spanish (Spain)": "Hola. Esta es una breve prueba de voz.",
    "Spanish (Mexico)": "Hola. Esta es una breve prueba de voz.",
    "French": "Bonjour. Ceci est un court test de voix.",
    "German": "Hallo. Dies ist ein kurzer Stimmentest.",
    "Italian": "Ciao. Questo è un breve test vocale.",
    "Portuguese (Brazil)": "Olá. Este é um breve teste de voz.",
    "Japanese": "こんにちは。これは短い音声テストです。",
    "Korean": "안녕하세요. 짧은 음성 테스트입니다.",
    "Chinese (Mandarin)": "你好。这是一段简短的语音测试。",
    "Russian": "Привет. Это короткая проверка голоса.",
    "Arabic": "مرحباً. هذا اختبار صوتي قصير.",
    "Turkish": "Merhaba. Bu kısa bir ses testidir.",
    "Indonesian": "Halo. Ini adalah tes suara singkat.",
    "Vietnamese": "Xin chào. Đây là một bài kiểm tra giọng nói ngắn.",
    "Thai": "สวัสดี นี่คือการทดสอบเสียงสั้น ๆ",
}


def sample_text(voice: Dict[str, str]) -> str:
    return _SAMPLES.get(voice.get("language", ""),
                       "Hello. This is a short voice test.")


def voices_for(language: str = "All languages", gender: str = "All genders",
               query: str = "", provider: str = "All providers",
               catalog: List[Dict[str, str]] | None = None) -> List[Dict[str, str]]:
    query = (query or "").strip().lower()
    result = []
    for voice in (catalog if catalog is not None else VOICE_CATALOG):
        if language != "All languages" and voice["language"] != language:
            continue
        if gender != "All genders" and voice["gender"] != gender:
            continue
        if provider != "All providers" and voice["provider"] != provider:
            continue
        if query and query not in " ".join(voice.values()).lower():
            continue
        result.append(voice)
    return result
